"""The menu: a language model picks ingredients by name, and this file writes the actual beats, bass and riffs.

A groove, a bassline, a riff and a color are independent, so they mix: reggae's groove with goth's colors is
goth reggae. Everything is written over the song's own chords and varied by the seed.
"""

import random
import re

from .feel import STRAIGHT

# ---------- grooves ----------
# beat: what always plays. pool: {drum: (how many to add per song, steps to choose from, how hard)}.
# last: laid over every fourth bar. light: drums kept when the energy is low. bpm: where it feels right.

def _groove(beat, pool=None, last=None, light=("kick", "hat"), **rest):
    return {"beat": beat, "pool": pool or {}, "last": last or {}, "light": light, "swing": 0, "feel": "natural", "comp": {}, "mix": {}, **rest}


GROOVES = {
    "one_drop": _groove({"kick": "........9.......", "rim": "........9.......", "hat": "6.4.6.4.6.4.6.4."}, {"rim": (1, (3, 11, 14), 4)}, {"rim": "..............5.", "open": "..............5."},
                        ("kick", "rim"), bpm=(62, 92), feel="loose", kits=("studio",), bass="dub",
                        comp={"guitar": ["....9.......9...", "....9.......9.5."], "keys": ["..5.6.5...5.6.5."]},
                        sounds={"guitar": "clean_guitar", "keys": "organ", "bass": "finger_bass"}, mix={"bass": 1.4, "guitar": .6, "keys": .8, "lead": .75}),
    "drum_machine": _groove({"kick": "9.......8.......", "snare": "....9.......9...", "hat": "6343634363436343"}, {"kick": (1, (3, 6, 10, 11, 14), 7)}, {"snare": "..............7."},
                            bpm=(96, 150), feel="tight", kits=("power", "dance", "electronic"), bass="creeping"),
    "blast": _groove({"kick": "9.9.9.9.9.9.9.9.", "snare": ".9.9.9.9.9.9.9.9", "china": "3...3...3...3..."}, bpm=(170, 220), feel="tight", kits=("power",), bass="follow", light=("kick", "china")),
    "double_kick": _groove({"kick": "9999999999999999", "snare": "....9.......9...", "ride": "7.7.7.7.7.7.7.7."}, None, {"snare": "............9.99"}, bpm=(130, 210), feel="tight", kits=("power",), bass="follow", light=("snare", "ride")),
    "slam": _groove({"kick": "9.......9.......", "snare": "........9.......", "china": "4...4...4...4..."}, {"kick": (3, (3, 6, 7, 10, 11, 13), 9)}, None, bpm=(90, 140), feel="tight", kits=("power",), bass="follow"),
    "doom": _groove({"kick": "9...............", "snare": "........9.......", "ride": "4...4...4...4..."}, {"kick": (2, (6, 7, 10, 11, 14), 8)}, {"low_tom": "............8.9."}, bpm=(52, 84), kits=("power", "studio"), bass="follow", light=("kick", "ride")),
    "rock": _groove({"kick": "9.......9.......", "snare": "....9.......9...", "hat": "6.4.6.4.6.4.6.4."}, {"kick": (2, (3, 6, 7, 10, 11, 14), 8), "snare": (1, (7, 9, 15), 2)}, {"snare": "............9.79"}, bpm=(76, 168), feel="loose", kits=("studio", "room", "power"), bass="root_notes", mix={"drums": .8}),
    "punk": _groove({"kick": "9.....9.9.....9.", "snare": "....9.......9...", "open": "5.5.5.5.5.5.5.5."}, None, {"snare": "............9999"}, bpm=(150, 215), kits=("power", "room"), bass="follow", light=("kick", "snare")),
    "trap": _groove({"kick": "9...............", "clap": "........9.......", "hat": "8.6.8.6.8.6.8.6."}, {"kick": (2, (3, 6, 7, 10, 11, 14), 8), "roll": (2, (4, 6, 10, 12, 14), 0)}, {"hat": "............rrrr"}, ("hat",), bpm=(120, 160), feel="tight", kits=("808",), bass="sliding_808"),
    "hyper": _groove({"kick": "9...9...9...9...", "clap": "....9.......9...", "hat": "..8...8...8...8.", "shaker": "5555555555555555"}, {"clap": (1, (7, 11, 14, 15), 4)}, {"clap": "..............rr", "hat": "............rrrr"}, ("hat", "shaker"), bpm=(145, 185), feel="tight", kits=("dance", "electronic"), bass="sliding_808", pump=.9),
    "breaks": _groove({"kick": "9.........9.....", "snare": "....9.......9...", "hat": "7.4.7.4.7.4.7.4."}, {"kick": (1, (2, 11, 13), 8), "snare": (2, (7, 9, 15), 2)}, {"snare": "..............rr"}, ("hat",), bpm=(160, 178), feel="tight", kits=("breakbeat",), bass="growl", mix={"drums": 1.4, "guitar": .6, "lead": .6, "pad": .7}, pump=.5),
    "dusty_breaks": _groove({"kick": "9.........9.....", "snare": "....9.......9...", "hat": "7.4.7.4.7.4.7.4."}, {"kick": (1, (3, 6, 7, 8, 13), 6), "snare": (2, (7, 9, 14, 15), 2)}, {"open": "..............6."}, bpm=(70, 116), swing=.28, feel="loose", kits=("breakbeat", "lofi"), bass="funk",
                            comp={"guitar": ["...5..56...5.6.5", "..5..5.6...5..56"]}, sounds={"guitar": "clavinet"}, mix={"guitar": .55, "drums": 1.2, "keys": 1.5, "bass": .9}),
    "boom_bap": _groove({"kick": "9.........9.....", "snare": "....9.......9...", "hat": "7.5.7.5.7.5.7.5."}, {"kick": (1, (3, 6, 7, 11, 13), 7)}, None, bpm=(70, 100), swing=.35, feel="loose", kits=("lofi", "breakbeat"), bass="funk"),
    "gated": _groove({"kick": "9.......9.......", "snare": "....9.......9...", "hat": "6.6.6.6.6.6.6.6."}, {"kick": (1, (6, 7, 10, 11), 8)}, {"mid_tom": "............8...", "low_tom": "..............99"}, bpm=(72, 124), feel="tight", kits=("dance", "power", "electronic"), bass="pulse", pump=.5),
    "four_floor": _groove({"kick": "9...9...9...9...", "clap": "....8.......8...", "open": "..7...7...7...7.", "hat": "4.4.4.4.4.4.4.4."}, {"rim": (2, (3, 6, 7, 10, 11, 14), 4)}, {"clap": "............8..6"}, ("kick",), bpm=(112, 150), feel="tight", kits=("dance", "electronic", "808"), bass="pulse", pump=.6),
    "bossa": _groove({"rim": "7..7..7...7..7..", "shaker": "6343634363436343", "kick": "5.....45......4."}, bpm=(110, 150), feel="loose", kits=("brush", "jazz"), bass="two_feel", light=("shaker",),
                     comp={"guitar": ["9--7-.6--7--.6--", "-.7--6--.7--6-.."]}, sounds={"guitar": "nylon_guitar", "bass": "upright_bass"}, mix={"guitar": 1.3, "drums": .45, "lead": .8}),
    "swing": _groove({"ride": "7...7.5.7...7.5.", "hat": "....5.......5..."}, {"snare": (1, (6, 10, 14), 2), "kick": (1, (0, 6, 10), 3)}, {"snare": "..............4."}, ("ride",), bpm=(80, 220), swing=.65, feel="loose", kits=("jazz", "brush"), bass="walk", mix={"drums": .7}),
    "heartbeat": _groove({"kick": "8..5............"}, {"rim": (1, (6, 9, 10, 13), 6)}, {"low_tom": "............7.7."}, ("kick",), bpm=(60, 110), feel="tight", kits=("studio", "power", "808"), bass="growl"),
    "ritual": _groove({"kick": "9.......8.......", "low_tom": "7..6..7....6..7.", "mid_tom": "..4.......5..5.."}, {"snare": (1, (12,), 8)}, {"low_tom": "8.8.8.8.99999999"}, ("low_tom",), bpm=(70, 140), kits=("orchestral", "power"), bass="long"),
    "soft": _groove({"kick": "5.........3.....", "rim": "....4.......4...", "hat": "3.2.3.2.3.2.3.2."}, bpm=(56, 130), feel="loose", kits=("brush", "studio"), bass="long", mix={"drums": .5}),
    "none": _groove({}, bpm=(50, 220), kits=(), bass="none"),
}

