"""Melody and chords to and from ABC notation."""

import re
from fractions import Fraction

from .character import parse_riff
from .score import ScoreError, chord_segments, lead_text, parse_lead, snap, timeline
from .theory import Key, diatonic_chord, parse_chord, parse_key

SHARP_ORDER, FLAT_ORDER = "FCGDAEB", "BEADGCF"
LETTERS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
SECTION_RE = re.compile(
    r"\b(intro|verse|pre-?\s?chorus|chorus|refrain|hook|bridge|break(?:down)?|solo|drop|riff|interlude|build|outro|ending|coda)\b", re.I)


def _signature(sharps):
    letters = SHARP_ORDER[:sharps] if sharps > 0 else FLAT_ORDER[:-sharps]
    return {letter: (1 if sharps > 0 else -1) for letter in letters}


def _pitch(midi, key, bar_state):
    """Spell one note, adding an accidental only when the bar needs one."""
    name = key.names[midi % 12]
    letter, accidental = name[0], {"#": 1, "b": -1}.get(name[1:], 0)
    octave = (midi - accidental) // 12 - 1
    current = bar_state.get((letter, octave), _signature(key.sharps).get(letter, 0))
    mark = ""
    if current != accidental:
        mark = {1: "^", -1: "_", 0: "="}[accidental]
        bar_state[(letter, octave)] = accidental
    if octave >= 5:
        return mark + letter.lower() + "'" * (octave - 5)
    return mark + letter + "," * (4 - octave)


def _length(beats):
    units = Fraction(beats) * 4  # L:1/16
    if units.denominator == 1:
        return "" if units == 1 else str(units.numerator)
    top = "" if units.numerator == 1 else str(units.numerator)
    return f"{top}/{units.denominator}"


def riff_tune(section, beats):
    """A section with a riff and no melody: the riff is the tune. Written an octave up when it is too low to read."""
    riff = next((lines for tone, lines in section.get("riff", {}).items() if tone not in ("bass", "808", "reese")), None)
    notes, end = [], 0
    for start, length, pitch, _styles in parse_riff(riff or [], beats):
        start, length = snap(start), snap(length)
        if length > 0 and start >= end:
            notes.append((start, length, pitch))
            end = start + length
    lift = 12 if notes and sum(p for *_, p in notes) / len(notes) < 48 else 0
    return [(s, d, p + lift) for s, d, p in notes]


def write_abc(song):
    base, beats = parse_key(song["key"]), song["beats"]
    lines = [
        "X:1", f"T:{song['title']}", f"M:{beats}/4", "L:1/16", f"Q:1/4={song['bpm']}", f"K:{base}", "V: Vocal",
    ]
    current = str(base)
    for _bar, name, shift, section in timeline(song):
        key = base.transposed(shift)
        bars = len(section["chords"])
        lines.append(f"% {name.replace('_', ' ')}")
        if str(key) != current:
            lines.append(f"K:{key}")
            current = str(key)
        notes = [(s, d, p + shift) for s, d, p in parse_lead(section["lead"], bars, beats) or riff_tune(section, beats)]
        chords = chord_segments(section, beats)
        out = []
        for bar in range(bars):
            start, end, state, text = Fraction(bar * beats), Fraction((bar + 1) * beats), {}, ""
            marks = {s: c for s, _d, c in chords if start <= s < end}
            edges = {start, end, *marks}
            for s, d, _p in notes:
                edges.update(e for e in (s, s + d) if start < e < end)
            edges = sorted(edges)
            for low, high in zip(edges, edges[1:]):
                if low in marks:
                    text += f'"{marks[low].name(key, shift)}"'
                note = next((n for n in notes if n[0] <= low < n[0] + n[1]), None)
                if note is None:
                    text += "z" + _length(high - low)
                else:
                    text += _pitch(note[2], key, state) + _length(high - low)
                    text += "-" if note[0] + note[1] > high else ""
            out.append(text)
        for i in range(0, bars, 4):
            lines.append("|".join(out[i:i + 4]) + "|")
    lines[-1] += "]"
    return "\n".join(lines) + "\n"


