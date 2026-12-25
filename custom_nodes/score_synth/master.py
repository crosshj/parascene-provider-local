"""Mixing tools: loudness, compression, stereo width and limiting. Audio is (samples, 2) float32."""

import numpy as np
from scipy.ndimage import maximum_filter1d, uniform_filter1d
from scipy.signal import butter, resample_poly, sosfilt

SR = 44100
HOP = 64  # gain is worked out once per 64 samples, then interpolated


def db(x):
    return 10 ** (x / 20)


def amplify(x, gain_db):
    return x * np.float32(db(gain_db))  # float32 keeps long songs out of double precision


def _biquad(kind, f, q, gain=0.0):
    """The two K-weighting filters from ITU-R BS.1770, worked out for our sample rate."""
    k = np.tan(np.pi * f / SR)
    a0 = 1 + k / q + k * k
    a = [1, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0]
    if kind == "highpass":
        return [1, -2, 1, *a]
    vh = 10 ** (gain / 20)
    vb = vh ** 0.4996667741545416
    return [(vh + vb * k / q + k * k) / a0, 2 * (k * k - vh) / a0, (vh - vb * k / q + k * k) / a0, *a]


K_WEIGHT = np.array([
    _biquad("shelf", 1681.974450955533, 0.7071752369554196, 3.999843853973347),
    _biquad("highpass", 38.13547087602444, 0.5003270373238773),
])


def loudness(x):
    """Integrated loudness in LUFS. Silence and quiet tails don't count."""
    size, step = int(.4 * SR), int(.1 * SR)
    power = sum(np.square(sosfilt(K_WEIGHT, x[:, c])) for c in range(x.shape[1]))
    if len(power) < size:
        power = np.pad(power, (0, size - len(power)))
    total = np.concatenate([[0], np.cumsum(power)])
    at = np.arange(0, len(power) - size + 1, step)
    blocks = (total[at + size] - total[at]) / size
    blocks = blocks[blocks > 10 ** ((-70 + .691) / 10)]
    if not len(blocks):
        return -np.inf
    blocks = blocks[blocks > blocks.mean() / 10]
    return -.691 + 10 * np.log10(blocks.mean())


def _levels(x):
    """RMS level in dB for each hop, over both channels."""
    n = -(-len(x) // HOP)
    power = np.zeros(n * HOP, np.float32)
    power[:len(x)] = np.mean(np.square(x), axis=1)
    return 10 * np.log10(power.reshape(n, HOP).mean(1) + 1e-12)


def _smooth(reduction, attack, release):
    """Follow a gain reduction curve (dB, 0 or below): fast down, slow back up."""
    down, up = np.exp(-HOP / SR / attack), np.exp(-HOP / SR / release)
    out, state = np.empty(len(reduction)), 0.0
    for i, want in enumerate(reduction.tolist()):
        c = down if want < state else up
        state = want + (state - want) * c
        out[i] = state
    return out


def _apply(x, gain_db):
    centers = np.arange(len(gain_db)) * HOP + HOP / 2
    gain = np.interp(np.arange(len(x)), centers, db(gain_db)).astype(np.float32)
    return x * gain[:, None]


def compress(x, ratio, attack, release, above=0.0, knee=6.0):
    """Turn down what is louder than the track's own average level (plus `above` dB)."""
    level = _levels(x)
    heard = level[level > level.max() - 40]
    over = level - (10 * np.log10(np.mean(10 ** (heard / 10))) + above)
    bend = np.where(over <= -knee / 2, 0, np.where(over >= knee / 2, over, (over + knee / 2) ** 2 / (2 * knee)))
    return _apply(x, _smooth(-bend * (1 - 1 / ratio), attack, release))


def duck(x, key, depth):
    """Lower x by up to `depth` dB while `key` is playing."""
    level = _levels(key)
    playing = np.clip((level - (level.max() - 30)) / 15, 0, 1)
    return _apply(x, _smooth(-depth * playing, .03, .35))


def widen(x, width, spread=0.0):
    """Stereo width that disappears in mono: only the side signal (left minus right) changes.

    width: multiplies the side signal that is already there (0 = mono).
    spread: makes a side signal for centred sounds, from a short delay of the middle.
    """
    mid, side = x.mean(1), (x[:, 0] - x[:, 1]) / 2 * width
    if spread:
        late = int(.013 * SR)
        moved = np.zeros_like(mid)
        moved[late:] = mid[:-late]
        side = side + spread * moved
    if width or spread:  # low notes stay in the middle
        side = sosfilt(butter(2, 180, "highpass", fs=SR, output="sos"), side)
    return np.stack([mid + side, mid - side], 1).astype(np.float32)


def limit(x, ceiling_db=-1.0):
    """Look-ahead limiter. Measures between samples too, so the MP3 won't clip."""
    ceiling = db(ceiling_db)
    peak = np.zeros(len(x), np.float32)
    chunk = SR * 20
    for start in range(0, len(x), chunk):  # in pieces, to keep memory down
        low, high = max(0, start - 64), min(len(x), start + chunk + 64)
        over = np.abs(resample_poly(x[low:high], 4, 1, axis=0)).max(1).reshape(-1, 4).max(1)
        end = min(len(x), start + chunk)
        peak[start:end] = np.maximum(over, np.abs(x[low:high]).max(1))[start - low:end - low]
    window = 2 * int(.004 * SR) + 1
    need = np.minimum(1, ceiling / np.maximum(maximum_filter1d(peak, window), 1e-9))
    fast = uniform_filter1d(need, window)
    return x * fast[:, None].astype(np.float32)


def master(x, target):
    """Gentle glue compression, then a set loudness with safe peaks."""
    x = compress(x, 1.5, .03, .25, above=3)
    for _ in range(3):  # limiting costs a little loudness, so go round again
        y = limit(amplify(x, target - loudness(x)))
        missing = target - loudness(y)
        if abs(missing) < .2:
            break
        x = amplify(y, min(missing, 2))
    return y
