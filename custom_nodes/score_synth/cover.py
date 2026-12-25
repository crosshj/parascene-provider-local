"""Draw cover art from a song: time runs clockwise, pitch runs outward."""

import colorsys
import math
import random

from .score import timeline, total_bars
from .theory import parse_key

DRAW, SIZE = 2048, 1024


def _color(hue, saturation, value):
    return tuple(round(c * 255) for c in colorsys.hsv_to_rgb(hue % 1, saturation, value))


def draw_cover(song, notes):
    """-> a 1024x1024 RGB Pillow image."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter

    key = parse_key(song["key"])
    rng = random.Random(f"{song['seed']}:{song['title']}")
    # Neighbouring keys on the circle of fifths get neighbouring colours.
    hue = ((key.sharps + 6) / 13 + rng.uniform(-.04, .04)) % 1
    accent = hue + rng.choice((.42, .5, .58, .33))
    dark = _color(hue, .75, .10 if key.minorish else .20)
    glow = _color(hue + .04, .70, .34 if key.minorish else .50)
    middle = DRAW / 2

    base = Image.new("RGB", (256, 256))
    light = (rng.uniform(.25, .75), rng.uniform(.2, .6))
    base.putdata([
        tuple(round(a + (b - a) * max(0, 1 - math.hypot(x / 255 - light[0], y / 255 - light[1]) * 1.25) ** 1.6) for a, b in zip(dark, glow))
        for y in range(256) for x in range(256)
    ])
    base = base.resize((DRAW, DRAW), Image.BICUBIC)

    length = max(1, total_bars(song) * song["beats"])
    angle = lambda beat: -90 + 360 * beat / length
    ink = Image.new("RGB", (DRAW, DRAW))
    pen = ImageDraw.Draw(ink)

    def arc(start, beats, radius, width, color):
        box = [middle - radius, middle - radius, middle + radius, middle + radius]
        a, b = angle(start), angle(min(length, start + beats))
        pen.arc(box, a, max(b, a + .35), fill=color, width=width)

    # Sections: a thin outer ring, one shade per section name.
    names = list(song["sections"])
    for bar, name, _shift, section in timeline(song):
        shade = _color(accent + names.index(name) * .07, .55, .75)
        arc(bar * song["beats"] + .2, len(section["chords"]) * song["beats"] - .4, 930, 14, shade)

    pitched = [n for n in notes if n[0] in ("lead", "harmony") and n[1] < length]
    under = [n for n in notes if n[0] in ("bass", "pad", "keys") and n[1] < length]
    low = min((n[3] for n in pitched), default=60)
    high = max(max((n[3] for n in pitched), default=72), low + 12)
    for part, start, beats, pitch, _velocity in under:
        radius = 170 + (pitch - 28) * 4.2
        arc(start, beats * .9, radius, 7 if part == "bass" else 4, _color(hue + .08, .55, .45 if part == "bass" else .28))
    for part, start, beats, pitch, _velocity in notes:
        if part == "drums" and pitch in (36, 38) and start < length:
            turn, r = math.radians(angle(start)), 880 if pitch == 38 else 855
            x, y = middle + r * math.cos(turn), middle + r * math.sin(turn)
            pen.ellipse([x - 4, y - 4, x + 4, y + 4], fill=_color(accent, .3, .55))
    for part, start, beats, pitch, _velocity in pitched:
        where = (pitch - low) / (high - low)
        color = _color(accent + where * .12, .62 - .3 * where, 1 if part == "lead" else .5)
        arc(start, beats, 430 + where * 370, 20 if part == "lead" else 9, color)

    small = ink.resize((512, 512), Image.BICUBIC)
    haze = small.filter(ImageFilter.GaussianBlur(14)).resize((DRAW, DRAW), Image.BICUBIC)
    halo = small.filter(ImageFilter.GaussianBlur(4)).resize((DRAW, DRAW), Image.BICUBIC)
    art = ImageChops.screen(ImageChops.screen(ImageChops.screen(base, haze), halo), ink)
    return art.resize((SIZE, SIZE), Image.LANCZOS)