# ---------- basslines and riffs ----------
# Bars of notes by chord degree: R root, b2 2 3 4 b5 5 6 7, 8 the octave, _5 the fifth below, A a step away from the
# next bar's root, N the next root, c1-c4 chord notes up high. Then a length, playing styles and repeats, as in character.py.

BASSLINES = {
    "creeping": ("bass", 33, ("R:.5*7 A:.5", "R:.5*6 3:.5 A:.5", "R:.5*4 3:.5*2 2:.5 A:.5", "R:.5*4 b2:.5*2 R:.5 A:.5")),
    "dub": (None, 31, ("R:1 -:.5 R:.5 3:.5 4:.5 5:1", "-:1 5:.5 4:.5 3:.5 R:.5 7:1", "R:1 -:.5 R:.5 b2:.5 R:.5 A:1", "-:1 R:.5 3:.5 4:.5 3:.5 R:1", "R:1.5 5:.5 -:1 4:.5 A:.5")),
    "sliding_808": ("808", 26, ("R:1.5 R:.5 -:1 3:.5g R:.5g", "R:1.5 -:.5 R:.75 b2:1.25g", "R:1.5 R:.5 -:1 8:.5g R:.5g", "R:1.5 -:.5 R:.75 A:1.25g", "R:.75 R:.75 R:.5 -:1 5:.5g R:.5g")),
    "growl": ("reese", 28, ("R:2.5 R:.5m 3:1g", "R:1.5 b2:1.5g R:1g", "R:2.5 R:.5m 5:1g", "R:1.5 3:.5g A:2g", "R:3 A:1g")),
    "funk": (None, 28, ("R:.75 8:.25m -:.5 7:.25 8:.25 8:.5 -:.5 b5:.5 5:.5", "R:.75 8:.25m -:.5 5:.25 7:.25 8:.5 -:1 A:.5", "R:.5 R:.25m 8:.5 7:.25 -:.5 5:.5 -:.5 4:.5 A:.5", "R:.75 8:.25m -:.25 7:.25 R:.5 3:.5 4:.25 -:.25 5:.5 A:.5")),
    "two_feel": (None, 28, ("R:1.5 5:.5 5:1.5 R:.5", "R:1.5 5:.5 5:1.5 A:.5")),
}
PLAIN_BASS = {"root_notes": "8", "pulse": "octave", "long": "long", "walk": "walk", "follow": "riff", "none": "none"}

