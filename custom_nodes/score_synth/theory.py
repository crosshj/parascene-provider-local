"""Notes, keys and chords. No audio, no ComfyUI."""

import re

NATURAL = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
ACCIDENTAL = {"": 0, "#": 1, "b": -1, "♯": 1, "♭": -1, "##": 2, "bb": -2}

MODES = {
    "major": (0, 2, 4, 5, 7, 9, 11),
    "minor": (0, 2, 3, 5, 7, 8, 10),
    "dorian": (0, 2, 3, 5, 7, 9, 10),
    "phrygian": (0, 1, 3, 5, 7, 8, 10),
    "lydian": (0, 2, 4, 6, 7, 9, 11),
    "mixolydian": (0, 2, 4, 5, 7, 9, 10),
    "locrian": (0, 1, 3, 5, 6, 8, 10),
}
MODE_SUFFIX = {
    "major": "", "minor": "m", "dorian": "dor", "phrygian": "phr",
    "lydian": "lyd", "mixolydian": "mix", "locrian": "loc",
}
# Semitones from a mode's tonic up to the tonic of its parent major key.
PARENT_MAJOR = {
    "major": 0, "minor": 3, "dorian": 10, "phrygian": 8,
    "lydian": 7, "mixolydian": 5, "locrian": 1,
}

SHARP_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
FLAT_NAMES = ("C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B")
# Parent major pitch class -> number of sharps (negative: flats).
SIGNATURE = {0: 0, 7: 1, 2: 2, 9: 3, 4: 4, 11: 5, 6: 6, 5: -1, 10: -2, 3: -3, 8: -4, 1: -5}

QUALITIES = {
    "": (0, 4, 7), "maj": (0, 4, 7), "M": (0, 4, 7),
    "m": (0, 3, 7), "min": (0, 3, 7), "-": (0, 3, 7),
    "5": (0, 7), "6": (0, 4, 7, 9), "m6": (0, 3, 7, 9),
    "7": (0, 4, 7, 10), "maj7": (0, 4, 7, 11), "M7": (0, 4, 7, 11),
    "m7": (0, 3, 7, 10), "min7": (0, 3, 7, 10), "-7": (0, 3, 7, 10),
    "mmaj7": (0, 3, 7, 11), "9": (0, 4, 7, 10, 2), "maj9": (0, 4, 7, 11, 2),
    "m9": (0, 3, 7, 10, 2), "add9": (0, 4, 7, 2), "madd9": (0, 3, 7, 2),
    "sus2": (0, 2, 7), "sus4": (0, 5, 7), "sus": (0, 5, 7), "7sus4": (0, 5, 7, 10),
    "dim": (0, 3, 6), "°": (0, 3, 6), "dim7": (0, 3, 6, 9), "m7b5": (0, 3, 6, 10),
    "ø": (0, 3, 6, 10), "aug": (0, 4, 8), "+": (0, 4, 8), "11": (0, 4, 7, 10, 5),
    "m11": (0, 3, 7, 10, 5), "13": (0, 4, 7, 10, 9),
}

NOTE_RE = re.compile(r"^([A-Ga-g])(##|bb|#|b|♯|♭)?(-?\d)$")
CHORD_RE = re.compile(r"^([A-G])(##|bb|#|b|♯|♭)?([^/\s]*)(?:/([A-G])(#|b|♯|♭)?)?$")
KEY_RE = re.compile(r"^\s*([A-Ga-g])\s*(#|b|♯|♭|sharp|flat)?\s*[- ]?\s*([A-Za-z]*)")


def note_to_midi(name):
    """'F#5' -> 78. None if it isn't a note."""
    match = NOTE_RE.match(str(name).strip())
    if not match:
        return None
    letter, accidental, octave = match.groups()
    return NATURAL[letter.upper()] + ACCIDENTAL[accidental or ""] + 12 * (int(octave) + 1)


class Key:
    def __init__(self, tonic, mode="major"):
        self.tonic = tonic % 12
        self.mode = mode if mode in MODES else "major"
        self.sharps = SIGNATURE[(self.tonic + PARENT_MAJOR[self.mode]) % 12]
        if self.sharps == 6 and self.mode == "minor":
            self.sharps = -6  # Eb minor reads better than D# minor
        names = list(FLAT_NAMES if self.sharps < 0 else SHARP_NAMES)
        if self.mode == "minor":  # the raised 7th: C# in D minor, not Db
            names[(self.tonic - 1) % 12] = SHARP_NAMES[(self.tonic - 1) % 12]
        self.names = tuple(names)
        self.scale = frozenset((self.tonic + step) % 12 for step in MODES[self.mode])

    def __str__(self):
        return self.names[self.tonic] + MODE_SUFFIX[self.mode]

    @property
    def label(self):
        return f"{self.names[self.tonic]} {self.mode}"

    @property
    def minorish(self):
        return 3 in MODES[self.mode]

    def transposed(self, semitones):
        return Key(self.tonic + semitones, self.mode)

    def note_name(self, midi):
        return f"{self.names[midi % 12]}{midi // 12 - 1}"

    def step(self, midi, steps):
        """Move by scale steps, up or down."""
        direction = 1 if steps > 0 else -1
        left = abs(steps)
        while left:
            midi += direction
            if midi % 12 in self.scale:
                left -= 1
        return midi


