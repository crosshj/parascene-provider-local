"""The menu: a language model picks ingredients by name, and this file writes the actual beats, bass and riffs.

A groove, a bassline, a riff and a color are independent, so they mix: reggae's groove with goth's colors is
goth reggae. Everything is written over the song's own chords and varied by the seed.
"""

import random
import re

from .feel import STRAIGHT

# ---------- grooves ----------
# beat: what always plays. pool: {drum: (how many to add per song, steps to choose from, how hard)}.
# lock: the kick plays the guitar's rhythm. last: laid over every fourth bar. light: drums kept when the energy is low. bpm: where it feels right.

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
    "machine": _groove({"kick": "9...............", "snare": "........9.......", "china": "6...6...6...6..."}, None, {"snare": "..............99"}, ("snare", "china"), bpm=(96, 150), feel="tight", kits=("power",), bass="follow", lock=True),
    "half_time": _groove({"kick": "9...............", "snare": "........9.......", "hat": "6..5..6...5..5.."}, {"kick": (1, (3, 6, 7, 10, 11, 14), 8), "roll": (1, (6, 10, 14), 0)}, {"snare": "..............7."}, ("hat",), bpm=(134, 152), feel="tight", kits=("dance", "electronic", "power"), bass="wobble", pump=.5),
    "two_step": _groove({"kick": "9.........8.....", "snare": "....9.......9...", "hat": "..7..47...7..47."}, {"rim": (2, (3, 7, 9, 11, 15), 4), "kick": (1, (7, 11, 13), 6)}, {"open": "..............6."}, ("hat",), bpm=(124, 140), swing=.3, feel="tight", kits=("dance", "electronic"), bass="dub", pump=.4),
    "dembow": _groove({"kick": "9...8...9...8...", "snare": "...8..8....8..8.", "hat": "5.4.5.4.5.4.5.4."}, {"rim": (1, (2, 5, 10, 13), 4)}, {"snare": "............8.88"}, bpm=(82, 106), feel="tight", kits=("dance", "808"), bass="tresillo"),
    "afro": _groove({"kick": "9.....6...8.....", "rim": "7..7..7...7.7...", "shaker": "6354635463546354"}, {"conga": (2, (2, 5, 9, 11, 14, 15), 6), "conga_low": (1, (4, 8, 13), 6)}, {"snare": "............6.66"}, ("shaker", "rim"), bpm=(94, 124), feel="loose", kits=("studio", "dance"), bass="tresillo",
                    comp={"guitar": ["..6.6..5..6.5..6", "..6.6..5..6..6.."]}, sounds={"guitar": "clean_guitar"}, mix={"guitar": .7}),
    "funk": _groove({"kick": "9..7......9.....", "snare": "....9.......9...", "hat": "8565856585658565"}, {"kick": (1, (2, 6, 7, 11, 13), 7), "snare": (2, (7, 9, 11, 15), 2)}, {"open": "..............7."}, bpm=(86, 126), feel="natural", kits=("studio", "room"), bass="funk",
                    comp={"guitar": ["5.8.55.85.8.55.8", "5.8.55.8..8.58.5"]}, sounds={"guitar": "clean_guitar", "bass": "slap_bass"}, mix={"guitar": .6, "bass": 1.2}),
    "train": _groove({"kick": "8.......8.......", "snare": "4363436343634363"}, None, {"snare": "............6787"}, ("kick",), bpm=(84, 190), feel="loose", kits=("brush", "studio"), bass="two_feel",
                     comp={"guitar": ["5...8.5.5...8.5."]}, sounds={"guitar": "steel_guitar", "bass": "upright_bass"}, mix={"drums": .65}),
    "shuffle": _groove({"kick": "9.......9.......", "snare": "....9.......9...", "ride": "7...7.5.7...7.5."}, {"kick": (1, (6, 10, 14), 7), "snare": (1, (6, 10), 2)}, {"snare": "............9.7."}, ("kick", "ride"), bpm=(62, 190), swing=.65, feel="loose", kits=("studio", "room", "brush"), bass="boogie"),
    "ska": _groove({"kick": "9.......9.......", "snare": "....9.......9...", "hat": "4.7.4.7.4.7.4.7."}, {"kick": (1, (6, 10, 14), 7)}, {"snare": "............9.99"}, bpm=(118, 184), kits=("studio", "room"), bass="walk",
                   comp={"guitar": ["..9...9...9...9."], "keys": ["..6...6...6...6."]}, sounds={"guitar": "clean_guitar", "keys": "organ"}, mix={"guitar": .8}),
    "latin": _groove({"rim": "7..7..7...7.7...", "conga": "..5...66..5...66", "conga_low": "......5.......5.", "cowbell": "6...4.4.6...4.4.", "kick": "......7.....7..."}, {"conga": (1, (3, 9, 11), 4)}, {"mid_tom": "............7.77"}, ("conga", "conga_low", "rim"), bpm=(80, 116), feel="loose", kits=("studio",), bass="tumbao",
                     comp={"keys": ["8.8.88.8.8.88.8.", "8..8.88.8.88.8.."]}, sounds={"keys": "piano", "bass": "upright_bass"}, mix={"keys": .9}),
    "motorik": _groove({"kick": "9.9...9.9.9...9.", "snare": "....9.......9...", "hat": "7.5.7.5.7.5.7.5."}, None, {"open": "..............6."}, bpm=(118, 172), feel="tight", kits=("studio", "room"), bass="root_notes"),
    "march": _groove({"kick": "9.......9.......", "snare": "8.558.558.558.55"}, None, {"snare": "8.558.55rrrrrrrr"}, bpm=(80, 132), kits=("orchestral", "studio"), bass="long"),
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
    "wobble": ("reese", 28, ("R:1 R:.25*4 8:.5g R:.5g R:.25*4", "R:.5 R:.25*2 R:1 3:.5g R:.5g R:.25*4", "R:1.5 b2:.5g R:.25*4 8:1g", "R:.25*4 R:1 b5:.5g 4:.5g A:1g")),
    "tresillo": (None, 28, ("R:.75*2 5:.5 R:.75*2 5:.5", "R:.75*2 5:.5 R:.75*2 A:.5", "R:1.5 5:.5 R:.75*2 3:.5")),
    "tumbao": (None, 28, ("-:1.5 5:1.5 8:1", "-:1.5 5:1.5 N:1", "R:1.5 5:1.5 N:1")),
    "boogie": (None, 28, ("R:1 3:1 5:1 6:1", "8:1 7:1 6:1 5:1", "R:.5*2 3:1 5:.5*2 6:1", "R:1 3:1 5:1 A:1")),
}
PLAIN_BASS = {"root_notes": "8", "pulse": "octave", "long": "long", "walk": "walk", "follow": "riff", "none": "none"}

