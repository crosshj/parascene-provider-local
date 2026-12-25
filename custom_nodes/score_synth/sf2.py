"""Play notes from a SoundFont 2 file with numpy. Covers what a finished, offline note needs:
zones, loops, both envelopes, both LFOs, the filter, and velocity and key modulators."""

import struct

import numpy as np
from scipy.signal import lfilter

SR = 44100
BLOCK = 128  # samples between filter updates
MAX_TAIL = 5.0  # seconds a released note may ring

# Generator numbers from the SoundFont 2.04 specification.
MOD_LFO_PITCH, VIB_LFO_PITCH, MOD_ENV_PITCH, FILTER_FC, FILTER_Q, MOD_LFO_FC, MOD_ENV_FC = 5, 6, 7, 8, 9, 10, 11
MOD_LFO_VOLUME, PAN, MOD_LFO_DELAY, MOD_LFO_RATE, VIB_LFO_DELAY, VIB_LFO_RATE = 13, 17, 21, 22, 23, 24
MOD_ENV, VOLUME_ENV = 25, 33  # each: delay, attack, hold, decay, sustain, release, key-to-hold, key-to-decay
INSTRUMENT, KEY_RANGE, VELOCITY_RANGE, FIXED_KEY, FIXED_VELOCITY, ATTENUATION = 41, 43, 44, 46, 47, 48
COARSE, FINE, SAMPLE, MODES, SCALE, ROOT = 51, 52, 53, 54, 56, 58
INSTRUMENT_ONLY = [0, 1, 2, 3, 4, 12, 45, 46, 47, 50, 53, 54, 57, 58, 41, 43, 44]

DEFAULTS = np.zeros(61)
DEFAULTS[FILTER_FC] = 13500
DEFAULTS[SCALE] = 100
DEFAULTS[[FIXED_KEY, FIXED_VELOCITY, ROOT]] = -1
DEFAULTS[[21, 23, 25, 26, 27, 28, 30, 33, 34, 35, 36, 38]] = -12000

# (source, destination, amount source, transform) -> amount
VELOCITY_TO_VOLUME = {(0x0502, ATTENUATION, 0, 0): 960}
# Controllers nobody moves: general ones by number, then MIDI CCs (128 and up).
CONTROLLERS = {0: 1.0, 14: .5, 16: 2 / 128, 128 + 7: 1.0, 128 + 10: .5, 128 + 11: 1.0}


class SoundFontError(ValueError):
    """Not a usable SoundFont."""


def _chunks(data, start, end):
    while start + 8 <= end:
        name, size = struct.unpack_from("<4sI", data, start)
        yield name, start + 8, min(end, start + 8 + size)
        start += 8 + size + (size & 1)


def _curve(source, key, velocity):
    """A modulator source as a number, 0 to 1 (or -1 to 1)."""
    x = {2: velocity / 127, 3: key / 127}.get(source & 0xFF, CONTROLLERS.get(source & 0xFF, 0.0))
    if source & 0xFF == 0:
        return 1.0
    if source & 0x100:
        x = 1 - x
    kind, bipolar = source >> 10, source & 0x200
    sign = 1
    if bipolar:
        x = 2 * x - 1
        sign, x = (1 if x >= 0 else -1), abs(x)
    if kind == 1:  # concave
        x = min(1, -40 / 96 * np.log10(max(1e-9, 1 - x)))
    elif kind == 2:  # convex
        x = max(0, 1 + 40 / 96 * np.log10(max(1e-9, x)))
    elif kind == 3:  # switch
        if bipolar:
            return sign
        x = float(x >= .5)
    return sign * x


def _time(cents):
    return 2 ** (max(-12000, min(8000, cents)) / 1200)


def _hz(cents):
    return 8.176 * 2 ** (cents / 1200)


