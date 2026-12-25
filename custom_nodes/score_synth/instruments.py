"""The instruments a song can name, and where each one comes from.

Two sources: our own synth (OWN) and General MIDI presets in a SoundFont (SAMPLED).
A song only ever holds names, so the bank can change without touching any song.
"""

import os
import re

# Our own synth, by part. The first is the default.
OWN = {
    "lead": ("saw", "square", "soft", "pluck", "bell", "keys"),
    "harmony": ("same",),  # the lead's instrument
    "arp": ("bell", "pluck", "square"),
    "bass": ("synth", "sub", "pluck"),
    "keys": ("epiano",),
    "pad": ("supersaw",),
    "guitar": ("heavy",),
    "kit": ("acoustic", "electronic", "lofi", "chip"),
}

# name: (bank, program, closest lead sound of our own, octaves to move melodies so they fit the instrument)
SAMPLED = {
    "piano": (0, 0, "keys", 0), "honky_tonk": (0, 3, "keys", 0), "tine_piano": (0, 4, "keys", 0),
    "harpsichord": (0, 6, "pluck", 0), "clavinet": (0, 7, "pluck", -1),
    "celesta": (0, 8, "bell", 0), "glockenspiel": (0, 9, "bell", 0), "music_box": (0, 10, "bell", 0),
    "vibraphone": (0, 11, "bell", 0), "marimba": (0, 12, "pluck", 0), "xylophone": (0, 13, "pluck", 0),
    "tubular_bells": (0, 14, "bell", -1), "kalimba": (0, 108, "pluck", 0), "steel_drums": (0, 114, "bell", 0),
    "organ": (0, 16, "soft", 0), "rock_organ": (0, 18, "saw", 0), "church_organ": (0, 19, "soft", 0),
    "accordion": (0, 21, "square", 0), "harmonica": (0, 22, "square", 0),
    "nylon_guitar": (0, 24, "pluck", -1), "steel_guitar": (0, 25, "pluck", -1), "jazz_guitar": (0, 26, "pluck", -1),
    "clean_guitar": (0, 27, "pluck", -1), "overdrive_guitar": (0, 29, "saw", -1), "distortion_guitar": (0, 30, "saw", 0),
    "ukulele": (8, 24, "pluck", 0), "mandolin": (16, 25, "pluck", 0), "banjo": (0, 105, "pluck", -1),
    "sitar": (0, 104, "pluck", -1), "koto": (0, 107, "pluck", 0), "shamisen": (0, 106, "pluck", -1),
    "upright_bass": (0, 32, "pluck", -2), "finger_bass": (0, 33, "pluck", -2), "pick_bass": (0, 34, "pluck", -2),
    "fretless_bass": (0, 35, "pluck", -2), "slap_bass": (0, 36, "pluck", -2), "synth_bass": (0, 38, "saw", -2),
    "acid_bass": (8, 38, "saw", -2),
    "violin": (0, 40, "saw", 0), "viola": (0, 41, "saw", -1), "cello": (0, 42, "saw", -2),
    "fiddle": (0, 110, "saw", 0), "harp": (0, 46, "pluck", 0), "pizzicato": (0, 45, "pluck", 0),
    "tremolo_strings": (0, 44, "saw", 0), "strings": (0, 48, "saw", 0), "slow_strings": (0, 49, "saw", 0),
    "synth_strings": (0, 50, "saw", 0), "orchestra": (12, 48, "saw", -1),
    "choir": (0, 52, "soft", -1), "voice": (0, 53, "soft", -1),
    "trumpet": (0, 56, "saw", -1), "muted_trumpet": (0, 59, "square", -1), "trombone": (0, 57, "saw", -2),
    "tuba": (0, 58, "saw", -3), "french_horn": (0, 60, "soft", -2), "brass": (0, 61, "saw", -1),
    "synth_brass": (0, 62, "saw", -1),
    "soprano_sax": (0, 64, "square", 0), "alto_sax": (0, 65, "square", -1), "tenor_sax": (0, 66, "square", -1),
    "oboe": (0, 68, "square", 0), "english_horn": (0, 69, "square", -1), "bassoon": (0, 70, "square", -2),
    "clarinet": (0, 71, "square", 0), "piccolo": (0, 72, "soft", 1), "flute": (0, 73, "soft", 0),
    "recorder": (0, 74, "soft", 0), "pan_flute": (0, 75, "soft", 0), "shakuhachi": (0, 77, "soft", 0),
    "whistle": (0, 78, "soft", 0), "ocarina": (0, 79, "soft", 0), "tin_whistle": (24, 75, "soft", 0),
    "bagpipes": (0, 109, "square", -1),
    "warm_pad": (0, 89, "soft", -1), "glass_pad": (0, 92, "bell", -1), "halo_pad": (0, 94, "soft", -1),
    "sweep_pad": (0, 95, "saw", -1), "fantasia": (0, 88, "bell", 0),
}

# Bowed, blown or sung: the player shapes a note after it starts. SOLO players also add vibrato.
SOLO = {"violin", "viola", "cello", "fiddle", "voice", "trumpet", "muted_trumpet", "trombone", "french_horn", "soprano_sax", "alto_sax",
        "tenor_sax", "oboe", "english_horn", "bassoon", "clarinet", "flute", "recorder", "pan_flute", "shakuhachi", "ocarina", "tin_whistle",
        "whistle", "harmonica"}
SUSTAINED = SOLO | {"strings", "slow_strings", "synth_strings", "orchestra", "choir", "brass", "tuba", "accordion", "piccolo"}