HEAVY = "heavy"  # chainsaw or crunch, depending on the grit
RIFFS = {
    "tremolo": (HEAVY, 33, ("R:1t b2:.5t R:.5t 3:1t 2:.5t b2:.5t", "R:1t b5:.5t 4:.5t 3:.5t 2:.5t b2:1t", "b5:.5t 5:.5t b5:.5t 3:.5t 4:.5t b2:.5t R:1t", "R:.5t 3:.5t 2:.5t b2:.5t R:1t b5:1t")),
    "chug": (HEAVY, 33, ("R:.25m*4 b2:.5 R:.25m*4 b5:.5d R:.25m*2 b2:.5", "R:.25m*4 b2:.5 R:.25m*2 4:.5 3:.5 2:.5 b2:.5", "R:.5m R:.25m*2 3:.5 R:.5m R:.25m*2 b2:.5 R:.5m R:.5", "R:.25m*4 3:.5 R:.25m*2 b5:.5d 4:.5d 8:1p")),
    "gallop": (HEAVY, 33, ("R:.5m R:.25m*2 R:.5m R:.25m*2 R:.5m R:.25m*2 3:.5 4:.5", "R:.5m R:.25m*2 R:.5m R:.25m*2 5:1 4:.5 3:.5", "R:.5m R:.25m*2 3:.5m 3:.25m*2 4:.5m 4:.25m*2 A:1")),
    "slam": (HEAVY, 33, ("R:.75m R:.25m R:.5m b2:.5 -:.5 R:.25m*2 R:.5m b5:.5d", "R:.75m R:.25m R:.5m b2:.5 8:1.5p -:.5", "R:.5 -:.25 R:.25m*3 b2:.5 -:.5 8:1.5p", "R:.5m -:.5 R:.25m*2 R:.5 b5:.5d -:.5 R:.5m b2:.5")),
    "doom": (HEAVY, 33, ("R:3 b2:1", "b5:2dv 4:2n", "R:3 A:1", "R:2 3:1 b5:1dv")),
    "sludge": (HEAVY, 33, ("R:1.5 R:.5 3:1v 4:.5 b5:.5", "R:1.5 R:.5 5:1v 4:.5m 3:.5m", "R:2v b2:2v", "R:1 -:.5 R:.5 3:.5 R:.5 A:1v")),
    "power_chords": (HEAVY, 33, ("R:.5*8", "R:.5*6 A:.5*2", "R:1.5 R:.5*3 R:1", "R:2 R:.5*4")),
    "wall": (HEAVY, 33, ("R:4r", "R:3 R:1", "R:2v R:2")),
    "sour_picking": ("clean", 45, ("R:1r 3:.5r b5:1r 4:.5r 3:1r", "R:1r 3:.5r b5:1r 4:.5r _7:1r", "R:.5r 5:.5r b5:1r 3:1r R:1r")),
    "haunted": ("chorus", 0, ("-:1 c3:1r c2:.5r c1:1.5r", "-:.5 c3:1.5r c1:2r", "-:1 c2:1r c1:.5r c3:1.5r", "-:1 c4:1.5r c3:1.5r")),
    "squelch": ("acid", 45, ("R:.25m 3:.25m R:.25 b5:.25g 4:.25m R:.25 -:.25 7:.25g R:.25m R:.25 3:.25m b5:.25g 5:.5 -:.5", "R:.25 -:.25 8:.25g 7:.25m b5:.25 4:.25m 3:.25 -:.25 R:.25m b2:.25g R:.25 -:.25 R:.25m 3:.25 4:.25m b5:.25g", "R:.25m*2 8:.25g R:.25m 3:.25 R:.25m*2 7:.25g R:.25m*2 5:.25 b5:.25g R:.25m 3:.25 R:.25 8:.25g")),
    "stabs": ("supersaw", 57, ("R:.5 -:.25 R:.25 R:.5 -:.25 8:.5s 5:.25s R:.5s 8:1s", "R:.5 -:.25 R:.25 R:.5 -:.25 5:.5s 8:.25s 5:.5s 3:1s", "R:.5 -:.25 R:.25 R:.5 R:.5 R:.5m R:.25m*4 R:.5m")),
    "raindrops": ("glass", 0, ("-:.5 c4:1r c2:2.5r", "-:4", "-:1 c3:.75 c2:.75 c1:1.5", "-:2 c4:2r")),
}