HEAVY = "heavy"  # chainsaw or crunch, depending on the grit
def _drift(cell):
    """Four bars of an odd-length pattern running against the beat until it is cut off. One letter per 16th:
    x mute, o open, b a half step up, . nothing."""
    steps = [{"x": "R:.25m", "o": "R:.25", "b": "b2:.25", ".": "-:.25"}[cell[i % len(cell)]] for i in range(60)] + ["b5:.5d", "b2:.5"]
    return tuple(" ".join(steps[i:i + 16]) for i in range(0, 62, 16))


RIFFS = {
    "djent": (HEAVY, 28, _drift("x.xx.o.") + _drift("xx.x..xb.o.") + _drift("x..x.xx.o") + _drift("xx.x.")),
    "trance": ("supersaw", 57, ("R:.5s 5:.25s 8:.5s 5:.25s 7:.5s 5:.5s 8:.5s 3:.5s 5:.5s", "8:.25s*2 5:.25s 8:.25s 7:.5s 5:.5s 3:.25s*2 5:.25s 3:.25s 2:.5s R:.5s", "R:.25s 3:.25s 5:.25s 8:.25s R:.25s 3:.25s 5:.25s 8:.25s 7:.5s 5:.5s 3:.5s 5:.5s")),
    "boogie": (HEAVY, 33, ("R:.5m*2 6:.5m*2 R:.5m*2 6:.5m*2", "R:1 -:.5 3:.5s 5:1s 6:.5s 5:.5s", "R:.5m*2 6:.5m*2 7:.5m*2 6:.5m*2")),
    "surf": ("clean", 45, ("R:.25*4 3:.25*4 4:.25*4 3:.25*4", "8:.25*4 7:.25*4 5:.25*4 4:.25*4", "R:.5 b2:.5 3:.5 4:.5 5:.25*8", "5:.25*4 4:.25*4 3:.25*4 b2:.25*4")),
    "picking": ("clean", 0, ("c1:.5r c3:.5r c2:.5r c4:.5r c3:.5r c2:.5r c4:.5r c3:.5r", "c1:.5r c2:.5r c3:.5r c2:.5r c4:1r c3:.5r c2:.5r", "c1:.5r c4:.5r c3:.5r c2:.5r c3:.5r c4:.5r c2:1r")),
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

IN_ORDER = {"djent": 4}  # riffs whose bars belong together: how many at a time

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
    "twang": ({"guitar": ["tremolo", "reverb"], "clean": ["tremolo", "reverb"], "lead": ["reverb"]}, {"space": .45}),
    "icy": ({"lead": ["chorus", "delay", "reverb"], "glass": ["phaser", "delay", "reverb"], "reese": ["phaser", "flanger"], "pad": ["phaser", "chorus"], "keys": ["delay", "reverb"]}, {"dark": .6, "space": .6}),
}

# ---------- what people call things ----------
# words: (groove, bass, riff in quiet sections, riff in loud ones, color, traits). A riff can be two at once.
# Then, for a style that is a twist on its groove, what it changes there: bpm, swing, kits, and beat {drum: steps, "" for none}. None = nothing to say about it.

