"""Character: written riffs through amps, grit, space and gestures. The parts of a song that aren't polite.

Riffs are text, one string per bar, like melodies but with playing styles after the length:

  "B1:.5m*3 C2:.5 F2:2d"   three palm mutes, an open power chord, a held tritone

  (none) power chord   s single note   d root and tritone   n root and minor second
  m palm mute          t tremolo picking (16ths)            p pinch harmonic
  v wide vibrato       w dive: the pitch falls away          r ring on past the next note
  g glide in from the note before (synth tones)

Beats are text too, one character per 16th: "9...5..r" - 1-9 how hard, r a fast double, t a fast triple, . nothing.
Chord rhythms (comp) are the same, and "-" holds the chord on: "9--.9.".
"""

import re
from fractions import Fraction

import numpy as np
from scipy.ndimage import maximum_filter1d
from scipy.signal import butter, fftconvolve, resample_poly, sosfilt

from .theory import note_to_midi

SR = 44100
TONES = ("chainsaw", "crunch", "solo", "chorus", "clean", "bass", "808", "reese", "supersaw", "glass", "acid")
SYNTHS = ("808", "reese", "supersaw", "glass", "acid")
DRUMS = ("kick", "snare", "hat", "open", "crash", "ride", "china", "low_tom", "mid_tom", "rim", "clap", "shaker", "tambourine", "conga", "conga_low", "cowbell")
GESTURES = ("boom", "toll", "wind", "drone", "reverse", "feedback", "scrape", "crackle", "stop")
PEDALS = ("fuzz", "wah", "phaser", "chorus", "flanger", "tremolo", "delay", "reverb")  # in the order they are wired
TRAITS = ("dark", "grit", "space", "unstable", "pump")

RIFF_RE = re.compile(r"(?:([A-Ga-g](?:#|b)?-?\d)|[-rRzZ])(?::(\d*\.?\d+(?:/\d+)?))?([a-z]*)(?:\*(\d+))?$")


# ---------- riff text ----------

def parse_riff(bars, beats):
    """-> [(start beat, length, midi, styles)]. Every bar is cut to its length; unreadable words are skipped."""
    out = []
    for i, bar in enumerate(bars):
        at, end = Fraction(i * beats), Fraction((i + 1) * beats)
        for word in str(bar).split():
            match = RIFF_RE.match(word)
            if not match:
                continue
            name, length, styles, times = match.groups()
            try:
                length = Fraction(length or 1)
            except ZeroDivisionError:
                continue
            for _ in range(min(64, int(times or 1))):
                if at >= end or length <= 0:
                    break
                if name:
                    out.append((at, min(length, end - at), note_to_midi(name), styles))
                at += length
    return out


def shift_riff(bars, semitones, key):
    """The same riff in another key."""
    note = re.compile(r"(?<!\S)[A-Ga-g](?:#|b)?-?\d")
    return [note.sub(lambda m: key.note_name(note_to_midi(m.group()) + semitones), bar) for bar in bars]


# ---------- filters ----------

def filt(x, f, kind="lowpass", order=2):
    return sosfilt(butter(order, f, kind, fs=SR, output="sos"), x)


def peak(x, f, gain_db, q=1.0):
    """Boost or cut around one frequency."""
    a, w = 10 ** (gain_db / 40), 2 * np.pi * f / SR
    s, c = np.sin(w) / (2 * q), np.cos(w)
    a0 = 1 + s / a
    return sosfilt([[(1 + s * a) / a0, -2 * c / a0, (1 - s * a) / a0, 1, -2 * c / a0, (1 - s / a) / a0]], x)


def morph(x, where, low, high, q, bands=9):
    """A resonant band-pass that moves. `where` runs 0-1 between low and high Hz: a crossfade along fixed filters."""
    at, out = np.clip(where, 0, 1) * (bands - 1), 0
    for i in range(bands):
        weight = np.clip(1 - np.abs(at - i), 0, 1)
        if weight.any():
            f = low * (high / low) ** (i / (bands - 1))
            out = out + weight * filt(x, [f / 2 ** (.5 / q), f * 2 ** (.5 / q)], "bandpass", 1)
    return out


