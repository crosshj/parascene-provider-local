"""The song format: read it from messy LLM text, repair it, fit it to a length.

A song is plain data:

  title, genre, bpm, key, beats (per bar), swing 0-1, ending
  sounds   {"lead", "harmony", "arp", "bass", "keys", "pad", "guitar", "kit"}: names from instruments.py
  mix      {bus: multiplier}
  sections {name: {chords, drums, guitar, bass, keys, pad, arp, lead, ...}}
  order    [{"section": name, "shift": semitones}, ...]

`chords` has one string per bar; "C G" splits the bar evenly. Each part is one
value for the section, or a list with one value per bar.
"""

import json
import random
import re
from fractions import Fraction

from .instruments import OWN, pick
from .theory import NOTE_RE, Key, diatonic_chord, note_to_midi, parse_chord, parse_key, rekey_chord

MIN_BPM, MAX_BPM = 50, 220
MIN_SECONDS, MAX_SECONDS, DEFAULT_SECONDS = 15, 300, 90
MAX_SECTION_BARS = 32
GRID = 24  # smallest time step: 1/24 beat, which fits 32nds and triplets

DRUMS = ("none", "half", "rock", "drive", "blast", "four", "boombap", "trap", "break", "soft", "build")
GUITAR = ("none", "sustain", "chug", "gallop", "strum", "pick")
BASS = ("none", "long", "8", "root5", "octave", "walk")
KEYS = ("none", "block", "offbeat", "stabs", "ballad")
ENDINGS = ("ring", "stop", "fade")
BUSES = ("drums", "guitar", "bass", "lead", "pad", "keys", "arp")
ROLES = ("none", "sing", "riff", "solo")

ALIASES = {
    "off": "none", "no": "none", "silent": "none", "silence": "none", "rest": "none", "": "none",
    "halftime": "half", "half-time": "half", "fast": "drive", "punk": "drive", "metal": "drive",
    "double": "blast", "blastbeat": "blast", "house": "four", "disco": "four", "techno": "four",
    "four-on-the-floor": "four", "dance": "four", "hiphop": "boombap", "hip-hop": "boombap",
    "lofi": "boombap", "lo-fi": "boombap", "breakbeat": "break", "dnb": "break", "brush": "soft",
    "brushes": "soft", "ballad": "soft", "light": "soft", "pop": "rock", "basic": "rock",
    "roll": "build", "eighths": "8", "eighth": "8", "8th": "8", "8ths": "8", "driving": "8",
    "whole": "long", "sustained": "long", "sustain": "long", "walking": "walk", "octaves": "octave",
    "power": "sustain", "powerchords": "sustain", "palm": "chug", "mute": "chug", "muted": "chug",
    "arpeggio": "pick", "picked": "pick", "fingerpick": "pick", "acoustic": "strum",
    "chords": "block", "sustained chords": "block",
}


class ScoreError(ValueError):
    """The score can't be used, even after repair."""


# ---------- reading LLM text ----------

def extract_json(text):
    """The first usable JSON object in `text`. Closes brackets if it was cut off."""
    raw = re.sub(r"<think>.*?</think>", "", str(text or ""), flags=re.S)
    raw = raw.replace("“", '"').replace("”", '"')
    start = raw.find("{")
    while start != -1:
        found = _read_object(raw[start:])
        if isinstance(found, dict) and found:
            return found
        start = raw.find("{", start + 1)
    raise ScoreError("The language model did not return a readable score.")


def _loose(text):
    text = re.sub(r"//[^\n\"]*(?=\n)", "", text)
    return re.sub(r",(\s*[}\]])", r"\1", text)


def _read_object(text):
    for candidate in (text, _loose(text)):
        try:
            return json.JSONDecoder().raw_decode(candidate)[0]
        except (ValueError, RecursionError):
            pass
    return _read_truncated(_loose(text))