class SoundFont:
    def __init__(self, path):
        with open(path, "rb") as file:
            data = file.read()
        if data[:4] != b"RIFF" or data[8:12] != b"sfbk":
            raise SoundFontError(f"{path} is not a SoundFont 2 file.")
        parts = {}
        for name, start, end in _chunks(data, 12, len(data)):
            if name == b"LIST":
                parts.update({n: (a, b) for n, a, b in _chunks(data, start + 4, end)})

        def table(name, dtype):
            start, end = parts[name]
            size = np.dtype(dtype).itemsize
            return np.frombuffer(data, dtype, (end - start) // size, start)

        try:
            start, end = parts[b"smpl"]
            self.audio = np.frombuffer(data, "<i2", (end - start) // 2, start)
            self.presets = table(b"phdr", [("name", "S20"), ("program", "<u2"), ("bank", "<u2"), ("bag", "<u2"), ("x", "<u4", 3)])
            self.instruments = table(b"inst", [("name", "S20"), ("bag", "<u2")])
            self.samples = table(b"shdr", [("name", "S20"), ("start", "<u4"), ("end", "<u4"), ("loop", "<u4"), ("loop_end", "<u4"),
                                           ("rate", "<u4"), ("key", "u1"), ("correction", "i1"), ("link", "<u2"), ("type", "<u2")])
            bag, gen = [("gen", "<u2"), ("mod", "<u2")], [("id", "<u2"), ("amount", "<i2")]
            mod = [("source", "<u2"), ("to", "<u2"), ("amount", "<i2"), ("by", "<u2"), ("transform", "<u2")]
            self.tables = {kind: (table(kind + b"bag", bag), table(kind + b"gen", gen), table(kind + b"mod", mod)) for kind in (b"p", b"i")}
        except (KeyError, ValueError) as error:
            raise SoundFontError(f"{path} is damaged or compressed.") from error
        self.index = {(int(p["bank"]), int(p["program"])): i for i, p in reversed(list(enumerate(self.presets[:-1])))}
        self.zones = {}

    def _bags(self, kind, headers, i, last):
        """The zones of one preset or instrument, with its global zone folded in."""
        bags, gens, mods = self.tables[kind]
        shared, shared_mods = {}, {}
        for n, b in enumerate(range(headers[i]["bag"], headers[i + 1]["bag"])):
            found = {int(g["id"]): int(g["amount"]) for g in gens[bags[b]["gen"]:bags[b + 1]["gen"]]}
            moved = {(int(m["source"]), int(m["to"]), int(m["by"]), int(m["transform"])): int(m["amount"])
                     for m in mods[bags[b]["mod"]:bags[b + 1]["mod"]]}
            if last not in found:
                if n == 0:
                    shared, shared_mods = found, moved
                continue
            yield {**shared, **found}, {**shared_mods, **moved}

    def _zones(self, bank, program):
        if (bank, program) in self.zones:
            return self.zones[bank, program]
        if (bank, program) not in self.index:
            raise SoundFontError(f"The SoundFont has no preset {bank}:{program}.")
        full = 127 << 8
        limits = lambda found, name: (found.get(name, full) & 0xFF, (found.get(name, full) >> 8) & 0xFF)
        out = []
        for outer, outer_mods in self._bags(b"p", self.presets, self.index[bank, program], INSTRUMENT):
            add = np.zeros(61)
            for name, amount in outer.items():
                if name < 61 and name not in INSTRUMENT_ONLY:
                    add[name] = amount
            for inner, inner_mods in self._bags(b"i", self.instruments, outer[INSTRUMENT], SAMPLE):
                values = DEFAULTS.copy()
                for name, amount in inner.items():
                    if name < 61:
                        values[name] = amount
                ranges = [limits(found, name) for found in (outer, inner) for name in (KEY_RANGE, VELOCITY_RANGE)]
                mods = [*{**VELOCITY_TO_VOLUME, **inner_mods}.items(), *outer_mods.items()]
                out.append((ranges, values + add, mods))
        self.zones[bank, program] = out
        return out

    def note(self, bank, program, key, velocity, held, attack=0.0, swell=0.0, vibrato=0.0, scoop=0.0):
        """One finished note as (samples, 2) float32. key: MIDI note. velocity: 1-127. held: seconds.

        What a player adds: attack (s) eases the note in, swell (dB) grows and relaxes it,
        vibrato (cents) arrives late, scoop (cents) starts it slightly flat.
        """
        key, velocity = int(max(0, min(127, key))), int(max(1, min(127, velocity)))
        voices = [
            self._voice(values, mods, key, velocity, held, vibrato, scoop)
            for ranges, values, mods in self._zones(bank, program)
            if all(low <= v <= high for (low, high), v in zip(ranges, (key, velocity, key, velocity)))
        ]
        voices = [v for v in voices if v is not None]
        out = np.zeros((max((len(v) for v in voices), default=1), 2), np.float32)
        for voice in voices:
            out[:len(voice)] += voice
        if attack or swell:
            t = np.arange(len(out)) / SR
            gain = np.sin(np.clip(t / attack, 0, 1) * np.pi / 2) if attack else 1.0
            if swell:
                gain = gain * 10 ** (swell * (np.sin(np.clip(t / held, 0, 1) ** .8 * np.pi) - .5) / 20)
            out *= np.asarray(gain, np.float32)[:, None]
        return out

    def _voice(self, gen, mods, key, velocity, held, vibrato=0.0, scoop=0.0):
        gen = gen.copy()
        gen[ATTENUATION] *= .4  # as the original hardware did, and as banks are tuned for
        for (source, to, by, _transform), amount in mods:
            if to < 61:
                gen[to] += amount * _curve(source, key, velocity) * _curve(by, key, velocity)
        key = int(gen[FIXED_KEY]) if gen[FIXED_KEY] >= 0 else key
        info = self.samples[int(gen[SAMPLE])]
        if info["type"] & 0x8000 or not info["rate"]:
            return None
        begin = int(info["start"] + gen[0] + gen[4] * 32768)
        end = min(len(self.audio) - 3, int(info["end"] + gen[1] + gen[12] * 32768))
        loop = int(info["loop"] + gen[2] + gen[45] * 32768)
        loop_end = int(info["loop_end"] + gen[3] + gen[50] * 32768)
        mode = int(gen[MODES]) & 3
        looped = mode in (1, 3) and begin <= loop and loop + 1 < loop_end <= len(self.audio) - 3
        if end - begin < 4:
            return None

        off = max(1, int(held * SR))
        release = _time(gen[VOLUME_ENV + 5])
        n = off + int(min(MAX_TAIL, max(.01, release * .8)) * SR)  # 80 dB down
        root = gen[ROOT] if gen[ROOT] >= 0 else (int(info["key"]) if info["key"] <= 127 else 60)
        cents = (key - root) * gen[SCALE] + gen[COARSE] * 100 + gen[FINE] + int(info["correction"])
        ratio = 2 ** (cents / 1200) * float(info["rate"]) / SR
        if not looped:
            bend = max(0, gen[MOD_ENV_PITCH]) + abs(gen[MOD_LFO_PITCH]) + abs(gen[VIB_LFO_PITCH]) + vibrato
            n = min(n, int((end - begin) / (ratio * 2 ** (-bend / 1200))) + 1)

        t = np.arange(n) / SR
        lfo = lambda delay, rate: self._lfo(t, _time(gen[delay]), _hz(gen[rate]))
        wants = lambda *names: any(abs(gen[name]) > .5 for name in names)
        mod_env = self._mod_env(t, gen, key, off / SR) if wants(MOD_ENV_PITCH, MOD_ENV_FC) else 0
        mod_lfo = lfo(MOD_LFO_DELAY, MOD_LFO_RATE) if wants(MOD_LFO_PITCH, MOD_LFO_FC, MOD_LFO_VOLUME) else 0
        if vibrato or scoop or wants(MOD_ENV_PITCH, MOD_LFO_PITCH, VIB_LFO_PITCH):
            bend = mod_env * gen[MOD_ENV_PITCH] + mod_lfo * gen[MOD_LFO_PITCH]
            if wants(VIB_LFO_PITCH):
                bend = bend + lfo(VIB_LFO_DELAY, VIB_LFO_RATE) * gen[VIB_LFO_PITCH]
            if vibrato:
                bend = bend + vibrato * np.sin(2 * np.pi * 5.3 * t) * np.clip((t - .22) / .4, 0, 1)
            if scoop:
                bend = bend - scoop * np.exp(-t / .045)
            steps = ratio * 2 ** (np.broadcast_to(bend, n) / 1200)
            at = begin + np.concatenate([[0], np.cumsum(steps[:-1])])
        else:
            at = begin + np.arange(n) * ratio
        if looped:
            wrap = lambda p: np.where(p >= loop_end, loop + (p - loop) % (loop_end - loop), p)
            if mode == 3 and n > off:  # plays out the rest of the recording once released
                at[off:] += wrap(at[off]) - at[off]
                at[:off] = wrap(at[:off])
            else:
                at = wrap(at)
        inside = at < end if not looped or mode == 3 else None
        at = np.clip(at, begin, len(self.audio) - 3)
        x = self._read(at, begin)
        if inside is not None:
            x *= inside

        cutoff = gen[FILTER_FC] + np.broadcast_to(mod_env * gen[MOD_ENV_FC] + mod_lfo * gen[MOD_LFO_FC], n)
        x = self._filter(x, cutoff, gen[FILTER_Q])
        x *= self._volume_env(t, gen, key, off / SR)
        if wants(MOD_LFO_VOLUME):
            x *= 10 ** (mod_lfo * gen[MOD_LFO_VOLUME] / 200)
        x *= 10 ** (-max(0, gen[ATTENUATION]) / 200)
        fade = min(n, 220)
        x[-fade:] *= np.linspace(1, 0, fade)
        angle = (np.clip(gen[PAN], -500, 500) / 1000 + .5) * np.pi / 2
        return np.stack([x * np.cos(angle), x * np.sin(angle)], 1).astype(np.float32)

    def _read(self, at, begin):
        """Four-point (Hermite) interpolation."""
        i = at.astype(np.int64)
        f = at - i
        a, b, c, d = (self.audio[np.maximum(i + k, begin)] / 32768 for k in (-1, 0, 1, 2))
        return ((.5 * (d - a) + 1.5 * (b - c)) * f + a - 2.5 * b + 2 * c - .5 * d) * f * f + .5 * (c - a) * f + b

    @staticmethod
    def _lfo(t, delay, rate):
        phase = np.maximum(0, t - delay) * rate + .25  # a triangle that starts at zero, going up
        return 1 - 4 * np.abs(phase % 1 - .5)

    @staticmethod
    def _stages(gen, first, key):
        delay, attack, hold, decay = (_time(gen[first + i]) for i in range(4))
        hold *= 2 ** (gen[first + 6] * (60 - key) / 1200)
        decay *= 2 ** (gen[first + 7] * (60 - key) / 1200)
        return delay, delay + attack, delay + attack + hold, decay

    def _mod_env(self, t, gen, key, off):
        delay, peak, falls, decay = self._stages(gen, MOD_ENV, key)
        floor = 1 - np.clip(gen[MOD_ENV + 4], 0, 1000) / 1000

        def level(t):
            rise = np.clip((t - delay) / (peak - delay), 1e-9, 1)
            up = np.clip(1 + 40 / 96 * np.log10(rise), 0, 1)
            return np.where(t < delay, 0, np.where(t < peak, up, np.maximum(floor, 1 - np.maximum(0, t - falls) / decay)))

        out = level(t)
        after = t >= off
        out[after] = np.maximum(0, level(np.array([off]))[0] - (t[after] - off) / _time(gen[MOD_ENV + 5]))
        return out

    def _volume_env(self, t, gen, key, off):
        delay, peak, falls, decay = self._stages(gen, VOLUME_ENV, key)
        floor = -np.clip(gen[VOLUME_ENV + 4], 0, 1440) / 10

        def level(t):  # dB
            rise = np.clip((t - delay) / (peak - delay), 1e-5, 1)
            return np.where(t < peak, 20 * np.log10(rise), np.maximum(floor, -100 * np.maximum(0, t - falls) / decay))

        out = level(t)
        after = t >= off
        out[after] = level(np.array([off]))[0] - 100 * (t[after] - off) / _time(gen[VOLUME_ENV + 5])
        return 10 ** (np.maximum(out, -120) / 20)

    @staticmethod
    def _filter(x, cents, resonance):
        resonance = np.clip(resonance, 0, 960)
        if cents.min() >= 13400 and resonance < 1:
            return x
        q = 10 ** ((resonance / 10 - 3.01) / 20)

        def design(c):
            w = 2 * np.pi * np.clip(_hz(c), 20, SR * .45) / SR
            alpha, cos = np.sin(w) / (2 * q), np.cos(w)
            gain = (1 - cos) / (1 + alpha) / np.sqrt(max(1, q))
            return [gain / 2, gain, gain / 2], [1, -2 * cos / (1 + alpha), (1 - alpha) / (1 + alpha)]

        if np.ptp(cents) < 1:
            return lfilter(*design(cents[0]), x)
        out, state = np.empty_like(x), np.zeros(2)
        for start in range(0, len(x), BLOCK):
            out[start:start + BLOCK], state = lfilter(*design(cents[start]), x[start:start + BLOCK], zi=state)
        return out