# ---------- guitar ----------

def string(midi, d, styles, rng):
    """One plucked electric string, straight from the pickup."""
    t = np.arange(max(1, int(d * SR))) / SR
    mute = "m" in styles
    bend = np.zeros(len(t))
    if "v" in styles:
        bend = .55 * np.sin(2 * np.pi * 5.2 * t) * np.clip((t - .12) / .25, 0, 1)
    if "w" in styles:
        bend = bend - 22 * np.clip((t - .15) / max(.3, d - .15), 0, 1) ** 1.5
    bend = bend + .25 * np.exp(-t * 30)  # a hard pick pulls the string sharp
    f = 440 * 2 ** ((midi - 69) / 12)
    phase = 2 * np.pi * f * np.cumsum(2 ** (bend / 12)) / SR
    pinch, pick_at = "p" in styles, rng.uniform(.10, .16)
    x = np.zeros(len(t))
    for k in range(1, 25):
        if f * k > 9000:
            break
        loud = np.sin(np.pi * k * pick_at) / k ** .75
        if pinch:
            loud *= 3.5 if k in (5, 6, 7) else .12
        fade = (13 + 2.2 * k) if mute else (.35 + .11 * k)
        x += loud * np.sin(k * phase * np.sqrt(1 + .00006 * k * k) + rng.uniform(0, 6.28)) * np.exp(-t * fade)
    n = min(len(t), int(.012 * SR))
    x[:n] += filt(rng.standard_normal(n), 1800, "highpass") * np.linspace(1, 0, n) ** 2 * (.5 if mute else .3)
    edge = min(int(.004 * SR), len(t) // 2)
    if edge:
        x[-edge:] *= np.linspace(1, 0, edge)
    return x


def synth_note(tone, midi, d, styles, before, rng):
    """One note of a synth tone, stereo. `before`: the pitch to glide from, or None."""
    t = np.arange(max(1, int((d + .05) * SR))) / SR
    pitch = np.full(len(t), float(midi))
    if "g" in styles and before is not None:
        pitch += (before - midi) * np.exp(-t / max(.02, min(.09, d * .2)))
    if "w" in styles:
        pitch -= 24 * np.clip(t / d, 0, 1) ** 1.5
    if "v" in styles:
        pitch += .4 * np.sin(2 * np.pi * 5.5 * t) * np.clip((t - .15) / .25, 0, 1)
    f = 440 * 2 ** ((pitch - 69) / 12)
    edge = np.clip(np.minimum(t / .003, (t[-1] - t) / .045), 0, 1)

    def saw(detune):  # band-limited enough: the steps are smoothed over one sample
        step = f * 2 ** (detune / 12) / SR
        p = (rng.random() + np.cumsum(step)) % 1
        y = 2 * p - 1
        low, high = p < step, p > 1 - step
        x = p[low] / step[low]
        y[low] -= x + x - x * x - 1
        x = (p[high] - 1) / step[high]
        y[high] -= x * x + x + x + 1
        return y

    if tone == "808":
        phase = 2 * np.pi * np.cumsum(f * (1 + 1.6 * np.exp(-t * 55))) / SR
        x = np.sin(phase) * np.exp(-t * .9)
        buzz = filt(filt(np.tanh(9 * x + .8), 150, "highpass"), 3500)  # harmonics that small speakers can play
        x = np.tanh(2.2 * x) + .4 * buzz + .5 * filt(rng.standard_normal(len(t)), 2500, "highpass") * np.exp(-t * 200)
        return np.stack([x, x], 1) * edge[:, None]
    if tone == "reese":
        sides = []
        for turn in (0, 1.4):
            x = np.tanh(.8 * (saw(-.13 - turn * .02) + saw(.12 + turn * .02) + .35 * saw(-12)))
            open_ = .5 + .5 * np.sin(2 * np.pi * .9 * t + turn)
            sides.append(filt(x, 700) * (1 - open_) + peak(peak(filt(x, 3800), 650, 6, 1.5), 1900, 7, 1.5) * open_)
        return np.stack(sides, 1) * edge[:, None]
    if tone == "supersaw":
        chord = (0, 7, 12) if not set(styles) & set("sgw") else (0,)
        sides = [sum(saw(k + detune + side * .015) for k in chord for detune in (-.17, -.06, .05, .16)) for side in (-1, 1)]
        body = np.exp(-t * (12 if "m" in styles else 1.2)) * .8 + (0 if "m" in styles else .2)
        return np.stack([filt(x, 7500) for x in sides], 1) / len(chord) * (edge * body)[:, None]
    if tone == "acid":  # one saw through a filter that snaps shut
        x = saw(0)
        shape = np.exp(-t * (16 if "m" in styles else 7)) * rng.uniform(.55, 1)
        x = np.tanh(1.6 * (.5 * filt(x, 420) + 3.2 * morph(x, shape, 260, 3400, 3.2)))
        return np.stack([x, x], 1) * edge[:, None]
    phase = 2 * np.pi * np.cumsum(f) / SR  # glass
    x = np.sin(phase + 1.8 * np.exp(-t * 14) * np.sin(3.5 * phase)) * np.exp(-t * 2.2) + .25 * np.sin(4 * phase) * np.exp(-t * 9)
    return np.stack([x, x], 1) * edge[:, None]


def intervals(styles, tone):
    if tone in ("solo", "chorus", "clean", "bass") or any(s in styles for s in "stpvw"):
        return (0,)
    return (0, 6) if "d" in styles else (0, 13) if "n" in styles else (0, 7, 12)


# drive in, second stage, low cut before the drive, then the speaker: (Hz, dB, Q)
AMPS = {
    "chainsaw": (34, 5, 130, ((105, 4, 1), (480, -3, 1), (980, 7, .8), (1350, 5, 1), (3200, 6, .8)), 7500),
    "crunch": (12, 3, 100, ((115, 4, 1), (420, -4, .8), (1700, 3, .8), (3100, 6, .8)), 6800),
    "solo": (22, 3, 200, ((700, 4, .7), (1900, 4, .8)), 5600),
}


def amp(x, tone):
    """High-gain preamp, noise gate and speaker cabinet for a whole guitar track, so notes smear together as they do in an amp."""
    drive, second, low, voicing, top = AMPS[tone]
    level = maximum_filter1d(np.abs(x), int(.02 * SR))
    loud = np.percentile(level[level > 1e-4], 80) if np.any(level > 1e-4) else 1
    gate = filt(np.clip(level / (loud * .05) - .4, 0, 1), 60, order=1)
    out = np.empty(len(x), np.float32)
    x = filt(x / loud, low, "highpass")
    x = peak(x, 850, 5, .7)
    step, lap = SR * 15, 256
    for start in range(0, len(x), step):  # oversampled, in pieces to keep memory down
        a, b = max(0, start - lap), min(len(x), start + step + lap)
        y = resample_poly(x[a:b], 4, 1)
        y = np.tanh(y * drive + .25) - np.tanh(.25)  # lopsided, like a valve
        y = np.tanh(y * second)
        end = min(len(x), start + step)
        out[start:end] = resample_poly(y, 1, 4)[start - a:end - a]
    out = filt(out, 75, "highpass")
    for f, gain, q in voicing:
        out = peak(out, f, gain, q)
    return filt(filt(out, top, order=4), top * 1.3) * gate


def swirl(x, depth=.0035, rate=.45):
    """Chorus: two copies whose delay drifts in opposite directions. Mono in, stereo out."""
    at = np.arange(len(x))
    sides = []
    for turn in (0, np.pi):
        late = (.009 + depth * np.sin(2 * np.pi * rate * at / SR + turn)) * SR
        sides.append(.75 * x + .65 * np.interp(at - late, at, x))
    return np.stack(sides, 1)


# ---------- pedals: stereo in, stereo out ----------

def moved(x, late):
    """x, delayed by a changing number of seconds."""
    at = np.arange(len(x))
    return np.interp(at - late * SR, at, x)


def sweep(x, rate, low, high, turn=0.0):
    """A delay time that drifts between low and high, in seconds."""
    return low + (high - low) * (.5 + .5 * np.sin(2 * np.pi * rate * np.arange(len(x)) / SR + turn))


def chorus(x):
    out = np.empty_like(x)
    for c in (0, 1):
        voices = sum(moved(x[:, c], sweep(x, rate, .008, .016, c * np.pi + k)) for k, rate in enumerate((.37, .61)))
        out[:, c] = .7 * x[:, c] + .5 * voices
    return out


def flanger(x):
    """Jet sweep: a very short drifting delay, fed back into itself."""
    out = np.empty_like(x)
    for c in (0, 1):
        late, tap, total = sweep(x, .14, .0008, .0065, c * 1.2), x[:, c], x[:, c].copy()
        for _ in range(4):
            tap = -.68 * moved(tap, late)
            total += tap
        out[:, c] = total
    return out


def wah(x, rate):
    """A foot rocking in time."""
    rock = .5 - .5 * np.cos(2 * np.pi * rate * np.arange(len(x)) / SR)
    return np.stack([.25 * x[:, c] + 1.6 * morph(x[:, c], rock, 380, 2300, 2.2) for c in (0, 1)], 1)


def phaser(x):
    """Two notches drifting slowly through the sound, out of step left and right."""
    out = np.empty_like(x)
    for c in (0, 1):
        turn = 2 * np.pi * .19 * np.arange(len(x)) / SR + c * 1.3
        out[:, c] = x[:, c] - 1.5 * morph(x[:, c], .5 + .5 * np.sin(turn), 240, 1500, 1.2) - 1.3 * morph(x[:, c], .5 + .5 * np.sin(turn + .5), 900, 5000, 1.2)
    return out


def tremolo(x, rate):
    wave = .5 + .5 * np.tanh(2 * np.sin(2 * np.pi * rate * np.arange(len(x)) / SR))
    return x * (.35 + .65 * wave)[:, None]


def fuzz(x):
    loud = np.percentile(np.abs(x), 98) or 1
    return np.stack([peak(filt(np.tanh(x[:, c] / loud * 14 + .3) - np.tanh(.3), 5200), 900, -4) for c in (0, 1)], 1) * loud


# ---------- whole parts ----------

def grind(x, amount, split=180, top=6500):
    """Distortion above `split` Hz, mixed with the clean sound, so the low end keeps its weight."""
    if amount <= 0:
        return x
    out = np.empty_like(x)
    loud = np.percentile(np.abs(x[np.abs(x) > 1e-4]), 97) if np.any(np.abs(x) > 1e-4) else 1
    for c in range(x.shape[1]):
        low = filt(x[:, c], split)
        y = filt(np.tanh((x[:, c] - low) / loud * (2 + 9 * amount)), top) * loud
        out[:, c] = np.tanh(low / loud * (1 + amount)) * loud / (1 + amount / 2) + (x[:, c] - low) * (1 - amount) + y * amount
    return out


def warp(x, amount, rng):
    """A worn tape: slow wow and a little flutter."""
    if amount <= 0:
        return x
    at = np.arange(len(x))
    t = at / SR
    a, b = rng.uniform(0, 6.28, 2)
    move = .0045 * np.sin(2 * np.pi * .43 * t + a) + .0011 * np.sin(2 * np.pi * 1.7 * t + b) + .00012 * np.sin(2 * np.pi * 7.3 * t)
    where = at + move * amount * SR
    return np.stack([np.interp(where, at, x[:, c]) for c in (0, 1)], 1).astype(np.float32)


def gated(x, wet, rng, secs=.26):
    """The 1980s drum sound: a big room that slams shut."""
    n = int(secs * SR)
    out = x.copy()
    for c in (0, 1):
        room = filt(rng.standard_normal(n), [250, 5500], "bandpass") * np.linspace(1, .55, n)
        room /= np.sqrt(np.sum(room ** 2))
        out[:, c] += wet * fftconvolve(filt(x[:, c], 160, "highpass"), room.astype(np.float32))[:len(x)]
    return out


def breakbeat(x, pitch, rng):
    """One hit of a sampled break: played too fast, cut short and squashed, with some crack put back."""
    speed, fade, low = {36: (1.3, 34, 45), 38: (1.38, 30, 150), 37: (1.3, 40, 300), 42: (1.12, 60, 5000), 46: (1.1, 24, 4000),
                        51: (1.15, 30, 3500), 49: (1.1, 5, 2500)}.get(pitch, (1.25, 24, 90))
    at = np.arange(0, len(x) - 1, speed)
    x = np.stack([np.interp(at, np.arange(len(x)), x[:, c]) for c in range(x.shape[1])], 1) if x.ndim == 2 else np.repeat(np.interp(at, np.arange(len(x)), x)[:, None], 2, 1)
    t = np.arange(len(x)) / SR
    x = x / max(1e-9, np.abs(x).max())
    if pitch == 36:
        thump = np.sin(2 * np.pi * np.cumsum(58 + 170 * np.exp(-t * 60)) / SR) * np.exp(-t * 20)
        x = .45 * x + .8 * thump[:, None] + .35 * (filt(rng.standard_normal(len(t)), [1800, 7000], "bandpass") * np.exp(-t * 320))[:, None]
    elif pitch == 38:
        body = np.sin(2 * np.pi * np.cumsum(225 + 160 * np.exp(-t * 90)) / SR) * np.exp(-t * 34)
        rattle = np.stack([filt(rng.standard_normal(len(t)), [1000, 9500], "bandpass") for _ in (0, 1)], 1) * (np.exp(-t * 24) + .8 * np.exp(-t * 160))[:, None]
        x = .5 * x + .42 * body[:, None] + .85 * rattle
    x = np.stack([filt(x[:, c], low, "highpass") for c in (0, 1)], 1) * np.exp(-t * fade)[:, None]
    x = np.tanh(2.2 * x / max(1e-9, np.abs(x).max()))
    return x[:int(SR * min(1.2, 7 / fade))] * {42: .3, 46: .32, 51: .3, 49: .5}.get(pitch, .85 if pitch == 36 else .8)


# ---------- gestures ----------

def _boom(t, f, rng):
    x = np.sin(2 * np.pi * np.cumsum(31 + 75 * np.exp(-t * 7)) / SR) * np.exp(-t * 1.5)
    return np.tanh(x * 2.6)


def _toll(t, f, rng):
    """A big church bell: its partials don't line up, and the low ones ring longest."""
    parts = ((.5, .7, .35), (1, 1, .5), (1.19, .8, .7), (1.51, .5, .9), (2, .9, 1.1), (2.52, .4, 1.8), (2.67, .35, 2), (3.01, .4, 2.6), (4.12, .25, 4), (5.43, .15, 6))
    x = sum(g * np.sin(2 * np.pi * f * r * t * (1 + .0006 * k) + k) * np.exp(-t * fade) for k, (r, g, fade) in enumerate(parts))
    return x + filt(rng.standard_normal(len(t)), [900, 4000], "bandpass") * np.exp(-t * 60) * .8


def _wind(t, f, rng):
    x, sides = rng.standard_normal((2, len(t))), []
    for c in (0, 1):
        gust = .5 + .5 * np.sin(2 * np.pi * .11 * t + c + rng.uniform(0, 6)) * np.sin(2 * np.pi * .047 * t + 1)
        sides.append(filt(x[c], [120, 380], "bandpass") * (1.1 - gust * .6) + 1.6 * filt(x[c], [520, 760], "bandpass") * gust ** 2)
    edge = np.clip(np.minimum(t, t[-1] - t) / min(1.5, t[-1] / 3), 0, 1)
    return np.stack(sides, 1) * edge[:, None]


def _drone(t, f, rng):
    """Low strings that disagree: the root, a slightly wrong root and a minor second above."""
    sides = []
    for detune in (-.09, .08):
        x = 0
        for step, gain in ((0, 1), (detune, 1), (12.05, .35), (13, .3)):
            p = (f * 2 ** (step / 12) * t + rng.random()) % 1
            x = x + gain * (2 * p - 1)
        breathe = .5 + .5 * np.sin(2 * np.pi * .13 * t + rng.uniform(0, 6))
        sides.append(filt(x, 260, order=4) * (1 - breathe * .5) + filt(x, 850, order=4) * breathe * .5)
    edge = np.clip(np.minimum(t / 1.2, (t[-1] - t) / .8), 0, 1)
    return np.stack(sides, 1) * edge[:, None]


def _reverse(t, f, rng):
    sides = [filt(rng.standard_normal(len(t)), 1800, "highpass") * (t / t[-1]) ** 3.5 for _ in (0, 1)]
    return np.stack(sides, 1)


def _feedback(t, f, rng):
    """A held note that lets go and howls an octave and a fifth up."""
    howl = np.clip((t / t[-1] - .15) / .45, 0, 1)
    wobble = 1 + .004 * np.sin(2 * np.pi * 4.6 * t) * howl
    phase = 2 * np.pi * f * np.cumsum(wobble) / SR
    x = np.sin(phase) * (1 - .7 * howl) + 1.1 * howl * np.sin(3 * phase + .4) + .3 * howl * np.sin(4.02 * phase)
    x = np.tanh(3 * (x + .05 * rng.standard_normal(len(t))))
    return filt(x, [180, 4200], "bandpass") * np.clip(t / .5, 0, 1) * np.clip((t[-1] - t) / (t[-1] * .25), 0, 1)


def _scrape(t, f, rng):
    rate = 90 + 900 * (t / t[-1]) ** 1.6
    x = np.sign(np.sin(2 * np.pi * np.cumsum(rate) / SR)) * (.5 + .5 * rng.standard_normal(len(t)))
    return filt(np.tanh(2 * filt(x, [700, 4200], "bandpass")), 5000) * np.sin(np.pi * t / t[-1]) ** .5


def _crackle(t, f, rng):
    """Dust on a record."""
    x = np.zeros((len(t), 2))
    for _ in range(int(t[-1] * 14)):
        x[rng.integers(len(t)), rng.integers(2)] = rng.normal(0, 1) * rng.choice((.3, .5, 1), p=(.6, .3, .1))
    return np.stack([filt(x[:, c], [900, 7000], "bandpass") for c in (0, 1)], 1) + .006 * filt(rng.standard_normal(len(t)), [300, 5000], "bandpass")[:, None]


MAKE = {"crackle": (_crackle, None), "boom": (_boom, 3.0), "toll": (_toll, 8.0), "wind": (_wind, None), "drone": (_drone, None),
        "reverse": (_reverse, None), "feedback": (_feedback, None), "scrape": (_scrape, None)}
LOUD = {"crackle": .09, "boom": .8, "toll": .4, "wind": .12, "drone": .28, "reverse": .3, "feedback": .22, "scrape": .25}


def gesture(kind, secs, midi, rng):
    """A one-off sound at a fixed peak level, ready to place."""
    make, fixed = MAKE[kind]
    t = np.arange(int(max(.1, fixed or secs) * SR)) / SR
    x = np.asarray(make(t, 440 * 2 ** ((midi - 69) / 12), rng))
    x = x if x.ndim == 2 else np.stack([x, x], 1)
    return (x * (LOUD[kind] / max(1e-9, np.abs(x).max()))).astype(np.float32)