# The longest name wins, so "death metal" is not also "metal". Between equals, the first line does.
GENRES = (
    # metal
    (r"crab ?core|electronic ?core|trance ?core", ("double_kick", "follow", ("chug", "trance"), ("power_chords", "trance"), "glossy", {"dark": .45, "grit": .85})),
    (r"djent\w*|math ?(?:metal|core)|prog(?:ressive)?[ -]metal(?:core)?", ("machine", "follow", "raindrops", "djent", "raw", {"dark": .65, "grit": .85})),
    (r"death ?core|slam(?:ming)?(?: death)?", ("slam", "follow", "chug", "slam", "filthy", {"dark": .8, "grit": 1})),
    (r"metal ?core|melodic death ?metal|melodeath", ("double_kick", "follow", "chug", "gallop", "raw", {"dark": .7, "grit": .95})),
    (r"death[ -]?doom|sludge metal|doom|stoner|funeral|drone metal", ("doom", "follow", "doom", "doom", "filthy", {"dark": .9, "grit": .9})),
    (r"black ?gaze|atmospheric black ?metal", ("blast", "follow", "haunted", "tremolo", "dreamy", {"dark": .75, "grit": .9, "space": .9})),
    (r"death ?metal|black ?metal|grind ?core|brutal", ("blast", "follow", "chug", "tremolo", "filthy", {"dark": 1, "grit": 1})),
    (r"(?:symphonic|goth(?:ic)?|folk|viking|pirate) metal", ("double_kick", "follow", "chug", "wall", "goth", {"dark": .8, "grit": .85})),
    (r"power metal|heavy metal|nwobhm|speed metal|hair metal|glam metal", ("double_kick", "follow", "gallop", "gallop", "raw", {"grit": .8})),
    (r"nu[ -]?metal|rap[ -]?metal|groove metal", ("slam", "follow", "chug", "sludge", "filthy", {"dark": .75, "grit": .9})),
    (r"industrial(?: (?:metal|rock))?|ebm|aggro ?tech", ("four_floor", "follow", "chug", "chug", "filthy", {"dark": .8, "grit": .9})),
    (r"post[ -]?metal", ("doom", "follow", "haunted", "wall", "dreamy", {"dark": .75, "grit": .85, "space": .85})),
    (r"metal|thrash", ("double_kick", "follow", "chug", "gallop", "raw", {"dark": .7, "grit": .85})),
    # rock
    (r"grunge|sludge|noise rock", ("rock", "follow", "sour_picking", "sludge", "raw", {"dark": .6, "grit": .75})),
    (r"midwest emo|math ?rock", ("rock", "root_notes", "picking", "picking", "raw", {"grit": .4, "space": .2})),
    (r"pop[ -]punk|skate ?punk|easy ?core", ("punk", "follow", "power_chords", "power_chords", "raw", {"dark": .15, "grit": .7})),
    (r"ska[ -]?punk|third wave ska", ("ska", "walk", None, "power_chords", "raw", {"dark": .1, "grit": .6})),
    (r"egg ?punk|synth ?punk", ("punk", "pulse", "squelch", "squelch", "broken_digital", {"grit": .7})),
    (r"(?<!post-)(?<!post )(?<!steam)(?<!cyber)(?:punk|hard ?core|emo\b|screamo|oi!)", ("punk", "follow", "power_chords", "power_chords", "raw", {"grit": .7})),
    (r"goth(?:ic)?(?: rock)?|post[ -]?punk|dark ?wave|cold ?wave|death ?rock|batcave|vampir\w*", ("drum_machine", "creeping", "haunted", "wall", "goth", {"dark": .85})),
    (r"shoe ?gaze", ("rock", "root_notes", "haunted", "wall", "dreamy", {"grit": .6, "dark": .4})),
    (r"post[ -]?rock", ("rock", "root_notes", "picking", "wall", "dreamy", {"grit": .5, "space": .9})),
    (r"kraut ?rock|motorik|kosmische", ("motorik", "root_notes", None, "squelch", "psychedelic", {"grit": .3})),
    (r"space ?rock|psych(?:edelic)?[ -]rock|acid rock", ("rock", "funk", "haunted", "sludge", "psychedelic", {"grit": .6, "space": .7})),
    (r"surf(?:[ -](?:rock|music|guitar))?|spy (?:theme|music|movie)", ("rock", "root_notes", "surf", "surf", "twang", {"dark": .4, "grit": .3})),
    (r"blues[ -]rock|southern rock|boogie|zz top", ("shuffle", "boogie", "boogie", "boogie", "raw", {"grit": .6})),
    (r"rock ?(?:'?n'?|and|&) ?roll|rockabilly|psychobilly|doo[ -]?wop", ("shuffle", "boogie", None, "boogie", "twang", {"dark": .1, "grit": .45})),
    (r"garage[ -]rock|hard rock|arena rock|glam(?: rock)?|classic rock", ("rock", "follow", "power_chords", "power_chords", "raw", {"grit": .7})),
    (r"soft rock|yacht rock", ("funk", "root_notes", None, None, "clean", {"dark": .1, "grit": .05})),
    (r"prog(?:ressive)? rock|art rock", ("rock", "funk", "picking", "power_chords", "psychedelic", {"grit": .5})),
    (r"(?:indie|alt(?:ernative)?|college|j|jangle)[ -](?:rock|pop)|brit ?pop|new wave|power pop", ("rock", "root_notes", "picking", None, "raw", {"grit": .4})),
    # hip hop and bass
    (r"phonk|horror ?core|memphis rap", ("trap", "sliding_808", None, None, "worn_tape", {"dark": .85, "grit": .8})),
    (r"trap|drill|cloud rap|crunk|rage beat|plugg", ("trap", "sliding_808", None, None, "icy", {"dark": .8, "grit": .5})),
    (r"trip[ -]?hop|acid jazz|psychedeli\w*|down ?tempo", ("dusty_breaks", "funk", None, "squelch", "psychedelic", {"dark": .5, "grit": .35})),
    (r"g[ -]?funk|west coast rap", ("boom_bap", "funk", None, None, "clean", {"dark": .35})),
    (r"jazz rap|jazz[ -]?hop", ("boom_bap", "walk", None, None, "worn_tape", {"dark": .3})),
    (r"east coast rap|gangsta rap|hard ?core (?:hip[ -]?hop|rap)", ("boom_bap", "root_notes", None, "haunted", "raw", {"dark": .75, "grit": .55})),
    (r"electro ?funk|old[ -]?school (?:rap|hip[ -]?hop)|miami bass", ("drum_machine", "sliding_808", None, "stabs", "raw", {"grit": .35}, {"bpm": (104, 132), "kits": ("808",), "beat": {"kick": "9..9..9...9.....", "cowbell": "..5...5..5..5..."}})),
    (r"hyphy|snap(?: music)?", ("trap", "sliding_808", None, "stabs", "glossy", {"grit": .3}, {"bpm": (90, 108)})),
    (r"lo[ -]?fi|chill ?hop|boom ?bap|hip[ -]?hop|old school rap|rap", ("boom_bap", "funk", None, None, "worn_tape", {})),
    (r"hyper ?pop|glitch ?core|night ?core|pc music|digicore|break ?core pop", ("hyper", "sliding_808", None, "stabs", "broken_digital", {"dark": 0})),
    (r"future bass|kawaii bass", ("half_time", "sliding_808", None, "stabs", "glossy", {"dark": .1, "grit": .3})),
    (r"(?:deep|uk|dungeon|minimal) dub ?step", ("half_time", "dub", None, "haunted", "dub", {"dark": .85, "grit": .25, "space": .6}, {"bpm": (138, 142), "swing": .1, "beat": {"hat": "..5..5....5..5..", "rim": "...4......4....."}})),
    (r"(?:melodic|chill|emotional) ?dub ?step|chill ?step", ("half_time", "long", "picking", "stabs", "dreamy", {"dark": .3, "grit": .3, "space": .7})),
    (r"riddim|tear ?out|brostep|death ?step", ("half_time", "wobble", None, "stabs", "filthy", {"dark": .85, "grit": 1}, {"bpm": (140, 150), "beat": {"hat": "", "china": "5...5...5...5..."}})),
    (r"dub ?step|bass music", ("half_time", "wobble", None, None, "filthy", {"dark": .75, "grit": .85})),
    (r"grime|eski(?:beat)?", ("half_time", "sliding_808", None, "stabs", "icy", {"dark": .75, "grit": .55}, {"bpm": (138, 142), "beat": {"kick": "9.....9...9.....", "clap": "............5..."}})),
    (r"(?:atmospheric |liquid )(?:drum (?:and|&|n|'n'?) bass|d ?n ?b|funk|jungle)", ("breaks", "long", "raindrops", "raindrops", "dreamy", {"grit": .15, "space": .6})),
    (r"neuro(?: ?funk)?|tech ?step|dark ?step", ("breaks", "growl", None, None, "filthy", {"dark": .85, "grit": .85}, {"bpm": (170, 178)})),
    (r"jump[ -]?up(?: (?:drum (?:and|&|n) bass|d ?n ?b))?", ("breaks", "wobble", None, None, "filthy", {"grit": .8}, {"bpm": (172, 178)})),
    (r"jungle|ragga ?core", ("breaks", "dub", None, "raindrops", "dub", {"grit": .45}, {"bpm": (158, 170), "swing": .1, "beat": {"kick": "9.9.......99....", "snare": "....9..5.5..9..5"}})),
    (r"break ?core|drill (?:and|&|n) bass", ("breaks", "growl", None, "stabs", "broken_digital", {"grit": 1}, {"bpm": (170, 200), "beat": {"snare": "....9.rr.9..9rr9"}})),
    (r"drum (?:and|&|n|'n'?) bass|d ?n ?b", ("breaks", "growl", None, "raindrops", "icy", {"grit": .55})),
    (r"big ?beat|breaks|break ?beat", ("dusty_breaks", "funk", "squelch", "squelch", "filthy", {"grit": .7})),
    # electronic
    (r"speed garage|bassline(?: house)?|4x4 garage", ("four_floor", "wobble", None, "stabs", "raw", {"grit": .55}, {"bpm": (130, 140), "swing": .25})),
    (r"future garage|night ?bus", ("two_step", "long", "raindrops", "haunted", "icy", {"dark": .65, "space": .85, "grit": .15}, {"beat": {"snare": "....6.......6..."}})),
    (r"uk funky", ("afro", "dub", None, "stabs", "raw", {"grit": .3}, {"bpm": (126, 132), "kits": ("dance",)})),
    (r"uk garage|ukg|2[ -]?step|two[ -]?step", ("two_step", "dub", None, "stabs", "icy", {"dark": .4, "grit": .2})),
    (r"witch ?house", ("half_time", "sliding_808", "haunted", "wall", "goth", {"dark": .95, "grit": .7})),
    (r"acid (?:house|techno)", ("four_floor", "none", "squelch", "squelch", "raw", {"grit": .5})),
    (r"deep[ -](?:house|tech)|organic house|soulful house", ("four_floor", "dub", "raindrops", None, "dub", {"space": .5, "grit": .05}, {"bpm": (118, 125), "swing": .2, "beat": {"clap": "....6.......6...", "hat": "", "shaker": "4353435343534353"}})),
    (r"chicago house|jackin'?(?: house)?|classic house|ghetto ?house|g[ -]house", ("four_floor", "funk", None, "stabs", "raw", {"grit": .4}, {"bpm": (118, 128), "swing": .15, "kits": ("808",), "beat": {"clap": "....8.......8..5", "rim": "...5..5....5..5."}})),
    (r"tech[ -]house", ("four_floor", "funk", None, "squelch", "raw", {"grit": .3, "dark": .35}, {"bpm": (124, 129), "swing": .1, "beat": {"rim": "..5..5....5..5..", "conga": "...5..5....5...5", "hat": ""}})),
    (r"prog(?:ressive)? house|melodic house", ("four_floor", "pulse", "raindrops", "trance", "dreamy", {"space": .6, "grit": .1}, {"bpm": (120, 128)})),
    (r"tropical house|beach house music|balearic", ("four_floor", "tresillo", "picking", "raindrops", "clean", {"dark": 0, "grit": 0}, {"bpm": (98, 116), "beat": {"clap": "....6.......6...", "open": "", "conga": "..5..5....5..5.."}})),
    (r"big[ -]room|electro ?house|complextro|festival edm", ("four_floor", "growl", None, "stabs", "filthy", {"grit": .8}, {"bpm": (126, 132), "beat": {"hat": ""}})),
    (r"bass house|uk bass|fidget house|slap house|future house", ("four_floor", "wobble", None, "stabs", "filthy", {"grit": .65, "dark": .5}, {"bpm": (122, 128), "swing": .1})),
    (r"lo[ -]?fi house|outsider house", ("four_floor", "long", "raindrops", None, "worn_tape", {"grit": .4}, {"bpm": (116, 126), "swing": .15, "kits": ("lofi",)})),
    (r"piano house|gospel house|diva house|vocal house|hip[ -]?house", ("four_floor", "funk", None, None, "glossy", {"dark": 0}, {"bpm": (120, 127), "swing": .12, "beat": {"tambourine": "..5...5...5...5."}})),
    (r"tribal house|latin house|afro[ -]?(?:house|tech)", ("four_floor", "tresillo", None, None, "clean", {"dark": .4, "space": .4}, {"bpm": (118, 126), "beat": {"clap": "", "conga": "..5..56...5..5.6", "conga_low": "....6..6....6...", "rim": "7..7..7...7.7..."}})),
    (r"micro ?house|minimal house|minimal(?!is)(?: techno| tech)?", ("four_floor", "root_notes", "raindrops", "raindrops", "clean", {"dark": .4, "grit": .1, "space": .4}, {"bpm": (122, 130), "swing": .08, "kits": ("electronic",), "beat": {"kick": "8...8...8...8...", "clap": "", "hat": "..3..43...3..4.3", "rim": "...5......5..3.."}})),
    (r"dub techno|ambient techno", ("four_floor", "long", "raindrops", "raindrops", "dub", {"space": .8, "grit": .1, "dark": .5}, {"bpm": (116, 126), "kits": ("electronic",), "beat": {"kick": "7...7...7...7...", "clap": "", "open": "..4...4...4...4."}})),
    (r"detroit techno", ("four_floor", "pulse", None, "stabs", "icy", {"dark": .45, "grit": .3}, {"bpm": (124, 134), "kits": ("electronic", "808"), "beat": {"rim": "...6..6...6..6.."}})),
    (r"melodic techno", ("four_floor", "pulse", "raindrops", "trance", "icy", {"dark": .6, "space": .6}, {"bpm": (120, 126), "beat": {"clap": "............5..."}})),
    (r"hard ?groove|tribal techno", ("four_floor", "root_notes", None, None, "raw", {"dark": .5, "grit": .5}, {"bpm": (134, 144), "beat": {"clap": "", "conga": "5.56.55.5.56.556", "low_tom": "......6......6.."}})),
    (r"(?:hard|industrial|warehouse|peak[ -]time|berlin|acid hard) techno|schranz", ("four_floor", "growl", None, "squelch", "filthy", {"dark": .85, "grit": .95}, {"bpm": (138, 156), "beat": {"clap": "", "ride": "..6...6...6...6.", "low_tom": "..5..5....5..5.."}})),
    (r"techno|warehouse", ("four_floor", "pulse", None, "squelch", "raw", {"dark": .65, "grit": .5}, {"bpm": (126, 140), "kits": ("electronic", "dance"), "beat": {"clap": "", "rim": "...4..4....4..4.", "ride": "..4...4...4...4."}})),
    (r"hard ?style|raw ?style", ("four_floor", "root_notes", None, "trance", "broken_digital", {"grit": .95}, {"bpm": (146, 158), "beat": {"clap": "", "hat": ""}})),
    (r"gabber|speed ?core|hard ?core techno|terror ?core", ("four_floor", "root_notes", None, "stabs", "filthy", {"grit": 1, "dark": .8}, {"bpm": (170, 210), "beat": {"clap": "", "open": "..8...8...8...8."}})),
    (r"happy hardcore|uk hardcore|makina|donk", ("four_floor", "pulse", None, ("trance", "stabs"), "glossy", {"dark": 0, "grit": .4}, {"bpm": (160, 178)})),
    (r"(?:psy|goa|full[ -]on)[ -]?trance|dark ?psy", ("four_floor", "root_notes", "squelch", "squelch", "psychedelic", {"dark": .5, "space": .5}, {"bpm": (138, 150), "beat": {"clap": ""}})),
    (r"hard trance|acid trance", ("four_floor", "pulse", "squelch", "trance", "raw", {"grit": .5}, {"bpm": (138, 150)})),
    (r"(?:uplifting |vocal |epic |progressive )?trance", ("four_floor", "pulse", "raindrops", "trance", "glossy", {"space": .55}, {"bpm": (130, 142)})),
    (r"euro ?dance|euro ?beat|hands ?up|bubblegum dance|italo dance", ("four_floor", "pulse", None, "trance", "glossy", {"dark": 0}, {"bpm": (128, 155)})),
    (r"italo(?:[ -]disco)?|hi[ -]?nrg|space disco", ("four_floor", "pulse", None, "raindrops", "glossy", {"dark": .1, "space": .4}, {"bpm": (112, 130), "beat": {"clap": "....8.......8.88", "hat": "6565656565656565"}})),
    (r"nu[ -]disco|french house|disco|boogie funk", ("four_floor", "funk", None, None, "glossy", {"dark": .05})),
    (r"foot ?work|juke|ghetto ?tech", ("trap", "sliding_808", None, None, "raw", {"grit": .4}, {"bpm": (152, 164), "beat": {"kick": "9..9..9.9..9..9.", "clap": "............8...", "hat": "..6...6...6...6."}})),
    (r"jersey club|baltimore club|club rap", ("dembow", "sliding_808", None, "stabs", "glossy", {"grit": .3}, {"bpm": (130, 142), "kits": ("dance",), "beat": {"kick": "9...9...9..9..9.", "snare": "", "clap": "....7.......7...", "hat": ""}})),
    (r"house|rave|edm|club music", ("four_floor", "pulse", None, "stabs", "glossy", {}, {"bpm": (120, 130)})),
    (r"electro[ -]?swing", ("four_floor", "walk", None, "stabs", "worn_tape", {"dark": .15, "grit": .2})),
    (r"electro(?:clash)?", ("drum_machine", "pulse", None, "squelch", "raw", {"grit": .45})),
    (r"idm|glitch", ("breaks", "long", "raindrops", "raindrops", "broken_digital", {"dark": .4})),
    (r"chip ?tune|8[ -]?bit|video ?game music", ("rock", "pulse", None, None, "clean", {"grit": .1})),
    (r"dark ?synth|cyber ?punk|horror ?synth", ("gated", "pulse", None, "stabs", "filthy", {"dark": .85, "grit": .8})),
    (r"dark ambient", ("none", "none", "haunted", "haunted", "goth", {"dark": .95, "space": 1})),
    (r"ambient|drone|new age|meditat\w*", ("none", "none", "raindrops", "raindrops", "dreamy", {"space": 1, "grit": 0})),
    (r"(?:dream|synth|vapor|chill|retro)[ -]?wave|dream ?pop|outrun|synth ?pop", ("gated", "pulse", "raindrops", "raindrops", "dreamy", {})),
    # Jamaica, Africa, Latin America
    (r"dance ?hall|reggaeton|dembow|moombahton|perreo", ("dembow", "tresillo", None, None, "raw", {"grit": .3})),
    (r"ska|rock ?steady", ("ska", "walk", None, None, "raw", {"dark": .05, "grit": .15})),
    (r"reggae|roots|\bdub\b", ("one_drop", "dub", None, None, "dub", {})),
    (r"baile funk|funk carioca|brazilian phonk|funk mandelao", ("dembow", "sliding_808", None, "stabs", "filthy", {"grit": .8, "dark": .5}, {"bpm": (126, 136), "beat": {"kick": "9..9..9...9.....", "snare": "...7..7...7.7...", "conga": "..5..5.5..5..5.5", "hat": ""}})),
    (r"gqom", ("afro", "long", None, None, "raw", {"dark": .85, "grit": .5}, {"bpm": (124, 130), "kits": ("dance",), "beat": {"kick": "9..9....9..9....", "low_tom": "......7.......77", "rim": ""}})),
    (r"ama ?piano", ("afro", "sliding_808", None, None, "clean", {"dark": .35, "space": .4}, {"bpm": (108, 116), "kits": ("dance",), "beat": {"kick": "7...7...7...7...", "low_tom": "...7..7..7....7."}})),
    (r"kuduro|soca|calypso|zouk|kompa", ("dembow", "tresillo", None, None, "glossy", {"dark": 0}, {"bpm": (110, 162)})),
    (r"bhangra|bollywood|desi", ("dembow", "tresillo", None, "stabs", "glossy", {"dark": .15}, {"bpm": (88, 112), "swing": .4, "beat": {"conga": "7..57.5.7..57.5.", "conga_low": "9.....8.9.....8."}})),
    (r"arabic|middle eastern|desert rave|turkish|raqs", ("dembow", "tresillo", None, None, "raw", {"dark": .5, "space": .3}, {"bpm": (88, 116), "beat": {"kick": "", "snare": "", "conga_low": "9.....9.9.......", "conga": "..6.7...6.6.7.56", "tambourine": "4.4.4.4.4.4.4.4."}})),
    (r"mariachi|ranchera|norte[nñ]o|corridos?|tejano", ("train", "two_feel", "picking", None, "clean", {"dark": .15, "grit": 0}, {"bpm": (92, 150)})),
    (r"afro[ -]?beats?|high ?life|afro ?pop|soukous", ("afro", "tresillo", None, None, "clean", {"dark": .1})),
    (r"salsa|mambo|cumbia|son cubano|latin(?: jazz)?|cha[ -]cha(?:[ -]cha)?|bachata|merengue", ("latin", "tumbao", None, None, "clean", {"dark": .15})),
    (r"bossa(?: nova)?|samba|mpb", ("bossa", "two_feel", None, None, "clean", {})),
    (r"tango|flamenco", ("march", "two_feel", "picking", "picking", "raw", {"dark": .55, "grit": .2})),
    # roots, soul, jazz
    (r"spaghetti western|western|desert (?:rock|blues)", ("train", "two_feel", "haunted", "surf", "twang", {"dark": .55})),
    (r"blue ?grass|old[ -]time(?: music)?|appalachian|hoe ?down|jug band|new ?grass", ("train", "two_feel", "picking", "picking", "clean", {"dark": .1, "grit": 0}, {"bpm": (112, 170), "beat": {"kick": "", "snare": "", "rim": "....7.......7..."}})),
    (r"honky[ -]?tonk|western swing|texas swing", ("shuffle", "two_feel", None, None, "twang", {"dark": .05, "grit": .1}, {"bpm": (96, 170), "beat": {"kick": "8.......8.......", "ride": "", "hat": "5...5.4.5...5.4."}})),
    (r"country (?:ballad|waltz|soul)|countrypolitan", ("soft", "two_feel", "picking", None, "twang", {"dark": .25, "grit": .05}, {"bpm": (60, 92)})),
    (r"(?:alt(?:ernative)?[ -]|bro[ -]|modern |red dirt )country|country[ -](?:rock|pop)|heartland rock|cow ?punk", ("rock", "root_notes", "picking", "power_chords", "twang", {"dark": .15, "grit": .4}, {"bpm": (84, 140)})),
    (r"country (?:trap|rap)|hick ?hop", ("trap", "sliding_808", "picking", None, "twang", {"dark": .4, "grit": .4})),
    (r"gothic country|dark country|southern gothic|murder ballad", ("train", "two_feel", "haunted", "haunted", "goth", {"dark": .85, "space": .6}, {"bpm": (72, 112)})),
    (r"(?:outlaw |classic |old )?country|americana|cowboy song", ("train", "two_feel", None, None, "twang", {"dark": .1, "grit": .1}, {"bpm": (84, 160)})),
    (r"folk[ -]rock|roots rock", ("rock", "root_notes", "picking", None, "clean", {"grit": .2}, {"bpm": (84, 140), "kits": ("studio",)})),
    (r"folk[ -]punk", ("punk", "two_feel", "power_chords", "power_chords", "raw", {"dark": .25, "grit": .45})),
    (r"(?:dark |neo)[ -]?folk", ("march", "long", "picking", "picking", "goth", {"dark": .85, "grit": .1, "space": .5}, {"bpm": (66, 104)})),
    (r"nordic folk|norse|celtic punk", ("ritual", "long", "picking", None, "goth", {"dark": .7, "space": .7})),
    (r"freak folk|psych(?:edelic)?[ -]folk|folktronica", ("dusty_breaks", "two_feel", "picking", "picking", "psychedelic", {"dark": .35, "grit": .1})),
    (r"stomp(?: and| &)? ?(?:holler|clap)|indie folk", ("soft", "two_feel", "picking", "picking", "clean", {"grit": .1}, {"bpm": (84, 128), "beat": {"kick": "9...9...9...9...", "rim": "", "hat": "", "tambourine": "....6.......6...", "clap": "....6.......6..."}})),
    (r"sea shant(?:y|ies)|pirate", ("march", "two_feel", None, None, "raw", {"grit": .1}, {"bpm": (80, 116), "beat": {"kick": "9...9...9...9...", "snare": "", "clap": "....7.......7...", "low_tom": "8.......8......."}})),
    (r"celtic|irish(?: (?:reel|jig|folk))?|scottish|ceilidh", ("train", "two_feel", "picking", None, "clean", {"dark": .2, "grit": 0}, {"bpm": (96, 130), "beat": {"kick": "7.......7.......", "snare": "", "low_tom": "7.455.457.455.45"}})),
    (r"polka|oom[ -]?pah|klezmer|balkan(?: brass)?", ("ska", "two_feel", None, None, "raw", {"grit": .1}, {"bpm": (104, 150), "beat": {"hat": "", "snare": "..8...8...8...8.", "kick": "9...9...9...9..."}})),
    (r"(?:acoustic |contemporary )?folk|singer[ -]songwriter|acoustic|campfire", ("soft", "two_feel", "picking", None, "clean", {"grit": .05})),
    (r"delta blues|country blues|acoustic blues", ("shuffle", "none", "picking", "boogie", "worn_tape", {"dark": .5, "grit": .25}, {"bpm": (62, 100), "beat": {"kick": "8...8...8...8...", "snare": "", "ride": ""}})),
    (r"slow blues|blues ballad", ("shuffle", "walk", "haunted", None, "raw", {"dark": .5, "grit": .35}, {"bpm": (56, 76)})),
    (r"(?:chicago |electric |jump )?blues", ("shuffle", "boogie", None, "boogie", "raw", {"grit": .4})),
    (r"afro ?funk|p[ -]?funk|funk\w*", ("funk", "funk", None, None, "psychedelic", {"dark": .15, "grit": .3})),
    (r"neo[ -]?soul|r ?(?:&|n|and) ?b|quiet storm", ("boom_bap", "funk", None, None, "clean", {"grit": .1, "space": .3})),
    (r"motown|northern soul|soul|gospel", ("funk", "funk", None, None, "raw", {"dark": .1, "grit": .15})),
    (r"smooth jazz|elevator music|lounge", ("funk", "funk", None, None, "clean", {"dark": .05, "grit": 0}, {"bpm": (78, 104), "kits": ("studio",)})),
    (r"jazz[ -](?:fusion|funk|rock)|fusion", ("funk", "funk", None, "squelch", "psychedelic", {"grit": .25}, {"bpm": (96, 132)})),
    (r"(?:cool|modal|spiritual|ballad) jazz|jazz ballad", ("swing", "walk", None, None, "clean", {"dark": .35, "space": .3}, {"bpm": (64, 132), "kits": ("brush",)})),
    (r"gypsy jazz|manouche|dixieland|ragtime|hot jazz|new orleans jazz", ("swing", "two_feel", None, None, "worn_tape", {"dark": .05}, {"bpm": (150, 230), "swing": .5, "kits": ("brush",)})),
    (r"be-?bop|hard bop", ("swing", "walk", None, None, "clean", {}, {"bpm": (170, 260)})),
    (r"free jazz|dark jazz|noir(?: jazz)?", ("swing", "walk", "haunted", None, "worn_tape", {"dark": .8, "space": .5})),
    (r"jazz|swing|big band", ("swing", "walk", None, None, "clean", {})),
    # screen, stage and everything else
    (r"art[ -]?pop|experimental|avant\S*", ("heartbeat", "growl", None, None, "worn_tape", {"grit": .5})),
    (r"city pop|k[ -]?pop|dance[ -]?pop|electro ?pop|j[ -]?pop", ("four_floor", "funk", None, "stabs", "glossy", {"dark": .05})),
    (r"military|marching band|march", ("march", "long", None, None, "raw", {})),
    (r"trailer|epic|cinematic|orchestral|battle music|boss (?:fight|battle)", ("ritual", "long", None, None, "clean", {"space": .7})),
    (r"ritual|tribal|pagan|viking|witch\w*|dungeon ?synth", ("ritual", "long", None, None, "goth", {"dark": .8})),
    (r"ballad|lullaby|bedroom pop", ("soft", "long", None, None, "clean", {"grit": 0})),
    (r"classical|baroque|chamber|minimalis[mt]\w*|neo[ -]?classical|solo piano", ("none", "long", None, None, "clean", {"grit": 0, "space": .5})),
    (r"rock", ("rock", "root_notes", None, "power_chords", "raw", {"grit": .5})),
    (r"slow ?core|sad ?core", ("soft", "root_notes", "picking", "wall", "dreamy", {"dark": .5, "grit": .3, "space": .6}, {"bpm": (56, 84)})),
    (r"anime(?: opening| op)?", ("rock", "root_notes", "picking", "power_chords", "glossy", {"dark": .1, "grit": .5}, {"bpm": (148, 184)})),
    (r"carnival|circus|fairground", ("ska", "two_feel", None, None, "worn_tape", {"dark": .5}, {"bpm": (92, 150), "beat": {"snare": "..6...6...6...6.", "hat": ""}})),
    (r"horror|haunted|creepy|nightmare\w*", (None, None, None, None, "goth", {"dark": .95})),
)
ENERGY = (("intro", 3), ("pre", 6), ("verse", 5), ("chorus", 9), ("hook", 9), ("drop", 10), ("bridge", 5), ("break", 3), ("solo", 9), ("outro", 2), ("interlude", 3))