def _read_truncated(text):
    """Cut back to the last complete value, then close whatever is still open."""
    stack, in_string, escaped, cuts = [], False, False, []
    for i, ch in enumerate(text):
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch in "{[":
            stack.append("}" if ch == "{" else "]")
        elif ch in "}]":
            if not stack or stack.pop() != ch:
                break
            cuts.append((i + 1, "".join(reversed(stack))))
        elif ch == ",":
            cuts.append((i, "".join(reversed(stack))))
    for end, closing in reversed(cuts[-200:]):
        try:
            return json.loads(text[:end] + closing)
        except ValueError:
            continue
    return None


# ---------- small cleaners ----------

def _number(value, default, low, high):
    if isinstance(value, bool):
        return default
    if isinstance(value, str):
        match = re.search(r"-?\d+(?:\.\d+)?", value)
        value = match.group() if match else None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if number != number:
        return default
    return max(low, min(high, number))


def _choice(value, allowed, default):
    if value is True:
        return default if default != "none" else allowed[1]
    if value is None or value is False:
        return "none" if "none" in allowed else default
    word = str(value).strip().lower()
    if word in allowed:
        return word
    word = ALIASES.get(word, word)
    if word in allowed:
        return word
    for option in allowed:
        if option != "none" and len(option) > 1 and option in word:
            return option
    return default


def _per_bar(value, bars, clean):
    """One value, or a list that repeats to fill the section."""
    if isinstance(value, (list, tuple)):
        items = [clean(v) for v in value] or [clean(None)]
        return [items[i % len(items)] for i in range(bars)]
    return [clean(value)] * bars


def _compact(values):
    return values[0] if all(v == values[0] for v in values) else list(values)


def section_name(value, fallback):
    name = re.sub(r"[^a-z0-9]+", "_", str(value or "").lower()).strip("_")
    return name or fallback


def _chord_bars(raw, key):
    """Chords as one string per bar, with unreadable chords dropped."""
    if isinstance(raw, str):
        raw = [bar for bar in raw.split("|") if bar.strip()] if "|" in raw else raw.replace(",", " ").split()
    bars = []
    for bar in raw if isinstance(raw, (list, tuple)) else []:
        if isinstance(bar, (list, tuple)):
            bar = " ".join(str(c) for c in bar)
        found = [c for c in (parse_chord(t) for t in re.split(r"[\s,|]+", str(bar))) if c]
        if found:
            bars.append(found[:8])
        elif bars:
            bars.append(bars[-1])
    return bars


# ---------- melody ----------

TOKEN_RE = re.compile(r"([A-Ga-g](?:##|bb|#|b)?-?\d|~|_|-|[rRzZ](?![a-z]))\s*(?:[:/=]\s*)?(\d+/\d+|\d*\.?\d+)?")


def snap(beats):
    return Fraction(round(float(beats) * GRID), GRID)


def _tokens(text):
    out = []
    for name, length in TOKEN_RE.findall(str(text)):
        if length and "/" in length:
            top, bottom = length.split("/")
            beats = float(top) / float(bottom) if float(bottom) else 1
        else:
            beats = float(length) if length else 1
        if beats <= 0:
            continue
        kind = "~" if name in "~_" else None if name in "-rRzZ" else note_to_midi(name)
        out.append([kind, max(Fraction(1, GRID), snap(beats))])
    return out


def _fit_bar(tokens, beats):
    """Make one bar add up to exactly `beats`."""
    total = sum(t[1] for t in tokens)
    if not tokens:
        return [[None, Fraction(beats)]]
    for scale in (Fraction(1, 2), Fraction(2), Fraction(1, 4), Fraction(4)):
        if total != beats and total * scale == beats:  # right rhythm, wrong unit
            return [[k, d * scale] for k, d in tokens]
    out, used = [], Fraction(0)
    for kind, length in tokens:
        length = min(length, beats - used)
        if length <= 0:
            break
        out.append([kind, length])
        used += length
    if used < beats:
        if out[-1][0] is not None and beats - used <= 1:
            out[-1][1] += beats - used
        else:
            out.append([None, beats - used])
    return out