# ---------- colors ----------
# Pedals for each part, and how much of each trait the color brings.

COLORS = {
    "clean": ({}, {}),
    "raw": ({"solo": ["fuzz"]}, {"grit": .5, "space": .1}),
    "filthy": ({"crunch": ["fuzz"], "bass": ["fuzz"], "solo": ["fuzz", "delay"]}, {"grit": .95, "space": .2}),
    "goth": ({"guitar": ["chorus", "flanger", "delay", "reverb"], "crunch": ["chorus", "reverb"], "chainsaw": ["chorus", "reverb"], "keys": ["chorus", "reverb"], "bass": ["chorus", "flanger"], "lead": ["chorus", "delay", "reverb"], "arp": ["delay", "reverb"]},
             {"dark": .85, "grit": .3, "space": .85, "unstable": .4}),
    "dub": ({"guitar": ["delay", "reverb"], "keys": ["tremolo", "delay"], "lead": ["delay", "reverb"], "arp": ["delay"]}, {"space": .45}),
    "dreamy": ({"guitar": ["chorus", "delay", "reverb"], "crunch": ["chorus", "reverb"], "keys": ["chorus", "reverb"], "lead": ["chorus", "delay", "reverb"], "pad": ["chorus"], "bass": ["chorus"]}, {"space": .95, "unstable": .5}),
    "worn_tape": ({"keys": ["tremolo"], "lead": ["reverb"]}, {"unstable": .85, "space": .3}),
    "psychedelic": ({"keys": ["phaser", "tremolo", "delay"], "guitar": ["wah", "delay"], "lead": ["delay", "reverb"], "pad": ["phaser"], "acid": ["phaser", "delay"], "crunch": ["fuzz", "phaser"]}, {"space": .6, "unstable": .65}),
    "glossy": ({"lead": ["chorus", "delay"], "supersaw": ["chorus"]}, {"space": .25}),
    "broken_digital": ({"lead": ["fuzz", "delay"], "supersaw": ["fuzz"]}, {"grit": .85, "space": .1}),
    "icy": ({"lead": ["chorus", "delay", "reverb"], "glass": ["phaser", "delay", "reverb"], "reese": ["phaser", "flanger"], "pad": ["phaser", "chorus"], "keys": ["delay", "reverb"]}, {"dark": .6, "space": .6}),
}