# Everyday words that are also styles. Alone in a sentence, "the trap door of the old house" is not a request.
EVERYDAY = r"house|trap|jungle|swing|roots|slam|drone|rave|doom|industrial|experimental|disco|hardcore|creepy|dub|drill|goth|ritual|vampir\w*|witch\w*|" \
           r"rock|punk|soul|lounge|snap|fusion|carnival|circus|pirate|jungle|desi|arabic|turkish|scottish|campfire|minimal|donk|neuro|grime|bassline|anime|norse|house|country|folk|blues|western|latin|surf|glitch|breaks|brutal|acoustic|march|military|trailer|epic|cinematic|orchestral|ballad|lullaby|classical|chamber|baroque|warehouse|boogie|glam|electro|noir|irish|celtic|rap|gospel|roots|salsa|tango|horror|haunted|nightmare\w*|minimalis[mt]\w*|meditat\w*|funk\w*|psychedeli\w*|cyber ?punk"
MUSIC = r"music|song|track|beats?|tune|instrumental|style|vibes?|anthem|groove|riffs?|jam|banger|ballad|bpm"


def has_guitars(style):
    """Does this style have distorted guitars?"""
    riffs = [r for slot in style[2:4] for r in ([slot] if isinstance(slot, str) else slot or ())]
    return style[1] == "follow" or any(RIFFS[r][0] == HEAVY for r in riffs)