class _Voice:
    def __init__(self, name, key):
        self.name, self.key = name, key
        self.notes, self.chords, self.marks = [], [], []
        self.bar_start, self.at = Fraction(0), Fraction(0)
        self.first_bar, self.seen, self.tie, self.accidentals = True, 0, False, {}

    def close_bar(self, beats):
        used = self.at - self.bar_start
        if used <= 0:
            return
        if self.first_bar and used < beats:  # pickup: line it up with the first full bar
            gap = beats - used
            self.notes = [[s + gap, d, p] for s, d, p in self.notes]
            self.chords = [(s + gap, c) for s, c in self.chords]
        if used > beats:
            end = self.bar_start + beats
            self.notes = [[s, min(d, end - s), p] for s, d, p in self.notes if s < end]
        self.bar_start += beats
        self.at = self.bar_start
        self.first_bar, self.accidentals = False, {}


TOKEN = re.compile(
    r'(?P<chord>"[^"]*")|(?P<field>\[[A-Za-z]:[^\]]*\])|(?P<grace>\{[^}]*\})|(?P<deco>![^!\n]*!|\+[^+\n]*\+)'
    r"|(?P<stack>\[[^\]|:\"]*[A-Ga-g][^\]|:\"]*\](?P<slen>\d*(?:/+\d*)?))"
    r"|(?P<tuplet>\(\d(?::\d?)*)|(?P<bar>:?\|+[:\]]?|::|\[\||\|\])"
    r"|(?P<note>(?P<acc>\^\^|\^|__|_|=)?(?P<letter>[A-Ga-g])(?P<oct>[,']*)(?P<len>\d*(?:/+\d*)?))"
    r"|(?P<rest>[zxZX])(?P<rlen>\d*(?:/+\d*)?)|(?P<tie>-)|(?P<broken>[<>]+)|(?P<ending>\[?[12](?=[\s\"A-Ga-g]))|(?P<skip>.)",
    re.S)
NOTE_IN_STACK = re.compile(r"(\^\^|\^|__|_|=)?([A-Ga-g])([,']*)")


def _read_length(text):
    if not text:
        return Fraction(1)
    if "/" not in text:
        return Fraction(int(text)) or Fraction(1)
    top, _, bottom = text.partition("/")
    slashes = 1 + bottom.count("/")
    bottom = bottom.strip("/")
    return Fraction(int(top) if top else 1, int(bottom) if bottom and int(bottom) else 2 ** slashes)


def read_abc(text):
    """-> dict(title, bpm, key, beats, bars, notes, chords, marks). Times are in quarter-note beats."""
    text = str(text or "").replace("\r", "")
    if not re.search(r"^\s*K:", text, re.M):
        raise ScoreError("The ABC has no key line (K:).")
    title, bpm, beats, unit, key = "", None, Fraction(4), None, Key(0)
    voices, voice, sections = {}, None, []

    def select(name):
        name = (name.split() or ["1"])[0]
        if name not in voices:
            voices[name] = _Voice(name, key)
        return voices[name]

    def meter(value):
        value = {"C": "4/4", "C|": "2/2"}.get(value.strip(), value)
        found = re.match(r"\s*(\d+)\s*/\s*(\d+)", value)
        return Fraction(int(found[1]) * 4, int(found[2])) if found and int(found[2]) and int(found[1]) else beats

    body = False
    for line in text.split("\n"):
        code, _, comment = line.partition("%")
        if comment and SECTION_RE.search(comment):
            sections.append(re.sub(r"\s+", " ", comment.strip(" -%[]"))[:40])
        code = code.strip()
        header = re.match(r"^([A-Za-z]):\s*(.*)$", code)
        if header:
            field, value = header.groups()
            if field == "T" and not title:
                title = value.strip()
            elif field == "M":
                beats = meter(value)
            elif field == "L":
                found = re.match(r"(\d+)\s*/\s*(\d+)", value)
                unit = Fraction(int(found[1]) * 4, int(found[2])) if found and int(found[2]) else unit
            elif field == "Q":
                found = re.search(r"(?:(\d+)\s*/\s*(\d+)\s*=\s*)?(\d+(?:\.\d+)?)\s*$", re.sub(r'"[^"]*"', "", value).strip())
                if found:
                    bpm = float(found[3]) * (4 * int(found[1]) / int(found[2]) if found[1] and int(found[2]) else 1)
            elif field == "K":
                new = parse_key(value)
                if new:
                    if not body:
                        key, body = new, True
                    for v in voices.values():  # V: lines may come before K:, as in YuE2 and ACE scores
                        v.key = new
            elif field == "V":
                voice = select(value)
            elif field == "P" and body:
                sections.append(value.strip()[:40])
            continue
        if not body or not code:
            continue
        voice = voice or select("1")
        unit = unit or (Fraction(1, 4) if beats < 3 else Fraction(1, 2))
        voice = _read_line(code, voice, voices, select, unit, beats, sections)

    for v in voices.values():
        v.close_bar(beats)
    playable = [v for v in voices.values() if v.notes]
    if not playable:
        raise ScoreError("The ABC has no notes.")
    lead = next((v for v in playable if re.search(r"vocal|lead|melody|voice", v.name, re.I)), playable[0])
    chords = lead.chords or next((v.chords for v in voices.values() if v.chords), [])
    if beats.denominator != 1 or not 2 <= beats <= 7:
        raise ScoreError(f"This time signature isn't supported ({float(beats):g} quarter notes per bar).")
    return {
        "title": title or "Untitled", "bpm": bpm, "key": key, "beats": int(beats),
        "bars": int(lead.bar_start / beats), "notes": [tuple(n) for n in lead.notes],
        "chords": chords, "marks": lead.marks,
    }


