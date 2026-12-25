"""Play a song (see score.py) with numpy and scipy. Returns stereo float32 audio."""

import numpy as np
from scipy.signal import butter, fftconvolve, sosfilt

from .feel import Feel
from .instruments import KITS, OWN, SAMPLED, SOLO, SUSTAINED, fallback, load_bank
from .master import amplify, compress, duck, loudness, master, widen
from .score import MAX_SECONDS, ScoreError, bar_seconds, chord_segments, parse_lead, timeline, total_bars
from .theory import diatonic_chord, parse_key

SR = 44100
CACHE_BYTES = 300_000_000
VARIANTS = 3  # repeated notes rotate through this many takes

LOUDNESS = -12  # finished song, in LUFS
# How loud each part sits before mastering, in LUFS.
LEVELS = {"lead": -14, "drums": -14, "bass": -15.5, "guitar": -15, "keys": -17, "pad": -17.5, "arp": -17.5}
# ratio, attack s, release s, dB above the part's average where it starts
COMPRESSION = {
    "drums": (2, .015, .12, 4), "bass": (3, .01, .15, 0), "lead": (2, .01, .15, 1),
    "keys": (2, .015, .2, 1), "arp": (1.6, .005, .12, 3),
}
WIDTH = {  # width of what is already stereo, width added to centred sounds
    "drums": (1.5, .15), "bass": (0, 0), "lead": (1.4, .3), "guitar": (1.7, .35),
    "keys": (1.8, .5), "pad": (1.9, .5), "arp": (1.4, .3),
}
DUCKING = {"pad": 2.5, "keys": 2, "arp": 2, "guitar": 1.5}  # dB down while the lead plays


def hz(m):
    return 440 * 2 ** ((m - 69) / 12)


def seconds(d):
    return np.arange(max(1, int(d * SR))) / SR


def filt(x, f, kind="lowpass", order=2):
    return sosfilt(butter(order, f, kind, fs=SR, output="sos"), x)