def parse_lead(lead, bars, beats):
    """-> [(start beat, length, midi)] inside the section, one note at a time."""
    if not lead:
        return []
    if isinstance(lead, str) and "|" in lead:
        lead = [bar for bar in lead.strip().strip("|").split("|")]
    if isinstance(lead, (list, tuple)):
        stream = []
        for bar in list(lead)[:bars]:
            if isinstance(bar, (list, tuple)):
                bar = " ".join(str(t) for t in bar)
            stream += _fit_bar(_tokens(bar), beats)
    else:
        stream = _tokens(lead)
    notes, at, end = [], Fraction(0), Fraction(bars * beats)
    for kind, length in stream:
        if at >= end:
            break
        length = min(length, end - at)
        if kind == "~" and notes and notes[-1][0] + notes[-1][1] == at:
            start, held, pitch = notes[-1]
            notes[-1] = (start, held + length, pitch)
        elif isinstance(kind, int):
            notes.append((at, length, kind))
        at += length
    return notes


def lead_text(notes, bars, beats, key):
    """The reverse of parse_lead: one string per bar, '~' holds a note over a bar line."""
    lines = []
    for bar in range(bars):
        start, end = Fraction(bar * beats), Fraction((bar + 1) * beats)
        at, words = start, []
        for note_start, length, pitch in notes:
            low, high = max(note_start, start), min(note_start + length, end)
            if high <= low:
                continue
            if low > at:
                words.append(f"-:{_beats(low - at)}")
            words.append(f"{'~' if note_start < start else key.note_name(pitch)}:{_beats(high - low)}")
            at = high
        if at < end:
            words.append(f"-:{_beats(end - at)}")
        lines.append(" ".join(words))
    return lines


def _beats(value):
    value = Fraction(value)
    if (value * 32).denominator == 1:
        return f"{float(value):g}"
    return f"{value.numerator}/{value.denominator}"


# ---------- normalising ----------

def normalise(raw, seed=0):
    """Turn a decoded score into a complete, valid song. Raises ScoreError if it has no music."""
    if not isinstance(raw, dict):
        raise ScoreError("The score is not a JSON object.")
    for wrapper in ("song", "score", "plan"):
        if isinstance(raw.get(wrapper), dict) and "sections" in raw[wrapper]:
            raw = raw[wrapper]
    key = parse_key(raw.get("key")) or Key(9, "minor")
    beats = raw.get("beats", raw.get("time_signature", raw.get("meter", 4)))
    if isinstance(beats, str) and re.match(r"^\s*\d+\s*/\s*\d+", beats):
        top, bottom = (int(n) for n in re.findall(r"\d+", beats)[:2])
        beats = top * 4 / bottom if bottom else 4
    beats = int(_number(beats, 4, 2, 7))

    listed = raw.get("sections")
    if isinstance(listed, dict):
        listed = [{"name": name, **body} for name, body in listed.items() if isinstance(body, dict)]
    if not isinstance(listed, list):
        raise ScoreError("The score has no sections.")

    sections, implied_order = {}, []
    for index, body in enumerate(listed):
        if not isinstance(body, dict):
            continue
        name = section_name(body.get("name") or body.get("section"), f"part_{index + 1}")
        section = _normalise_section(body, key, beats)
        if section is None:
            # A bare repeat ("chorus" again, with no chords) means: play it again.
            if name in sections:
                implied_order.append({"section": name, "shift": _shift(body)})
            continue
        if name in sections and sections[name] != section:
            name = next(f"{name}_{n}" for n in range(2, 99) if f"{name}_{n}" not in sections)
        sections[name] = section
        implied_order.append({"section": name, "shift": _shift(body)})
    if not sections:
        raise ScoreError("The score has no sections with chords.")

    order = []
    for item in raw.get("order") if isinstance(raw.get("order"), list) else []:
        body = item if isinstance(item, dict) else {"section": item}
        name = section_name(body.get("section") or body.get("name"), "")
        if name not in sections:
            base = re.sub(r"_?\d+$", "", name)
            name = base if base in sections else ""
        if name:
            entry = {"section": name, "shift": _shift(body)}
            for part, allowed in (("drums", DRUMS), ("guitar", GUITAR), ("bass", BASS), ("keys", KEYS)):
                if part in body:
                    bars = len(sections[name]["chords"])
                    default = _compact(sections[name][part]) if isinstance(_compact(sections[name][part]), str) else allowed[1]
                    entry[part] = _per_bar(body[part], bars, lambda v, a=allowed, d=default: _choice(v, a, d))
            if "harmony" in body:
                entry["harmony"] = _number(body["harmony"], 0, 0, 1)
            order.append(entry)
    order = order or implied_order

    sounds_raw = raw.get("sounds") if isinstance(raw.get("sounds"), dict) else {}
    mix_raw = raw.get("mix") if isinstance(raw.get("mix"), dict) else {}
    return {
        "title": re.sub(r"\s+", " ", str(raw.get("title") or "Untitled")).strip()[:80],
        "genre": re.sub(r"\s+", " ", str(raw.get("genre") or "")).strip()[:40],
        "bpm": round(_number(raw.get("bpm", raw.get("tempo")), 120, MIN_BPM, MAX_BPM)),
        "key": str(key),
        "beats": beats,
        "swing": _number(raw.get("swing"), 0, 0, 1),
        "ending": _choice(raw.get("ending"), ENDINGS, "ring"),
        "sounds": {slot: pick(slot, sounds_raw.get("drums") if slot == "kit" and "kit" not in sounds_raw else sounds_raw.get(slot)) for slot in OWN},
        "mix": {b: _number(mix_raw.get(b), 1, 0.3, 2) for b in BUSES if b in mix_raw},
        "sections": sections,
        "order": order,
        "seed": int(seed) & 0x7FFFFFFF,
    }