def parse_key(text):
    """Accepts 'Em', 'E minor', 'F# dorian', 'Bb'. None if unreadable."""
    match = KEY_RE.match(str(text or ""))
    if not match:
        return None
    letter, accidental, rest = match.groups()
    shift = {"#": 1, "♯": 1, "sharp": 1, "b": -1, "♭": -1, "flat": -1}.get(accidental, 0)
    word = rest.lower()
    if rest == "m" or word.startswith("min") or word.startswith("aeo"):
        mode = "minor"
    else:
        mode = next((m for m in MODES if len(word) >= 3 and m.startswith(word[:3])), "major")
    return Key(NATURAL[letter.upper()] + shift, mode)


class Chord:
    def __init__(self, root, intervals, bass=None, suffix=""):
        self.root = root % 12
        self.intervals = tuple(intervals)
        self.bass = self.root if bass is None else bass % 12
        self.suffix = suffix

    @property
    def pitch_classes(self):
        return [(self.root + i) % 12 for i in self.intervals]

    @property
    def minor_third(self):
        return 3 in self.intervals

    def name(self, key, shift=0):
        text = key.names[(self.root + shift) % 12] + self.suffix
        if self.bass != self.root:
            text += "/" + key.names[(self.bass + shift) % 12]
        return text

    def bass_note(self):
        """Bass note from A1 up to G#2."""
        return 33 + (self.bass - 33) % 12

    def root_position(self):
        """The root in the same low octave, for power chords."""
        return 33 + (self.root - 33) % 12

    def voicing(self, center=67.9):
        """Close position, in the inversion whose average sits nearest `center`."""
        classes = sorted(set(self.pitch_classes))
        best = None
        for start in range(len(classes)):
            for octave in (4, 5, 6):
                notes = [classes[start] + 12 * octave]
                for k in range(1, len(classes)):
                    pc = classes[(start + k) % len(classes)]
                    notes.append(notes[-1] + (pc - notes[-1]) % 12)
                distance = abs(sum(notes) / len(notes) - center)
                if best is None or distance < best[0]:
                    best = (distance, notes)
        return best[1]


def parse_chord(text):
    """'F#m7/C#' -> Chord. Unknown suffixes fall back to a plain triad. None if unreadable."""
    raw = str(text or "").strip().strip('"')
    match = CHORD_RE.match(raw)
    if not match:
        return None
    letter, accidental, suffix, bass, bass_accidental = match.groups()
    root = NATURAL[letter] + ACCIDENTAL[accidental or ""]
    clean = suffix.replace("(", "").replace(")", "").replace("Maj", "maj").replace("Δ", "maj7")
    clean = {"major": "", "minor": "m", "min": "m", "maj": "", "M": ""}.get(clean, clean)
    if clean not in QUALITIES:
        is_minor = re.match(r"^(m|min|-)(?!aj)", clean)
        clean = "m" if is_minor else ""
    bass_pc = None if bass is None else NATURAL[bass] + ACCIDENTAL[bass_accidental or ""]
    return Chord(root, QUALITIES[clean], bass_pc, clean)


def diatonic_chord(key, degree):
    """The triad on a scale degree (0 = tonic)."""
    scale = MODES[key.mode]
    root = scale[degree % 7]
    third = (scale[(degree + 2) % 7] - root) % 12
    fifth = (scale[(degree + 4) % 7] - root) % 12
    suffix = {(4, 7): "", (3, 7): "m", (3, 6): "dim", (4, 8): "aug"}.get((third, fifth), "")
    return Chord(key.tonic + root, QUALITIES[suffix], None, suffix)


def rekey_chord(chord, old, new):
    """Move a chord to a new key. When the mode changes, keep its scale degree."""
    shift = new.tonic - old.tonic
    if old.mode != new.mode:
        offset = (chord.root - old.tonic) % 12
        if offset in MODES[old.mode]:
            return diatonic_chord(new, MODES[old.mode].index(offset))
    return Chord(chord.root + shift, chord.intervals, chord.bass + shift, chord.suffix)