def heard(text, genre=None):
    """The styles named in `text`, in the order they are said. In "goth reggae" the last one is the noun: it leads the groove.

    genre: what the model called the song. Given, an everyday word only counts if the model or the sentence agrees.
    """
    found, text = [], str(text or "").lower()

    def tag(match):  # "sweaty funk, tight drums": a short item in a list of tags
        item = re.split(r"[,;.\n]", text[:match.start()])[-1] + re.split(r"[,;.\n]", text[match.start():])[0]
        return len(item.split()) <= 3 and not re.search(r"\b(?:the|an?|my|your|our|in|on|of|at|to|for|with)\b", item)

    matches = []
    for words, style in GENRES:
        heavy = has_guitars(style)
        matches += [(m, style) for m in re.finditer(rf"\b(?:{words})\b" + (r"(?:[ -](?:metal|rock|punk)\b)?" if heavy else ""), text)]  # "doom metal" is one style
    taken = set()
    for match, style in sorted(matches, key=lambda m: -len(m[0].group())):  # the longest name wins: "death metal" is not also "metal"
        if taken & set(range(*match.span())):
            continue
        if genre is not None and re.fullmatch(EVERYDAY, match.group()) and len(text.split()) > 3 and match.group() not in genre.lower() \
                and not re.match(rf"(?:[ -]+\w+)?[ -]+(?:{MUSIC})\b", text[match.end():]) \
                and not tag(match):
            continue
        found.append((match.start(), style))
        taken |= set(range(*match.span()))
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