def _read_line(code, voice, voices, select, unit, beats, sections):
    tuplet, scale, previous, broken = 0, Fraction(1), None, None

    def pitch(accidental, letter, octave):
        number = 5 if letter.islower() else 4
        number += octave.count("'") - octave.count(",")
        upper = letter.upper()
        slot = (upper, number)
        if accidental:
            voice.accidentals[slot] = {"^": 1, "^^": 2, "_": -1, "__": -2, "=": 0}[accidental]
        shift = voice.accidentals.get(slot, _signature(voice.key.sharps).get(upper, 0))
        return LETTERS[upper] + shift + 12 * (number + 1)

    def add(midi, length):
        nonlocal tuplet, scale, previous, broken
        length = length * unit
        if tuplet:
            length *= scale
            tuplet -= 1
        if broken:
            length *= broken
            broken = None
        if voice.seen < len(sections):
            voice.marks.append((voice.bar_start, sections[-1]))
            voice.seen = len(sections)
        if midi is not None:
            last = voice.notes[-1] if voice.notes else None
            if voice.tie and last and last[2] == midi and last[0] + last[1] == voice.at:
                last[1] += length
                previous = None
            else:
                voice.notes.append([voice.at, length, midi])
                previous = voice.notes[-1]
        else:
            previous = None
        voice.tie = False
        voice.at += length

    for match in TOKEN.finditer(code):
        if match["chord"]:
            chord = parse_chord(match["chord"].strip('"'))
            if chord:
                voice.chords.append((voice.at, chord))
        elif match["field"]:
            field, value = match["field"][1], match["field"][3:-1]
            if field == "K" and parse_key(value):
                voice.key = parse_key(value)
            elif field == "V":
                voice = select(value)
            elif field == "P":
                sections.append(value.strip()[:40])
        elif match["stack"]:
            tones = [pitch(*n) for n in NOTE_IN_STACK.findall(match["stack"].split("]")[0])]
            add(max(tones), _read_length(match["slen"]))
        elif match["tuplet"]:
            count = int(match["tuplet"][1])
            tuplet, scale = count, {2: Fraction(3, 2), 3: Fraction(2, 3), 4: Fraction(3, 4), 6: Fraction(1, 3)}.get(
                count, Fraction(2, count) if count else Fraction(1))
        elif match["bar"]:
            voice.close_bar(beats)
        elif match["note"]:
            add(pitch(match["acc"], match["letter"], match["oct"]), _read_length(match["len"]))
        elif match["rest"]:
            length = _read_length(match["rlen"])
            if match["rest"] in "ZX":
                for _ in range(min(64, int(length))):
                    voice.at = voice.bar_start + beats
                    voice.close_bar(beats)
            else:
                add(None, length)
        elif match["tie"]:
            voice.tie = True
        elif match["broken"]:
            step = Fraction(1, 2 ** len(match["broken"]))
            longer, shorter = 2 - step, step
            if match["broken"][0] == "<":
                longer, shorter = shorter, longer
            if previous:
                change = previous[1] * longer - previous[1]
                previous[1] += change
                voice.at += change
            broken = shorter
    return voice