def _shift(body):
    return int(_number(body.get("shift", 0), 0, -7, 7))


def _normalise_section(body, key, beats):
    chords = _chord_bars(body.get("chords"), key)
    if not chords:
        return None
    bars = int(_number(body.get("bars"), len(chords), 1, MAX_SECTION_BARS))
    if bars < len(chords) and len(chords) <= MAX_SECTION_BARS:
        bars = len(chords)
    chords = [chords[i % len(chords)] for i in range(bars)]

    def bar_list(name, default):
        value = body.get(name, default)
        found = value if isinstance(value, (list, tuple)) else [value]
        return sorted({int(b) % bars for b in found if isinstance(b, (int, float)) and not isinstance(b, bool)})

    def level(value):
        if isinstance(value, bool):
            return 0.2 if value else 0.0
        if isinstance(value, str) and not re.search(r"\d", value):
            return {"none": 0.0, "off": 0.0, "low": 0.1, "quiet": 0.1, "high": 0.35, "loud": 0.35}.get(value.lower(), 0.2)
        return _number(value, 0.0, 0, 1)

    lead = body.get("lead", body.get("melody"))
    role = _choice(body.get("lead_role", body.get("role", "sing")), ROLES, "sing")
    if isinstance(lead, str) and lead.strip().lower() in ROLES:
        role, lead = lead.strip().lower(), None
    notes = parse_lead(lead, bars, beats)
    drums = _per_bar(body.get("drums"), bars, lambda v: _choice(v, DRUMS, "rock"))
    fills = bar_list("fills", [])
    if "fills" not in body and body.get("fill", bars >= 4 and drums[-1] not in ("none", "build", "soft")):
        fills = [bars - 1]
    return {
        "chords": [" ".join(c.name(key) for c in bar) for bar in chords],
        "drums": drums,
        "guitar": _per_bar(body.get("guitar"), bars, lambda v: _choice(v, GUITAR, "none")),
        "bass": _per_bar(body.get("bass"), bars, lambda v: _choice(v, BASS, "8")),
        "keys": _per_bar(body.get("keys"), bars, lambda v: _choice(v, KEYS, "none")),
        "pad": _per_bar(body.get("pad"), bars, level),
        "arp": _per_bar(body.get("arp"), bars, level),
        "lead": lead_text(notes, bars, beats, key) if notes else [],
        "lead_role": role,
        "lead_level": _number(body.get("lead_level"), 1, 0.2, 1.5),
        "harmony": _number(body.get("harmony"), 0, 0, 1),
        "fills": fills,
        "crashes": bar_list("crashes", [0] if body.get("crash") else []),
        "riser": int(_number(body.get("riser", 0) if not isinstance(body.get("riser"), bool) else 2 * body["riser"], 0, 0, 4)),
    }