# name: (bank, program, closest kit of our own)
KITS = {
    "studio": (128, 0, "acoustic"), "room": (128, 8, "acoustic"), "power": (128, 16, "acoustic"),
    "808": (128, 25, "electronic"), "dance": (128, 26, "electronic"), "jazz": (128, 32, "acoustic"),
    "breakbeat": (128, 0, "acoustic"),  # the studio kit, sped up and chopped: see character.breakbeat
    "brush": (128, 40, "acoustic"), "orchestral": (128, 48, "acoustic"),
}

# Other words a language model may use.
ALIASES = {
    "synth_lead": "saw", "sawtooth": "saw", "supersaw_lead": "saw", "chiptune": "square", "chip": "square", "pulse": "square",
    "sine": "soft", "triangle": "soft", "electric_piano": "keys", "epiano": "keys", "rhodes": "tine_piano", "wurlitzer": "tine_piano",
    "grand_piano": "piano", "acoustic_piano": "piano", "bells": "bell", "chimes": "tubular_bells", "celeste": "celesta",
    "hammond": "organ", "hammond_organ": "organ", "pipe_organ": "church_organ", "bandoneon": "accordion",
    "classical_guitar": "nylon_guitar", "spanish_guitar": "nylon_guitar", "acoustic_guitar": "steel_guitar",
    "electric_guitar": "clean_guitar", "lead_guitar": "overdrive_guitar", "distorted_guitar": "distortion_guitar",
    "guitar": "steel_guitar", "double_bass": "upright_bass", "contrabass": "upright_bass", "acoustic_bass": "upright_bass",
    "electric_bass": "finger_bass", "bass_guitar": "finger_bass", "808": "sub", "808_bass": "sub", "sub_bass": "sub",
    "string_section": "strings", "string_ensemble": "strings", "horn": "french_horn", "horns": "brass", "brass_section": "brass",
    "sax": "tenor_sax", "saxophone": "tenor_sax", "shakuhachi_flute": "shakuhachi", "vocals": "voice", "voices": "choir",
    "synth_pad": "supersaw", "pad": "supersaw", "plucked": "pluck", "penny_whistle": "tin_whistle",
}
KIT_ALIASES = {
    "jungle": "breakbeat", "dnb": "breakbeat", "drum_and_bass": "breakbeat", "amen": "breakbeat", "breaks": "breakbeat",
    "rock": "power", "metal": "power", "live": "studio", "standard": "studio", "real": "studio", "pop": "studio", "trap": "808",
    "909": "dance", "house": "dance", "techno": "dance", "edm": "dance", "brushes": "brush", "orchestra": "orchestral",
    "cinematic": "orchestral", "epic": "orchestral", "timpani": "orchestral", "lo_fi": "lofi", "hiphop": "lofi",
    "boombap": "lofi", "chiptune": "chip", "8bit": "chip", "electro": "electronic", "synth": "electronic", "drum_machine": "electronic",
}
# How our own lead sounds translate to the parts that have fewer.
NEAREST = {
    "lead": {}, "harmony": {},
    "arp": {"saw": "square", "soft": "bell", "keys": "bell"},
    "bass": {"saw": "synth", "square": "synth", "soft": "sub", "bell": "pluck", "keys": "pluck"},
}


def pick(slot, value):
    """Any wording -> an instrument name this part can play."""
    own, default = OWN[slot], OWN[slot][0]
    sampled, aliases = (KITS, KIT_ALIASES) if slot == "kit" else (SAMPLED, ALIASES)
    word = re.sub(r"[^a-z0-9]+", "_", str(value or "").lower()).strip("_")
    if slot == "guitar" and re.search("electric|distort|overdrive|metal|rock", word):
        return default  # ours sounds more like an amp than the sampled ones
    for name in (word, aliases.get(word), word[:-1] if word.endswith("s") else None):
        if name in own or name in sampled:
            return name
        if slot != "kit" and name in OWN["lead"]:  # a sound of ours that another part has
            return NEAREST[slot].get(name, default) if slot in ("arp", "bass") else name if slot == "harmony" else default
    # "warm felt piano", "solo violin with vibrato": the longest name found inside wins
    found = [n for n in (*own, *sampled, *aliases) if re.search(rf"(^|_){n}s?(_|$)", word)]
    return pick(slot, max(found, key=len)) if found else default


def fallback(slot, name):
    """The closest sound of our own, for when there is no SoundFont."""
    if slot == "kit":
        return KITS[name][2]
    kind = SAMPLED[name][2]
    if slot in ("lead", "harmony"):
        return kind
    if slot in ("arp", "bass"):
        return NEAREST[slot].get(kind, kind)
    return OWN[slot][0]


BANK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "soundfonts", "GeneralUser-GS.sf2")
_loaded = {}


def find_bank():
    """The SoundFont that ships with this pack. SCORE_SYNTH_SOUNDFONT can name another file."""
    path = os.environ.get("SCORE_SYNTH_SOUNDFONT", "").strip() or BANK
    return path if os.path.isfile(path) else None


def load_bank():
    """The SoundFont, kept in memory between songs, or None."""
    from .sf2 import SoundFont, SoundFontError

    path = find_bank()
    if not path:
        return None
    if path not in _loaded:
        try:
            _loaded[path] = SoundFont(path)
        except (SoundFontError, OSError) as error:
            print(f"[score_synth] {error}")
            _loaded[path] = None
    return _loaded[path]