def _write(patterns, floor, chords, beats, key, dark, rng, together=0):
    """One line of riff text per bar. chords: [[(beat in the bar, Chord)]]."""
    order = rng.sample(range(len(patterns)), len(patterns))
    form = [order[i % len(order)] for i in (0, 1, 0, 2, 0, 1, 0, 3)]
    if together:
        first = rng.randrange(len(patterns) // together) * together
        form = [first + i % together for i in range(8)]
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
    from .character import SYNTHS, TRAITS, parse_riff
    from .instruments import OWN
    from .score import chord_segments
    from .theory import Key, parse_key

    choice = song.pop("pick", {})
    sections = {name: section.pop("pick", {}) for name, section in song["sections"].items()}
    said, also = heard(style, song["genre"]), heard(song["genre"])
    if not said and not set(choice) & {"groove", "color", "riff"} and not any({"groove", "riff"} & set(p) for p in sections.values()):
        return song  # a plan in the older style, and nothing here to add
    beaten = [s for s in said if s[0] not in (None, "none")]  # "djent with ambient breaks" still has drums
    head = next((s for s in reversed(beaten or said) if s[0]), None) or next((s for s in reversed(also) if s[0]), None)
    asked = {s[0] for s in beaten or said if s[0]}
    main = (choice.get("groove") or [None])[0]
    if main is None or (asked and main not in asked and not (len(said) == 1 and main in {s[0] for s in also})):
        main = head[0] if head else main
    if main is None:
        main = next((p["groove"][0] for p in sections.values() if "groove" in p), "rock")
    helper = head or (None, None, None, None, None, {})
    twist = helper[6] if len(helper) > 6 and helper[0] == main else {}
    groove = {**GROOVES[main], **twist, "beat": {d: line for d, line in {**GROOVES[main]["beat"], **twist.get("beat", {})}.items() if line}}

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
    # the model likes metal riffs: in trap or house, only if the user asked for guitars
    polite = beaten and not any(map(has_guitars, beaten)) and not re.search(r"guitar|riff|metal|rock|punk", style, re.I)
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
        here = groove if here == main else GROOVES[here]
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
        write = lambda patterns, low, together=0: _write(patterns, low, parts, song["beats"], key, dark, rng, together)
        usual = helper[3] if energy >= 7 else helper[2]
        usual = [usual] if isinstance(usual, str) else list(usual or ())
        riffs = picked.get("riff") or (usual if usual and energy >= 2.5 and not choice.get("riff") else choice.get("riff", []))
        if polite and any(RIFFS[r][0] == HEAVY for r in riffs if r != "none"):
            riffs = [r for r in riffs if r == "none" or RIFFS[r][0] != HEAVY] or [r for r in usual if RIFFS[r][0] != HEAVY]
            if section["lead_role"] == "none" and energy >= 4.5 and not riffs:
                section["lead_role"] = "sing"  # the riff was the tune, so the lead gets one
        layers = dict(section.get("riff", {}))
        for riff in riffs:
            if riff != "none":
                tone, low, patterns = RIFFS[riff]
                layers.setdefault(heavy if tone == HEAVY else tone, write(patterns, low + (2 if tone == HEAVY and grit < .8 else 0), IN_ORDER.get(riff, 0)))
        if here.get("lock") and energy >= 4.5 and heavy in layers:  # the kick is the riff
            hits = {int(at * 4) for at, *_ in parse_riff(layers[heavy], song["beats"])}
            size, grids = song["beats"] * 4, section["beat"]
            section["beat"] = [{**grids[bar % len(grids)], "kick": "".join("9" if bar * size + i in hits else "." for i in range(size))} for bar in range(bars)]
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