def section_bars(song, entry):
    return len(song["sections"][entry["section"]]["chords"])


def total_bars(song):
    return sum(section_bars(song, entry) for entry in song["order"])


def bar_seconds(song):
    return song["beats"] * 60 / song["bpm"]


def rekey(song, target):
    """Move a song that has no melodies yet to the key the user asked for."""
    old, new = parse_key(song["key"]), target
    if str(old) == str(new):
        return song
    for section in song["sections"].values():
        section["chords"] = [
            " ".join(rekey_chord(parse_chord(c), old, new).name(new) for c in bar.split())
            for bar in section["chords"]
        ]
        if section["lead"] and old.mode == new.mode:
            up = (new.tonic - old.tonic + 6) % 12 - 6
            bars = len(section["chords"])
            notes = [(s, d, p + up) for s, d, p in parse_lead(section["lead"], bars, song["beats"])]
            section["lead"] = lead_text(notes, bars, song["beats"], new)
    song["key"] = str(new)
    return song


def fit_length(song, seconds):
    """Repeat or drop whole sections until the song is close to `seconds`."""
    seconds = max(MIN_SECONDS, min(MAX_SECONDS, seconds or DEFAULT_SECONDS))
    ring = 2 if song["ending"] == "ring" else 0  # the last chord is held for two more bars
    target = max(4, round(seconds / bar_seconds(song)) - ring)
    limit = int(MAX_SECONDS / bar_seconds(song)) - ring
    order = song["order"]
    size = lambda entry: section_bars(song, entry)
    total = sum(size(e) for e in order)

    # Too long: drop whole middle sections, best fit first; keep the first and last.
    while len(order) > 2 and total > target:
        choices = [i for i in range(1, len(order) - 1)
                   if abs(total - size(order[i]) - target) < total - target]
        if not choices:
            break
        # Prefer dropping something that is played more than once.
        names = [e["section"] for e in order]
        i = min(choices, key=lambda i: (names.count(names[i]) == 1, abs(total - size(order[i]) - target), -i))
        total -= size(order.pop(i))

    # Too short: play the main sections again before the last one.
    middle = [dict(e) for e in order[1:-1]] or [dict(e) for e in order]
    pool = [e for e in middle if not re.search(r"intro|outro|ending", e["section"])] or middle
    helps = lambda e: abs(total + size(e) - target) < target - total and total + size(e) <= limit
    turn = 0
    while total < target and any(helps(e) for e in pool):
        entry = pool[turn % len(pool)]
        turn += 1
        if not helps(entry):
            continue
        order.insert(len(order) - 1 if len(order) > 1 else len(order), dict(entry))
        total += size(entry)

    # One oversized section can still break the limit: shorten it.
    ceiling = min(limit, max(4, round(target * 1.15)))
    while total > ceiling:
        names = [e["section"] for e in order]
        repeat = next((i for i in range(len(order) - 2, 0, -1) if names.count(names[i]) > 1), None)
        if repeat is not None and total - size(order[repeat]) >= target * .7:
            total -= size(order.pop(repeat))
            continue
        entry = max(order, key=size)
        bars = size(entry)
        keep = max(bars // 2, bars - (total - ceiling))
        if keep > 4:
            keep -= keep % 4  # phrases are four bars long
        keep = max(1, min(bars - 1, keep))
        _truncate(song, entry["section"], keep)
        total = sum(size(e) for e in order)
        if total > ceiling and all(size(e) == 1 for e in order):
            del order[ceiling:]
            total = len(order)
    used = {e["section"] for e in order}
    song["sections"] = {n: s for n, s in song["sections"].items() if n in used}
    return song


def _truncate(song, name, bars):
    section = song["sections"][name]
    for part in ("chords", "drums", "guitar", "bass", "keys", "pad", "arp", "lead"):
        section[part] = section[part][:bars]
    section["fills"] = [bars - 1] if section["fills"] else []
    section["crashes"] = [b for b in section["crashes"] if b < bars]
    section["riser"] = min(section["riser"], bars)
    for entry in song["order"]:
        if entry["section"] == name:
            for part in ("drums", "guitar", "bass", "keys"):
                if part in entry:
                    entry[part] = entry[part][:bars]


# ---------- melodies: ask for them, then check them ----------

def lead_sections(song):
    return [n for n, s in song["sections"].items() if s["lead_role"] != "none" and not s["lead"]]


def lead_request(song, style=""):
    """The second LLM request: exactly which bars need a melody, over which chords."""
    key, beats = parse_key(song["key"]), song["beats"]
    lines = [
        f"SONG: {song['title']}",
        f"STYLE: {re.sub(chr(10), ' ', style).strip()[:600]}",
        f"KEY: {key.label}. Scale notes: {' '.join(key.names[pc] for pc in sorted(key.scale, key=lambda p: (p - key.tonic) % 12))}",
        f"TEMPO: {song['bpm']} BPM. Every bar must add up to exactly {beats} beats.",
        "",
        "Write one string for every numbered bar below.",
    ]
    for name in lead_sections(song):
        section = song["sections"][name]
        lines += ["", f"[{name}] {len(section['chords'])} bars, part: {section['lead_role']}"]
        for i, bar in enumerate(section["chords"], 1):
            shown = ", ".join(
                f"{c} ({' '.join(key.names[pc] for pc in parse_chord(c).pitch_classes)})" for c in bar.split())
            lines.append(f"{i}: {shown}")
    names = ", ".join(f'"{n}": [{len(song["sections"][n]["chords"])} strings]' for n in lead_sections(song))
    lines += ["", f"Return JSON only: {{{names}}}"]
    return "\n".join(lines)


def chord_segments(section, beats):
    """[(start beat, length, Chord)] for a section, with repeats merged inside each bar."""
    out = []
    for i, bar in enumerate(section["chords"]):
        names = bar.split()
        step = Fraction(beats, len(names))
        for k, name in enumerate(names):
            start = i * beats + k * step
            if k and names[k - 1] == name:
                begun, length, chord = out[-1]
                out[-1] = (begun, length + step, chord)
            else:
                out.append((start, step, parse_chord(name)))
    return out


def _chord_at(segments, beat):
    return next((c for s, d, c in reversed(segments) if s <= beat), segments[0][2])


def _nearest(pitch, classes):
    return min(range(pitch - 6, pitch + 7), key=lambda p: (p % 12 not in classes, abs(p - pitch), p))


def tidy_lead(notes, section, key, beats):
    """Fix the mistakes a small model makes: wrong octave, wild leaps, held wrong notes."""
    segments = chord_segments(section, beats)
    out, previous = [], None
    for start, length, pitch in notes:
        while pitch < 57:
            pitch += 12
        while pitch > 91:
            pitch -= 12
        if previous is not None:
            while pitch - previous > 14 and pitch - 12 >= 57:
                pitch -= 12
            while previous - pitch > 14 and pitch + 12 <= 91:
                pitch += 12
        chord = _chord_at(segments, start)
        tones = set(chord.pitch_classes)
        # Quick chromatic notes are fine as passing notes; held ones sound like mistakes.
        if length >= Fraction(1, 2) and pitch % 12 not in tones and pitch % 12 not in key.scale:
            pitch = _nearest(pitch, tones)
        # A long note a semitone above a chord tone grates.
        if length >= 2 and pitch % 12 not in tones and (pitch - 1) % 12 in tones:
            pitch -= 1
        out.append((start, length, pitch))
        previous = pitch
    return out


RHYTHMS = {
    "sing": ((1.5, 0.5, 1, 1), (1, 1, 2), (0.5, 0.5, 1, 1.5, 0.5), (3, -1)),
    "riff": ((0.5,) * 8, (0.75, 0.75, 0.5, 0.5, 0.5, 0.5, 0.5), (0.5, 0.5, 1, 0.5, 0.5, 1)),
    "solo": ((0.25,) * 16, (0.25,) * 8 + (0.5,) * 4, (0.5, 0.25, 0.25) * 4),
}


def fallback_lead(section, key, beats, rng):
    """A plain, always-valid melody, for sections the LLM left out or garbled."""
    segments = chord_segments(section, beats)
    rhythms = RHYTHMS.get(section["lead_role"], RHYTHMS["sing"])
    motif = [rng.choice(rhythms), rng.choice(rhythms)]
    contour = [rng.choice((-2, -1, 1, 1, 2)) for _ in range(16)]
    notes, pitch = [], 74
    for bar in range(len(section["chords"])):
        last = bar % 4 == 3
        rhythm = rhythms[-1] if last and section["lead_role"] == "sing" else motif[bar % 2]
        at, end = Fraction(bar * beats), Fraction((bar + 1) * beats)
        for i, value in enumerate(rhythm):
            length = min(snap(abs(value)), end - at)
            if length <= 0:
                break
            if value > 0:
                if at.denominator == 1:
                    pitch = _nearest(pitch + contour[(bar * 3 + i) % 16], set(_chord_at(segments, at).pitch_classes))
                else:
                    pitch = key.step(pitch, contour[i % 16])
                pitch = pitch - 12 if pitch > 86 else pitch + 12 if pitch < 67 else pitch
                notes.append((at, length, pitch))
            at += length
        if at < end and notes:
            start, length, held = notes[-1]
            if start + length == at:
                notes[-1] = (start, length + (end - at), held)
    return notes


def merge_leads(song, raw, seed=0):
    """Put the LLM's melodies into the song. Returns (song, names that needed a fallback)."""
    key, beats, filled = parse_key(song["key"]), song["beats"], []
    if isinstance(raw, dict) and isinstance(raw.get("leads"), dict):
        raw = raw["leads"]
    found = {}
    for name, value in (raw or {}).items():
        if isinstance(value, dict):
            value = value.get("lead") or value.get("bars")
        found[section_name(name, "")] = value
    for name in lead_sections(song):
        section = song["sections"][name]
        bars = len(section["chords"])
        lead = found.get(name)
        if isinstance(lead, list) and 0 < len(lead) < bars and len(lead) >= 2:
            lead = [lead[i % len(lead)] for i in range(bars)]  # a short phrase repeats
        notes = parse_lead(lead, bars, beats)
        if len(notes) < max(2, bars // 2):
            notes = fallback_lead(section, key, beats, random.Random(f"{seed}:{name}"))
            filled.append(name)
        section["lead"] = lead_text(tidy_lead(notes, section, key, beats), bars, beats, key)
    return song, filled


# ---------- playing order ----------

def timeline(song):
    """Each section as it is played: [(start bar, name, shift, section with overrides)]."""
    out, bar = [], 0
    for entry in song["order"]:
        section = dict(song["sections"][entry["section"]])
        section.update({k: v for k, v in entry.items() if k not in ("section", "shift")})
        out.append((bar, entry["section"], entry.get("shift", 0), section))
        bar += len(section["chords"])
    return out


def to_json(song):
    """Compact JSON. Reading it back with `normalise` gives the same song."""
    slim = dict(song)
    slim["sections"] = {
        name: {k: (_compact(v) if k in ("drums", "guitar", "bass", "keys", "pad", "arp") else v)
               for k, v in section.items()}
        for name, section in song["sections"].items()
    }
    slim["order"] = [
        {k: (_compact(v) if isinstance(v, list) else v) for k, v in entry.items()} for entry in song["order"]
    ]
    return json.dumps(slim, ensure_ascii=False, separators=(",", ":"))