# ---------- what people call things ----------
# words: (groove, bass, riff in quiet sections, riff in loud ones, color, traits). None = nothing to say about it.

GENRES = (
    (r"death ?metal|black ?metal|grind ?core|brutal", ("blast", "follow", "chug", "tremolo", "filthy", {"dark": 1, "grit": 1})),
    (r"doom|stoner|funeral", ("doom", "follow", "doom", "doom", "filthy", {"dark": .9, "grit": .9})),
    (r"death ?core|metal ?core|djent|slam", ("slam", "follow", "chug", "slam", "filthy", {"dark": .8, "grit": 1})),
    (r"nu[ -]?metal|industrial", ("slam", "follow", "chug", "sludge", "filthy", {"dark": .75, "grit": .9})),
    (r"metal|thrash", ("double_kick", "follow", "chug", "gallop", "raw", {"dark": .7, "grit": .85})),
    (r"grunge|sludge|noise rock", ("rock", "follow", "sour_picking", "sludge", "raw", {"dark": .6, "grit": .75})),
    (r"(?<!post-)(?<!post )punk|hard ?core|emo\b|screamo", ("punk", "follow", "power_chords", "power_chords", "raw", {"grit": .7})),
    (r"goth(?:ic)?|post[ -]?punk|dark ?wave|cold ?wave|batcave|vampir\w*", ("drum_machine", "creeping", "haunted", "wall", "goth", {"dark": .85})),
    (r"shoe ?gaze", ("rock", "root_notes", "haunted", "wall", "dreamy", {"grit": .6, "dark": .4})),
    (r"trap|drill|phonk|horror ?core|cloud rap", ("trap", "sliding_808", None, None, "icy", {"dark": .8, "grit": .5})),
    (r"hyper ?pop|glitch ?core|nightcore|pc music|digicore", ("hyper", "sliding_808", None, "stabs", "broken_digital", {"dark": 0})),
    (r"drum (?:and|&|n|'n'?) bass|d ?n ?b|jungle|break ?core|neuro ?funk", ("breaks", "growl", None, "raindrops", "icy", {"grit": .55})),
    (r"ambient|drone|new age|meditat\w*", ("none", "none", "raindrops", "raindrops", "dreamy", {"space": 1, "grit": 0})),
    (r"(?:dream|synth|vapor|chill|retro)[ -]?wave|dream ?pop|outrun", ("gated", "pulse", "raindrops", "raindrops", "dreamy", {})),
    (r"reggae|rock ?steady|dance ?hall|roots|\bdub\b", ("one_drop", "dub", None, None, "dub", {})),
    (r"acid jazz|trip[ -]?hop|psychedeli\w*", ("dusty_breaks", "funk", None, "squelch", "psychedelic", {"dark": .5, "grit": .35})),
    (r"bossa(?: nova)?|samba", ("bossa", "two_feel", None, None, "clean", {})),
    (r"acid (?:house|techno)", ("four_floor", "none", "squelch", "squelch", "raw", {"grit": .5})),
    (r"house|techno|trance|disco|rave|edm", ("four_floor", "pulse", None, None, "glossy", {})),
    (r"art[ -]?pop|experimental|avant", ("heartbeat", "growl", None, None, "worn_tape", {"grit": .5})),
    (r"lo[ -]?fi|boom ?bap|hip[ -]?hop", ("boom_bap", "funk", None, None, "worn_tape", {})),
    (r"jazz|swing|be-?bop|big band", ("swing", "walk", None, None, "clean", {})),
    (r"ritual|tribal|pagan|viking|witch\w*", ("ritual", "long", None, None, "goth", {"dark": .8})),
    (r"horror|haunted|creepy|nightmare\w*", (None, None, None, None, "goth", {"dark": .95})),
)
ENERGY = (("intro", 3), ("pre", 6), ("verse", 5), ("chorus", 9), ("hook", 9), ("drop", 10), ("bridge", 5), ("break", 3), ("solo", 9), ("outro", 2), ("interlude", 3))


# Everyday words that are also styles. Alone in a sentence, "the trap door of the old house" is not a request.
EVERYDAY = r"house|trap|jungle|swing|roots|slam|drone|rave|doom|industrial|experimental|disco|hardcore|creepy|dub|drill|goth|ritual|vampir\w*|witch\w*"
MUSIC = r"music|song|track|beats?|tune|instrumental|style|vibes?|anthem|groove|riffs?|jam|banger|ballad|bpm"