def env(n, a=.005, r=.04):
    e = np.ones(n)
    a, r = min(int(a * SR), n // 2), min(int(r * SR), n // 2)
    if a:
        e[:a] = np.linspace(0, 1, a)
    if r:
        e[-r:] *= np.linspace(1, 0, r)
    return e


def adsr(t, held, attack, decay, sustain, release):
    """Attack, decay and release times in seconds, sustain level 0-1. t runs past `held` to leave room for the release."""
    down = sustain + (1 - sustain) * np.exp(-np.maximum(0, t - attack) / decay)
    e = np.sin(np.minimum(1, t / attack) * np.pi / 2) * down
    return e * np.where(t > held, np.exp(-(t - held) / release * 4), 1) * np.clip((t[-1] - t) / .004, 0, 1)


def opening(x, bright, dark, shape):
    """A filter that closes as `shape` falls from 1 to 0."""
    return filt(x, bright) * shape + filt(x, dark) * (1 - shape)


class Voices:
    """The instruments. Each returns mono (n,) or stereo (n, 2) samples."""

    def __init__(self, rng, sounds):
        self.rng, self.sounds = rng, sounds

    def saw(self, f, t, phase=None):
        phase = self.rng.random() if phase is None else phase
        d = np.broadcast_to(np.asarray(f / SR, dtype=float), t.shape)
        p = (phase + np.cumsum(d)) % 1
        y = 2 * p - 1
        lo, hi = p < d, p > 1 - d  # polyBLEP anti-aliasing
        x = p[lo] / d[lo]
        y[lo] -= x + x - x * x - 1
        x = (p[hi] - 1) / d[hi]
        y[hi] -= x * x + x + x + 1
        return y

    def pulse(self, f, t, width=.5):
        phase = self.rng.random()
        return .5 * (self.saw(f, t, phase) - self.saw(f, t, (phase + width) % 1))

    # --- pitched ---
    def guitar(self, root, d, mute):
        """Double-tracked distorted power chord."""
        t, out = seconds(d), []
        for detune in (-.06, .07):
            x = sum(self.saw(hz(root + i + detune), t) * g for i, g in ((0, 1), (7, .8), (12, .55)))
            if mute:
                x = x * (np.exp(-t * 16) + .08)
            x = np.tanh(filt(x, 110, "highpass") * 5.5)
            x = filt(x, 2200 if mute else 4800, order=4)
            x = x + .35 * filt(x, [900, 2500], "bandpass")
            out.append(x * env(len(t), .003, .012))
        return np.stack(out, 1)

    def bass(self, m, d):
        t, f, kind = seconds(d + .08), hz(m), self.sounds["bass"]
        if kind == "sub":
            x = np.sin(2 * np.pi * f * t) + .25 * np.sin(4 * np.pi * f * t)
            return np.tanh(x * 1.4) * adsr(t, d, .010, .5, .75, .08)
        if kind == "pluck":
            x = sum(np.sin(2 * np.pi * f * k * t) / k * np.exp(-t * (1.6 + k * 1.1)) for k in range(1, 8))
            return np.tanh(x * 1.5) * adsr(t, d, .003, 1, 1, .07)
        x = self.saw(f, t, .1) * .6 + np.sin(2 * np.pi * f * t)
        return opening(np.tanh(x * 2), 1500, 480, np.exp(-t * 7)) * adsr(t, d, .005, .18, .7, .06)

    def pluck(self, m, d, decay=3.0, bright=1.0):
        """Clean plucked string: harmonics that fade faster the higher they are."""
        t, f = seconds(d), hz(m)
        x = np.zeros(len(t))
        for k in range(1, 13):
            if f * k > 15000:
                break
            stretch = k * np.sqrt(1 + .0002 * k * k)
            x += np.sin(2 * np.pi * f * stretch * t + self.rng.random()) / k ** (1.6 - .4 * bright) * np.exp(-t * decay * (.5 + .4 * k))
        return x * env(len(t), .002, .04)

    def epiano(self, m, d):
        t, f = seconds(d + .15), hz(m)
        tine = np.sin(2 * np.pi * f * 14 * t) * np.exp(-t * 22) * .5
        x = np.sin(2 * np.pi * f * t + 1.3 * np.exp(-t * 3.5) * np.sin(2 * np.pi * f * t) + tine)
        return x * (.75 * np.exp(-t * 1.6) + .25 * np.exp(-t * .4)) * adsr(t, d, .003, 1, 1, .15)

    def bell(self, m, d):
        t, f = seconds(d), hz(m)
        x = np.sin(2 * np.pi * f * t + 2.0 * np.exp(-t * 9) * np.sin(2 * np.pi * f * 3.01 * t))
        return x * np.exp(-t * 7) * env(len(t), .002, .03)

    def lead(self, m, d, slide_from, part="lead"):
        """Singing lead: a quick slide into the note, then delayed vibrato."""
        kind = self.sounds[part]
        if kind == "pluck":
            return self.pluck(m, max(d, .5), 2.2, 1.3)
        if kind == "bell":
            return self.bell(m, max(d, .6))
        if kind == "keys":
            return self.epiano(m, d)
        t = seconds(d + .12)
        slide = np.clip(slide_from * np.exp(-t * 45), -3, 3)
        vibrato = .2 * np.sin(2 * np.pi * 5.6 * t) * np.clip((t - .2) / .35, 0, 1)
        swell = 1 + .18 * np.sin(np.clip(t / d, 0, 1) * np.pi) if d > .5 else 1
        f = hz(m + slide + vibrato)
        if kind == "square":
            return filt(self.pulse(f, t, .25), 7000) * adsr(t, d, .003, .12, .7, .05)
        if kind == "soft":
            phase = 2 * np.pi * np.cumsum(f) / SR
            x = np.sin(phase) + .22 * np.sin(2 * phase) + .1 * np.sin(3 * phase)
            breath = filt(self.rng.standard_normal(len(t)), [1500, 5000], "bandpass") * .04
            return (x + breath) * swell * adsr(t, d, .045, .3, .85, .11)
        x = self.saw(f, t) + self.saw(f * 1.006, t) + .6 * self.saw(f * .5, t) + .5 * np.sign(self.saw(f * .997, t))
        return opening(np.tanh(x * 1.1), 6500, 2600, .35 + .65 * np.exp(-t * 4)) * swell * adsr(t, d, .010, .2, .78, .10)

    def supersaw(self, notes, d, cut=3500, attack=.18):
        t = seconds(d + .4)
        out = np.zeros((len(t), 2))
        for m in notes:
            for k, detune in enumerate((-.13, -.07, -.02, .03, .08, .14)):
                out[:, k % 2] += self.saw(hz(m + detune), t)
        for c in (0, 1):
            shape = .3 + .7 * np.sin(np.clip(t / (d + .4), 0, 1) * np.pi)
            out[:, c] = opening(out[:, c], cut, cut * .4, shape) * adsr(t, d, min(attack, d / 3), 1, .9, .38)
        return out / len(notes)

    # --- drums ---
    def noise(self, n):
        return self.rng.standard_normal(n)

    def drum(self, name):
        kit = self.sounds["kit"]
        x = getattr(self, "_" + name)(kit)
        return filt(x, 3800) * 1.2 if kit == "lofi" else x

    def _kick(self, kit):
        if kit == "electronic":
            t = seconds(.55)
            x = np.sin(2 * np.pi * np.cumsum(44 + 150 * np.exp(-t * 32)) / SR) * np.exp(-t * 6)
            return np.tanh(x * 2.4) * env(len(t), .001, .05)
        t = seconds(.28)
        x = np.sin(2 * np.pi * np.cumsum(48 + 130 * np.exp(-t * 38)) / SR) * np.exp(-t * 11)
        if kit != "chip":
            x[:150] += filt(self.noise(150), 3000, "highpass") * .7
        return np.tanh(x * 2.2)

    def _snare(self, kit):
        t = seconds(.3)
        if kit == "electronic":  # clap over a short snare
            n = filt(self.noise(len(t)), [800, 6500], "bandpass")
            hits = sum(np.where(t >= o, np.exp(-(t - o) * 140), 0) for o in (0, .011, .023)) + np.exp(-t * 18) * (t >= .023)
            return np.tanh(1.5 * n * hits)
        if kit == "chip":
            return np.repeat(np.sign(self.noise(len(t) // 6 + 1)), 6)[:len(t)] * np.exp(-t * 18) * .6
        n = filt(self.noise(len(t)), [900, 8500], "bandpass")
        return np.tanh(1.6 * (n * np.exp(-t * 15) + .9 * np.sin(2 * np.pi * 195 * t) * np.exp(-t * 22)))

    def _hat(self, kit, long=False):
        t = seconds(.3 if long else .07)
        if kit == "chip":
            return np.repeat(np.sign(self.noise(len(t) // 2 + 1)), 2)[:len(t)] * np.exp(-t * (14 if long else 80)) * .5
        return filt(self.noise(len(t)), 8000, "highpass") * np.exp(-t * (12 if long else 70))

    def _open(self, kit):
        return self._hat(kit, True)

    def _crash(self, kit):
        t = seconds(2.0)
        return filt(self.noise(len(t)), 4200, "highpass") * np.exp(-t * 2.2) * env(len(t), .002, .1)

    def tom(self, f):
        t = seconds(.3)
        return np.sin(2 * np.pi * np.cumsum(f * (1 + .5 * np.exp(-t * 25))) / SR) * np.exp(-t * 10)


def _every(step, gain, pan_steps=16):
    return {s: gain for s in range(0, pan_steps, step)}


# 16th-note grids: {drum: {step: gain}}
PATTERNS = {
    "half": {"kick": {0: .9, 6: .9, 10: .9}, "snare": {8: .8}, "hat": _every(2, .22)},
    "rock": {"kick": {0: .9, 3: .9, 8: .9, 10: .9, 11: .9}, "snare": {4: .8, 12: .8}, "hat": _every(2, .25)},
    "drive": {"kick": _every(2, .85), "snare": {4: .85, 12: .85}, "open": {s: .2 for s in (2, 6, 10, 14)}, "hat": _every(4, .2)},
    "blast": {"kick": {s: .85 for s in range(16) if s % 4 != 1}, "snare": {4: .85, 12: .85},
              "open": {s: .2 for s in (2, 6, 10, 14)}, "hat": _every(4, .2)},
    "four": {"kick": _every(4, .95), "snare": {4: .6, 12: .6}, "open": {s: .22 for s in (2, 6, 10, 14)},
             "hat": {s: .1 for s in range(16) if s % 4 != 2}},
    "boombap": {"kick": {0: .95, 7: .6, 10: .9}, "snare": {4: .8, 12: .8}, "hat": {s: (.24 if s % 4 == 0 else .15) for s in range(0, 16, 2)}},
    "trap": {"kick": {0: 1, 6: .8, 11: .8}, "snare": {8: .85}, "hat": {s: (.22 if s % 2 == 0 else .12) for s in range(16)}, "open": {14: .16}},
    "break": {"kick": {0: .9, 2: .7, 10: .9, 11: .6}, "snare": {4: .85, 7: .3, 9: .3, 12: .85, 15: .3}, "hat": _every(2, .24)},
    "soft": {"kick": {0: .55, 10: .35}, "snare": {4: .22, 12: .22}, "hat": _every(2, .13)},
}


class Arranger:
    def __init__(self, song):
        self.song = song
        self.beats = song["beats"]
        self.beat = 60 / song["bpm"]
        self.pivot = .5 + song["swing"] / 6
        self.bank = load_bank() if any(n in SAMPLED or n in KITS for n in song["sounds"].values()) else None
        self.sampled, own = {}, dict(song["sounds"])  # part -> (bank, program, octaves)
        for slot, name in song["sounds"].items():
            if name in OWN[slot] or (slot == "harmony" and name in OWN["lead"]):
                continue
            if self.bank and (self.bank_entry(slot, name)[:2] in self.bank.index):
                self.sampled[slot] = self.bank_entry(slot, name)
            own[slot] = fallback(slot, name)
        self.voices = Voices(np.random.default_rng(song["seed"]), own)
        sung = [pitch + shift for _bar, _name, shift, section in timeline(song)
                for _start, _length, pitch in parse_lead(section["lead"], len(section["chords"]), song["beats"])]
        self.melody_middle = float(np.median(sung)) if sung else 77
        self.feel = Feel(song, self.melody_middle)
        self.bars = total_bars(song)
        self.ring = song["ending"] == "ring"
        end = self.bars * self.beats + (2 * self.beats if self.ring else 0)
        self.length = int((end * self.beat + .5) * SR)
        self.buses = {}
        self.notes = []  # what was played, for MIDI: (part, beat, beats, midi, velocity)
        self.cache, self.cached, self.turn = {}, 0, {}

    @staticmethod
    def bank_entry(slot, name):
        return (*KITS[name][:2], 0) if slot == "kit" else (*SAMPLED[name][:2], SAMPLED[name][3])

    # --- placing sounds ---
    def time(self, beat):
        """Beat -> seconds, with the off-beats pushed late when the song swings."""
        whole, part = divmod(float(beat), 1)
        p = self.pivot
        part = part / .5 * p if part < .5 else p + (part - .5) / .5 * (1 - p)
        return (whole + part) * self.beat

    def span(self, beat, beats):
        return self.time(beat + beats) - self.time(beat)

    def put(self, bus, signal, beat, gain=1.0, pan=0.0, late=0.0):
        if gain <= 0:
            return
        if bus not in self.buses:
            self.buses[bus] = np.zeros((self.length, 2), np.float32)
        i = max(0, int((self.time(beat) + late) * SR))
        if i >= self.length:
            return
        n = min(len(signal), self.length - i)
        if signal.ndim == 1:
            self.buses[bus][i:i + n, 0] += signal[:n] * (gain * np.sqrt((1 - pan) / 2) * 1.41)
            self.buses[bus][i:i + n, 1] += signal[:n] * (gain * np.sqrt((1 + pan) / 2) * 1.41)
        else:
            sides = np.array([min(1, 1 - pan), min(1, 1 + pan)], np.float32) * np.float32(gain)
            self.buses[bus][i:i + n] += signal[:n] * sides

    def take(self, make, *key, variants=VARIANTS):
        """Reuse rendered notes, rotating a few takes so repeats don't sound copied."""
        turn = self.turn[key] = (self.turn.get(key, -1) + 1) % variants
        slot = (*key, turn)
        if slot not in self.cache:
            sound = np.asarray(make(), np.float32)
            if self.cached > CACHE_BYTES:
                self.cache.clear()
                self.cached = 0
            self.cache[slot] = sound
            self.cached += sound.nbytes
        return self.cache[slot]

    def sample(self, slot, bus, beat, held, pitch, gain, pan=0.0, late=0.0, push=1.0, joined=False):
        """Play one SoundFont note, if this part uses one. Loudness goes in as velocity, as a player would."""
        if slot not in self.sampled:
            return False
        bank, program, _octaves = self.sampled[slot]
        velocity = max(8, min(127, round(min(1, .32 + .56 * gain) * push * 127 / 5) * 5))
        held, human = round(max(.03, held), 2), self.feel.amount
        name = self.song["sounds"]["lead" if slot == "harmony" and self.voices.sounds["harmony"] == "same" else slot]
        shape = (0, 0, 0, 0)
        if human and name in SUSTAINED:  # attack, swell, vibrato, scoop
            shape = (.05 if joined else .16 if slot == "pad" else .012, round(4 * human, 1) if held > .45 else 0,
                     round(13 * human) if name in SOLO and held > .4 and slot != "pad" else 0,
                     round(28 * human) if name in SOLO and slot in ("lead", "harmony") and not joined else 0)
        note = self.take(lambda: self.bank.note(bank, program, pitch, velocity, held, *shape),
                         "sf2", bank, program, pitch, velocity, held, shape, variants=1)
        self.put(bus, note, beat, 1.0, pan, late)
        return True

    def melody_shift(self, slot):
        """Whole octaves, in semitones, that bring this song's melody into the instrument's range."""
        if slot not in self.sampled:
            return 0
        middle = 77 + 12 * self.sampled[slot][2]
        return 12 * round((middle - (77 if slot == "arp" else self.melody_middle)) / 12)

    def play(self, part, name, make, beat, beats, pitch, gain, pan=0.0, bus=None, args=(), late=0.0):
        """late: seconds behind the rest of the chord."""
        length = round(self.span(beat, beats), 2)
        push = self.feel.push(part, beat)
        late += self.feel.late(part, beat)
        if not self.sample(part, bus or part, beat, length, pitch, gain, pan, late, push):
            sound = self.take(lambda: make(pitch, length, *args), name, pitch, length, *args)
            self.put(bus or part, sound, beat, gain * push, pan, late)
        self.notes.append((part, float(beat), float(beats), pitch, min(1, .35 + .6 * gain)))

    def hit(self, name, beat, gain, pan=0.0):
        pitch = {"kick": 36, "snare": 38, "hat": 42, "open": 46, "crash": 49}[name]
        late, push = self.feel.late("drums", beat, "snare" if name == "snare" else "hat" if name in ("hat", "open") else "kick"), self.feel.push("drums", beat)
        if not self.sample("kit", "drums", beat, .35 if name == "open" else 1.5, pitch, gain, 0, late, push):
            self.put("drums", self.take(lambda: self.voices.drum(name), "drum", name), beat, gain * push, pan, late)
        self.notes.append(("drums", float(beat), .1, pitch, min(1, .3 + .7 * gain)))

    # --- parts ---
    def drums(self, start, style, fill, build_step, build_length):
        steps = self.beats * 4
        if style == "build":
            density = (1, 2, 4)[max(0, min(2, 3 - (build_length - build_step)))]
            for s in range(self.beats * density):
                self.hit("snare", start + s / density, .3 + .06 * density)
            for q in range(self.beats):
                self.hit("kick", start + q, .85)
            return
        pattern = PATTERNS.get(style, {})
        for s in range(steps):
            at = start + s / 4
            if fill and s >= steps - 8:
                k = s - (steps - 8)
                self.hit("snare", at, .35 + .06 * k)
                f = (220, 220, 180, 180, 140, 140, 100, 100)[k]
                pitch = {220: 50, 180: 47, 140: 45, 100: 41}[f]
                late, push = self.feel.late("drums", at), self.feel.push("drums", at)
                if not self.sample("kit", "drums", at, 1.0, pitch, .7, 0, late, push):
                    self.put("drums", self.take(lambda: self.voices.tom(f), "tom", f), at, .7 * push, (k - 3.5) / 6, late)
                self.notes.append(("drums", at, .1, pitch, .8))
                continue
            for name, grid in pattern.items():
                if s % 16 in grid:
                    self.hit(name, at, grid[s % 16], .3 if name in ("hat", "open") else 0)

    def guitar(self, style, start, beats, chord, shift):
        root = chord.root_low + shift
        if style in ("strum", "pick"):
            notes = [n + shift for n in [chord.bass_note() + 12] + chord.voicing(62)]
            if style == "pick":
                order = [0, 2, 3, 1, 3, 2, 3, 1]
                for s in range(int(beats * 2)):
                    m = notes[order[s % 8] % len(notes)]
                    self.play("guitar", "string", self.voices.pluck, start + s / 2, min(1.5, beats - s / 2), m, .7, (-.25, .25)[s % 2])
                return
            for at, up in ((0, 0), (1, 0), (1.5, 1), (2.5, 1), (3, 0), (3.5, 1)):
                if at < beats:
                    for i, m in enumerate(reversed(notes) if up else notes):
                        self.play("guitar", "string", self.voices.pluck, start + at, min(1, beats - at), m, .38 if up else .5, .1,
                                  late=i * .009 + self.feel.spread(0, .006) * i)
            return
        power = lambda at, length, mute, gain: self._power(start + at, length, root, mute, gain)
        if style == "sustain":
            power(0, beats * .98, False, .7)
        elif style == "chug":
            for s in range(int(beats * 2)):
                accent = (start * 2 + s) % (self.beats * 2) in (0, 3, 6)
                power(s / 2, .48, not accent, .8 if accent else .9)
        elif style == "gallop":
            for q in range(int(np.ceil(beats))):
                for off, length in ((0, .48), (.5, .23), (.75, .23)):
                    if q + off < beats:
                        power(q + off, length, off > 0 or q % 2 == 1, .75)

    def _power(self, at, beats, root, mute, gain):
        length = round(self.span(at, beats), 4)
        late, push = self.feel.late("guitar", at), self.feel.push("guitar", at)
        if "guitar" not in self.sampled:
            self.put("guitar", self.take(lambda: self.voices.guitar(root, length, mute), "power", root, length, mute), at, gain * push, 0, late)
        for i in (0, 7, 12):
            self.sample("guitar", "guitar", at, length * (.45 if mute else 1), root + i, gain, 0, late + i / 12 * self.feel.spread(.002, .010), push)
            self.notes.append(("guitar", float(at), float(beats), root + i, .6 if mute else .85))

    def bass(self, style, start, beats, chord, shift, key):
        root = chord.bass_note() + shift
        play = lambda at, length, m, gain: self.play("bass", "bass", self.voices.bass, start + at, length, m, gain)
        if style == "long":
            play(0, beats * .97, root, .8)
        elif style == "walk":
            tones = [root, root + (3 if chord.minor_third else 4), root + 7, key.transposed(shift).step(root + 7, 1)]
            for q in range(int(np.ceil(beats))):
                play(q, min(.92, beats - q), tones[q % 4], .85)
        elif style != "none":
            for s in range(int(beats * 2)):
                up = 0
                if style == "octave":
                    up = 12 * (s % 2)
                elif style == "root5":
                    up = (0, 0, 0, 7, 0, 0, 7, 12)[s % 8]
                play(s / 2, .46, root + up, .9)

    def keys(self, style, start, beats, chord, shift):
        notes = [n + shift for n in chord.voicing(64)]
        hits = {
            "block": [(0, beats * .98, .5)],
            "ballad": [(q, beats - q if q == 0 else 1, .5 if q == 0 else .32) for q in range(int(np.ceil(beats)))],
            "offbeat": [(q + .5, .4, .5) for q in range(int(beats))],
            "stabs": [(a, .4, .55) for a in (0, .75, 1.5, 2.5, 3.25) if a < beats],
        }.get(style, [])
        for at, length, gain in hits:
            step = self.feel.spread(.004, .016 if style in ("block", "ballad") else .008)  # fingers don't land together
            length *= 1 - self.feel.spread(0, .1)
            for i, m in enumerate(notes):
                top = 1.08 if i == len(notes) - 1 else .94  # the top note carries
                self.play("keys", "epiano", self.voices.epiano, start + at, length, m, gain * (top if self.feel.amount else 1), (i - 1) * .2, late=i * step)

    def pad(self, start, beats, chord, shift, gain):
        notes = tuple(n + shift for n in chord.voicing())
        length, late = round(self.span(start, beats), 4), self.feel.late("pad", start)
        if "pad" not in self.sampled:
            self.put("pad", self.take(lambda: self.voices.supersaw(notes, length), "pad", notes, length), start, gain, 0, late)
        for m in notes:
            self.sample("pad", "pad", start, length + .06, m, gain, 0, late + self.feel.spread(0, .02), self.feel.push("pad", start))
            self.notes.append(("pad", float(start), float(beats), m, .5))

    def arp(self, start, beats, chord, shift, gain):
        v = [n + shift + 12 for n in chord.voicing()][:3]
        v += [v[0] + 12] * (3 - len(v))
        run = [v[0], v[1], v[2], v[0] + 12, v[2], v[1], v[2], v[0] + 12]
        sound = self.voices.sounds["arp"]
        make = {
            "bell": self.voices.bell,
            "pluck": lambda m, d: self.voices.pluck(m, d, 5),
            "square": lambda m, d: self.voices.pulse(hz(m), seconds(d)) * np.exp(-seconds(d) * 9) * env(int(max(1, d * SR)), .002, .02) * .6,
        }[sound]
        for s in range(int(beats * 4)):
            at = start + s / 4
            ring = .5 / self.beat  # half a second, whatever the tempo
            m, pan = run[s % 8] + self.melody_shift("arp"), .6 if s % 2 else -.6
            late, push = self.feel.late("arp", at), self.feel.push("arp", at)
            if not self.sample("arp", "arp", at, .3, m, gain * 1.5, pan, late, push):
                self.put("arp", self.take(lambda: make(m, .5), "arp", m), at, gain * push, pan, late)
            self.notes.append(("arp", float(at), min(.25, ring), m, min(1, .3 + gain)))

    def lead(self, start, notes, shift, level, harmony, key):
        previous, ended = None, None
        for (at, length, pitch), (hold, joined) in zip(notes, self.feel.phrase(notes)):
            m = pitch + shift
            slide = (previous - m) if previous is not None and ended == at else -1.0
            seconds_long = round(self.span(start + float(at), float(length)) * hold, 4)
            beat = start + float(at)
            late, push = self.feel.late("lead", beat), self.feel.push("lead", beat, pitch)
            move = self.melody_shift("lead")
            if not self.sample("lead", "lead", beat, seconds_long, m + move, .8 * level, 0, late, push, joined):
                self.put("lead", self.voices.lead(m, seconds_long, slide), beat, level * push, 0, late)
            self.notes.append(("lead", beat, float(length) * .97, m + move, min(1, .8 * level)))
            if harmony:
                h = key.step(pitch, -2) + shift  # a third below, inside the key
                voice = "lead" if self.voices.sounds["harmony"] == "same" else "harmony"
                h += self.melody_shift(voice)
                if not self.sample(voice, "lead", beat, seconds_long, h, .8 * level * harmony, .5, late + self.feel.late("harmony", beat), push, joined):
                    self.put("lead", self.voices.lead(h, seconds_long, -1.0, voice), beat, level * harmony * push, .5, late + self.feel.late("harmony", beat))
                self.notes.append(("harmony", beat, float(length) * .97, h, min(1, .8 * level * harmony)))
            previous, ended = m, at + length

    # --- the whole song ---
    def arrange(self):
        key = parse_key(self.song["key"])
        for first_bar, _name, shift, section in timeline(self.song):
            offset = first_bar * self.beats
            bars = len(section["chords"])
            for b in section["crashes"]:
                self.hit("crash", offset + b * self.beats, .5)
            for b in range(bars):
                run = b
                while run and section["drums"][run - 1] == "build":
                    run -= 1
                last = b
                while last + 1 < bars and section["drums"][last + 1] == "build":
                    last += 1
                self.drums(offset + b * self.beats, section["drums"][b], b in section["fills"], b - run, last - run + 1)
            for start, beats, chord in chord_segments(section, self.beats):
                b, at, beats = int(start // self.beats), offset + float(start), float(beats)
                low = chord.root_position()
                chord.root_low = low if low + shift >= 35 else low + 12
                self.guitar(section["guitar"][b], at, beats, chord, shift)
                self.bass(section["bass"][b], at, beats, chord, shift, key)
                self.keys(section["keys"][b], at, beats, chord, shift)
                if section["pad"][b]:
                    self.pad(at, beats, chord, shift, section["pad"][b])
                if section["arp"][b]:
                    self.arp(at, beats, chord, shift, section["arp"][b])
            notes = parse_lead(section["lead"], bars, self.beats)
            self.lead(offset, notes, shift, section["lead_level"], section["harmony"], key)
            if section["riser"]:
                at = offset + (bars - section["riser"]) * self.beats
                t = seconds(self.span(at, section["riser"] * self.beats))
                self.put("pad", filt(self.voices.noise(len(t)), 1500, "highpass") * (t / t[-1]) ** 3, at, .25)
        if self.ring:
            self.finish(key)

    def finish(self, key):
        """Hold the tonic chord and let a bell run climb out of it."""
        start = self.bars * self.beats
        shift = self.song["order"][-1].get("shift", 0)
        last = timeline(self.song)[-1][3]
        chord = diatonic_chord(key, 0)
        chord.root_low = chord.root_position() + (0 if chord.root_position() + shift >= 35 else 12)
        hold = 2 * self.beats
        if any(d != "none" for d in last["drums"]):
            self.hit("crash", start, .6)
            self.hit("kick", start, 1)
        if any(g in ("sustain", "chug", "gallop") for g in last["guitar"]):
            self.guitar("sustain", start, self.beats, chord, shift)
        self.bass("long", start, self.beats, chord, shift, key)
        self.pad(start, hold, chord, shift, .25)
        climb = chord.voicing()[0] + shift
        for k in range(8):
            self.play("arp", "end_bell", self.voices.bell, start + k / 2, 2, climb, .35, -.7 + k / 5)
            climb = key.transposed(shift).step(climb, 2)

    # --- mixing ---
    def reverb(self, x, secs, wet):
        t = seconds(secs)
        for c in (0, 1):
            ir = filt(self.voices.noise(len(t)), 6000) * np.exp(-t * 6.9 / secs)
            ir /= np.sqrt(np.sum(ir ** 2))
            x[:, c] += wet * fftconvolve(x[:, c], ir.astype(np.float32))[:len(x)]
        return x

    def delay(self, x, beats, feedback, wet):
        d = int(beats * self.beat * SR)
        tap, out = x, x.copy()
        for _ in range(3):
            if d >= len(x):
                break
            moved = np.zeros_like(tap)
            moved[d:] = tap[:-d, ::-1] * feedback  # ping-pong
            tap = moved
            out += tap * wet
        return out

    def level(self, bus):
        """Target loudness for a part. Some styles are meant to sit back."""
        target = LEVELS[bus]
        if bus == "drums":
            styles = {d for _bar, _name, _shift, section in timeline(self.song) for d in section["drums"]}
            if styles <= {"none", "soft"}:
                target -= 5
        return target + 20 * np.log10(self.song["mix"].get(bus, 1))

    def mix(self):
        """Compress, widen and level each part, make room for the lead, then master."""
        total = np.zeros((self.length, 2), np.float32)
        lead = self.buses.get("lead")
        for bus in sorted(self.buses, key=lambda b: b == "lead"):  # the lead last: the others listen to it
            x = self.buses[bus]
            if not np.any(x):
                continue
            x = widen(compress(x, *COMPRESSION[bus]) if bus in COMPRESSION else x, *WIDTH[bus])
            if bus in ("lead", "arp"):
                x = self.delay(x, .75, .5, .4 if bus == "lead" else .5)
                x = self.reverb(x, *((1.8, .2) if bus == "lead" else (2.4, .35)))
            elif bus == "pad":
                x = self.reverb(x, 2.4, .3)
            elif bus == "keys":
                x = self.reverb(x, 1.6, .18)
            elif bus == "drums":
                x = self.reverb(x, .9, .08)
            heard = loudness(x)
            if not np.isfinite(heard):
                continue
            x = amplify(x, self.level(bus) - heard)
            if bus in DUCKING and lead is not None:
                x = duck(x, lead, DUCKING[bus])
            total += x
            if bus != "lead":
                self.buses[bus] = None
        self.buses = {}
        for c in (0, 1):
            total[:, c] = filt(total[:, c], 30, "highpass")
        if not np.isfinite(loudness(total)):
            raise ScoreError("The score has nothing to play.")
        total = master(total, LOUDNESS)
        fade = min(len(total), int((6 if self.song["ending"] == "fade" else 2 if self.ring else .4) * SR))
        total[-fade:] *= np.linspace(1, 0, fade, dtype=np.float32)[:, None]
        return total


def render(song):
    """-> (samples (n, 2) float32, notes played)"""
    length = total_bars(song) * bar_seconds(song)
    if length > MAX_SECONDS + 15:
        raise ScoreError(f"The song is too long ({length:.0f} seconds; the limit is {MAX_SECONDS}).")
    arranger = Arranger(song)
    print("[score_synth] instruments: " + ", ".join(f"{slot} {name}" for slot, name in song["sounds"].items()))
    missing = [n for s, n in song["sounds"].items() if s not in arranger.sampled and (n in SAMPLED or n in KITS)]
    if missing:
        print(f"[score_synth] not in the SoundFont, or no SoundFont found, so our own synth stands in for: {', '.join(missing)}")
    arranger.arrange()
    return arranger.mix(), arranger.notes