def apply_abc(song, abc):
    """Use the ABC's melody, chords, key and tempo, and the song's arrangement."""
    beats, bars, key = abc["beats"], abc["bars"], abc["key"]
    styles = [song["sections"][entry["section"]] for entry in song["order"]]
    names = [entry["section"] for entry in song["order"]]
    notes = abc["notes"]
    average = sum(p for _s, _d, p in notes) / len(notes)
    lift = 12 if average < 60 else 0

    starts = sorted({int(at / beats): name for at, name in abc["marks"]}.items())
    if not starts or starts[0][0] > 0:
        starts.insert(0, (0, "intro" if starts else ""))
    if len(starts) == 1:
        starts = [(b, "") for b in range(0, bars, 8)]
    starts = [s for s in starts if s[0] < bars]

    # One chord per beat, so chords can change anywhere in a bar.
    grid, chord = [], None
    points = sorted(abc["chords"], key=lambda c: c[0])
    chord = points[0][1] if points else None
    i = 0
    for beat in range(bars * beats):
        while i < len(points) and points[i][0] < beat + Fraction(1, 2):
            chord = points[i][1]
            i += 1
        grid.append(chord)
    if chord is None:
        grid = _guess_chords(notes, key, bars, beats)

    sections, order = {}, []
    for index, (start, label) in enumerate(starts):
        end = starts[index + 1][0] if index + 1 < len(starts) else bars
        count = end - start
        word = re.sub(r"[^a-z0-9]+", "_", (SECTION_RE.search(label) or [label])[0].lower()).strip("_") or "part"
        match = next((k for k, n in enumerate(names) if n.startswith(word)), None)
        style = styles[match if match is not None else index * len(styles) // len(starts)]
        name, n = word, 2
        while name in sections:
            name, n = f"{word}_{n}", n + 1
        fit = lambda values: [values[k % len(values)] for k in range(count)]
        section = {**style}
        for part in ("drums", "guitar", "bass", "keys", "pad", "arp"):
            section[part] = fit(style[part])
        section["chords"] = []
        for bar in range(start, end):
            cells = [c.name(key) for c in grid[bar * beats:(bar + 1) * beats]]
            section["chords"].append(cells[0] if len(set(cells)) == 1 else " ".join(cells))
        low, high = Fraction(start * beats), Fraction(end * beats)
        inside = [(snap(s - low), min(snap(d), high - s), p + lift) for s, d, p in notes if low <= s < high]
        section["lead"] = lead_text(inside, count, beats, key)
        section["lead_role"] = "sing" if inside else "none"
        section["fills"] = [count - 1] if style["fills"] else []
        section["crashes"] = [b for b in style["crashes"] if b < count]
        section["riser"] = min(style["riser"], count)
        sections[name] = section
        order.append({"section": name, "shift": 0})
    song.update(sections=sections, order=order, key=str(key), beats=beats)
    if abc["bpm"]:
        song["bpm"] = round(max(50, min(220, abc["bpm"])))
    if abc["title"] != "Untitled":
        song["title"] = abc["title"][:80]
    return song


def _guess_chords(notes, key, bars, beats):
    """No chord symbols: pick the triad in the key that covers each bar best."""
    options = [diatonic_chord(key, d) for d in (0, 3, 4, 5, 2, 1)]
    grid, last = [], options[0]
    for bar in range(bars):
        low, high = bar * beats, (bar + 1) * beats
        weights = {}
        for start, length, pitch in notes:
            overlap = min(start + length, high) - max(start, low)
            if overlap > 0:
                weights[pitch % 12] = weights.get(pitch % 12, 0) + float(overlap)
        if weights:
            last = max(options, key=lambda c: sum(w for pc, w in weights.items() if pc in c.pitch_classes))
        grid += [last] * beats
    return grid