def heard(text, genre=None):
    """The styles named in `text`, in the order they are said. In "goth reggae" the last one is the noun: it leads the groove.

    genre: what the model called the song. Given, an everyday word only counts if the model or the sentence agrees.
    """
    found, text = [], str(text or "").lower()
    for words, style in GENRES:
        for match in re.finditer(rf"\b(?:{words})\b", text):
            if genre is not None and re.fullmatch(EVERYDAY, match.group()) and len(text.split()) > 3 and match.group() not in genre.lower() \
                    and not re.match(rf"(?:[ -]+\w+)?[ -]+(?:{MUSIC})\b", text[match.end():]):
                continue
            found.append((match.start(), style))
            text = text[:match.start()] + " " * len(match.group()) + text[match.end():]  # "death metal" is not also "metal"
    return [style for _at, style in sorted(found, key=lambda f: f[0])]


def word(value, allowed):
    """A menu name out of what the model wrote, or None."""
    text = re.sub(r"[^a-z0-9]+", "_", str(value or "").lower()).strip("_")
    return text if text in allowed else next((name for name in sorted(allowed, key=len, reverse=True) if name != "none" and name in text), None)


def picks(body, names):
    """The menu choices in a song or a section. `names`: {field: allowed names}."""
    out = {}
    for field, allowed in names.items():
        value = body.get(field)
        found = [w for w in (word(v, allowed) for v in (value if isinstance(value, list) else [value]) if isinstance(v, str)) if w]
        if found:
            out[field] = found[:2]
    return out


SONG_FIELDS = {"groove": GROOVES, "color": COLORS, "bass": {**BASSLINES, **PLAIN_BASS}, "riff": {**RIFFS, "none": 0}}
SECTION_FIELDS = {k: v for k, v in SONG_FIELDS.items() if k != "color"}


# ---------- writing ----------

NOTE = re.compile(r"(R|N|A|-|c[1-4]|_?(?:b[25]|[2-8]))(:.*)$")


def _write(patterns, floor, chords, beats, key, dark, rng):
    """One line of riff text per bar. chords: [[(beat in the bar, Chord)]]."""
    order = rng.sample(range(len(patterns)), len(patterns))
    form = [order[i % len(order)] for i in (0, 1, 0, 2, 0, 1, 0, 3)]
    low = lambda chord: floor + (chord.root - floor) % 12
    lines = []
    for bar, inside in enumerate(chords):
        after = chords[(bar + 1) % len(chords)][0][1]
        words, at = [], 0.0
        for item in patterns[form[bar % 8]].split():
            degree, rest = NOTE.match(item).groups()
            length = float(re.match(r":([\d.]+)", rest)[1]) * int((re.search(r"\*(\d+)$", rest) or [0, 1])[1])
            chord = next(c for start, c in reversed(inside) if start <= at + 1e-6)
            at += length
            if degree == "-":
                words.append("-" + rest)
                continue
            if degree[0] == "c":
                tones = chord.voicing(67 - 5 * dark)
                step = int(degree[1]) - 1
                pitch = tones[step % len(tones)] + 12 * (step // len(tones))
            elif degree in "NA":
                pitch = low(after)
                here = low(chord)
                pitch += 12 * round((here - pitch) / 12)  # the nearest one
                if degree == "A":
                    pitch += 1 if pitch < here or (pitch == here and dark >= .4) else -1
            else:
                name = degree.lstrip("_")
                if dark < .4:  # the sour notes belong to dark songs
                    name = {"b2": "2", "b5": "5"}.get(name, name)
                minor = chord.minor_third or 4 not in chord.intervals
                seventh = next((i for i in chord.intervals if i in (10, 11)), 10)
                up = {"R": 0, "b2": 1, "2": 2, "3": 3 if minor else 4, "4": 5, "b5": 6, "5": 7, "6": 9, "7": seventh, "8": 12}[name]
                pitch = low(chord) + up - (12 if degree[0] == "_" else 0)
            words.append(key.note_name(pitch) + rest)
        if at < beats:
            words.append(words[0].split(":")[0] + f":{beats - at:g}" if words[0][0] != "-" else f"-:{beats - at:g}")
        lines.append(" ".join(words))
    return lines


def _lay(under, over):
    return "".join(b if b != "." else a for a, b in zip(under.ljust(16, "."), over.ljust(16, ".")))


def _beats(groove, energy, bars, beats, rng):
    """Bars of drums for one section: a pattern, its answer, and a turnaround every fourth bar."""
    grid = dict(groove["beat"])
    if energy < 2.5 or not grid:
        return [{}]
    if energy < 4.5:
        grid = {drum: line for drum, line in grid.items() if drum in groove["light"]}
    else:
        for drum, (count, steps, hard) in groove["pool"].items():
            for step in rng.sample(steps, min(count, len(steps))):
                name, mark = ("hat", rng.choice("rrt")) if drum == "roll" else (drum, str(hard))
                line = grid.get(name, "." * 16)
                if line[step] == "." or drum == "roll":
                    grid[name] = line[:step] + mark + line[step + 1:]
    answer = dict(grid)
    kicks = groove["pool"].get("kick")
    if kicks and energy >= 4.5:  # the second bar moves one kick
        line, step = grid["kick"] if "kick" in grid else "." * 16, rng.choice(kicks[1])
        answer["kick"] = line[:step] + ("." if line[step] != "." and groove["beat"].get("kick", "." * 16)[step] == "." else str(kicks[2])) + line[step + 1:]
    turn = dict(answer)
    if energy >= 4.5:
        for drum, line in groove["last"].items():
            turn[drum] = _lay(turn.get(drum, ""), line)
    size = beats * 4
    fit = lambda g: {drum: (line * 2)[:size] for drum, line in g.items()}
    return [fit(g) for g in (grid, answer, grid, turn)]


def _tempo(bpm, low, high):
    """The model's tempo, doubled, halved or nudged into the groove's range."""
    for times in (1, 2, .5):
        if low <= bpm * times <= high:
            return round(bpm * times)
    return round(max(low, min(high, bpm)))


def cook(song, style="", fixed_bpm=False, fixed_key=False):
    """Fill in what a song's choices stand for. `style`: the user's own words, which outrank the model."""
    from .character import SYNTHS, TRAITS
    from .instruments import OWN
    from .score import chord_segments
    from .theory import Key, parse_key

    choice = song.pop("pick", {})
    sections = {name: section.pop("pick", {}) for name, section in song["sections"].items()}
    said, also = heard(style, song["genre"]), heard(song["genre"])
    if not said and not set(choice) & {"groove", "color", "riff"} and not any({"groove", "riff"} & set(p) for p in sections.values()):
        return song  # a plan in the older style, and nothing here to add
    head = next((s for s in reversed(said) if s[0]), None) or next((s for s in reversed(also) if s[0]), None)
    asked = {s[0] for s in said if s[0]}
    main = (choice.get("groove") or [None])[0]
    if main is None or (asked and main not in asked and not (len(said) == 1 and main in {s[0] for s in also})):
        main = head[0] if head else main
    if main is None:
        main = next((p["groove"][0] for p in sections.values() if "groove" in p), "rock")
    groove, helper = GROOVES[main], head or (None, None, None, None, None, {})

    # sound: the model's colors, plus those of every style the user named
    colors = list(dict.fromkeys([*(s[4] for s in said if s[4]), *choice.get("color", [])]))[:3] or [helper[4] or "clean"]
    pedals, traits = {}, {}
    for color in colors:
        for part, names in COLORS[color][0].items():
            pedals[part] = list(dict.fromkeys(pedals.get(part, []) + names))
        for trait, amount in COLORS[color][1].items():
            traits[trait] = max(amount, traits.get(trait, 0))
    floor = {}
    for named in said or ([head] if head else []):
        for trait, amount in named[5].items():
            floor[trait] = max(amount, floor.get(trait, 0))
    given = song.get("character", {})
    character = {trait: given.get(trait) or traits.get(trait, 0) for trait in TRAITS}
    for trait, amount in floor.items():  # the model may push a named style further, but not make it polite
        character[trait] = max(character[trait], amount - .15) if amount else min(character[trait], .15)
    character["pump"] = character["pump"] or groove.get("pump", 0)
    song["character"] = {k: round(v, 2) for k, v in character.items()}
    boards = {**pedals, **song.get("pedals", {})}
    if boards:
        song["pedals"] = boards
    dark, grit = character["dark"], character["grit"]

    if dark >= .6 and song["ending"] == "hold":
        song["ending"] = "decay"
    if not fixed_bpm:
        song["bpm"] = _tempo(song["bpm"], *groove["bpm"])
    song["swing"], song["feel"] = groove["swing"], groove["feel"]
    words = f"{song['genre']} {style}"
    if re.search(r"\bstraight\b", words, re.I) or (main == "swing" and re.search(STRAIGHT, words, re.I)):
        song["swing"] = 0
    elif re.search(r"\b(?:shuffled?|swung)\b", style, re.I):
        song["swing"] = max(.6, song["swing"])
    if groove["kits"] and song["sounds"]["kit"] not in groove["kits"]:
        song["sounds"]["kit"] = groove["kits"][0]
    for part, sound in groove.get("sounds", {}).items():
        if part in groove["comp"] and song["sounds"][part] in OWN[part]:
            song["sounds"][part] = sound
        elif part == "bass" and song["sounds"][part] in OWN[part] and dark < .9:
            song["sounds"][part] = sound
    song["mix"] = {**groove["mix"], **song["mix"]}

    key = parse_key(song["key"])
    if dark >= .6 and not key.minorish and not fixed_key:
        from .score import rekey
        song = rekey(song, Key(key.tonic, "minor"))
        key = parse_key(song["key"])

    heavy = "chainsaw" if grit >= .8 else "crunch"
    for name, section in song["sections"].items():
        picked, rng = sections[name], random.Random(f"menu:{song['seed']}:{re.sub(r'_?[0-9]+$', '', name)}")
        energy = section.pop("energy", None)
        if energy is None:
            energy = next((e for w, e in ENERGY if w in name), 6)
        bars = len(section["chords"])
        here = picked.get("groove", [None])[0]
        if here is None:
            here = main
            if main in ("blast", "double_kick") and "break" in name:  # metal breakdowns stomp
                here, energy = "slam", max(energy, 9)
                section.setdefault("tempo", .6)
                picked.setdefault("riff", ["slam"])
            elif main == "blast" and energy < 7.5:
                here = "double_kick"
        if main == "blast" and section["lead_role"] == "sing" and not section["lead"]:
            section["lead_role"] = "none"  # nobody sings a tune over this
        here = GROOVES[here]
        section["drums"] = [d if d == "build" else "none" for d in section["drums"]]
        section["beat"] = _beats(here, energy, bars, song["beats"], rng)
        if here["comp"] and energy >= 3.5:
            section.setdefault("comp", {part: [(line * 2)[:song["beats"] * 4] for line in lines] for part, lines in here["comp"].items()})
        section.setdefault("level", round(max(-9, min(0, (energy - 9) * 1.4)), 1))
        section["fills"] = []
        if energy >= 8 and not section["crashes"] and here["beat"]:
            section["crashes"] = list(range(0, bars, 8 if energy < 9.5 else 4))

        parts = [[] for _ in range(bars)]
        for start, _length, chord in chord_segments(section, song["beats"]):
            parts[int(start // song["beats"])].append((float(start % song["beats"]), chord))
        write = lambda patterns, low: _write(patterns, low, parts, song["beats"], key, dark, rng)
        riffs = picked.get("riff") or ([r] if (r := helper[3] if energy >= 7 else helper[2]) and energy >= 2.5 and not choice.get("riff") else choice.get("riff", []))
        layers = dict(section.get("riff", {}))
        for riff in riffs:
            if riff != "none":
                tone, low, patterns = RIFFS[riff]
                layers.setdefault(heavy if tone == HEAVY else tone, write(patterns, low + (2 if tone == HEAVY and grit < .8 else 0)))
        line = (picked.get("bass") or choice.get("bass") or [helper[1] or here["bass"]])[0]
        if energy < 2.5:
            line = "none"
        elif line == "follow" and not any(t in layers for t in ("chainsaw", "crunch", "clean")):
            line = "root_notes"
        if line in BASSLINES and "bass_line" not in section:
            tone, low, patterns = BASSLINES[line]
            if tone:
                layers.setdefault(tone, write(patterns, low))
                section["bass"] = ["none"] * bars
            else:
                section["bass_line"] = write(patterns, low)
        elif line in PLAIN_BASS:
            section["bass"] = [PLAIN_BASS[line]] * bars
        if layers:  # the bass follows the first guitar, so guitars go first
            rank = lambda tone: (tone in SYNTHS or tone == "bass", tone == "solo")
            section["riff"] = {tone: layers[tone] for tone in sorted(layers, key=rank)}
            if any(t in layers for t in ("chainsaw", "crunch")):
                section["guitar"] = ["none"] * bars
    return song
