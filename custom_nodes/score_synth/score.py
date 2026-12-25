"""The song format: read it from messy LLM text, repair it, fit it to a length.

A song is plain data:

  title, genre, bpm, key, beats (per bar), swing 0-1, ending
  sounds   {"lead", "harmony", "arp", "bass", "keys", "pad", "guitar", "kit"}: names from instruments.py
  feel     how human the playing is: auto (from the kit), tight, natural or loose
  mix      {part or guitar tone: multiplier}
  sections {name: {chords, drums, guitar, bass, keys, pad, arp, lead, ...}}
  order    [{"section": name, "shift": semitones}, ...]

Optional, for songs with an edge (see character.py):

  character {"dark", "grit", "space", "unstable"}: 0-1 each. With it, melodies stay in the octave they are written in
  pedals    {part or guitar tone: ["fuzz", "wah", "phaser", "chorus", "flanger", "tremolo", "delay", "reverb"]}
  pick      choices from menu.py, here and in sections, that `menu.cook` turns into the parts below
  mood      one sentence for whoever writes the melodies
  sections  energy 0-10, riff {guitar tone: [one string per bar]}, bass_line [one string per bar], tempo (multiplies bpm),
            beat [one {drum: steps} per bar, repeating], comp {"keys" or "guitar": [steps per bar, repeating]},
            level (dB), gestures [{"kind", "bar", "beat", "beats", "note", "gain"}]

`chords` has one string per bar; "C G" splits the bar evenly. Each part is one
value for the section, or a list with one value per bar.
"""

import json
import random
import re
from fractions import Fraction

from .character import DRUMS as DRUM_NAMES
from .character import GESTURES, PEDALS, TONES, TRAITS, parse_riff, shift_riff
from .feel import FEELS
from .menu import SECTION_FIELDS, SONG_FIELDS, picks
from .instruments import OWN, pick
from .theory import NOTE_RE, Key, diatonic_chord, note_to_midi, parse_chord, parse_key, rekey_chord

MIN_BPM, MAX_BPM = 50, 220
MIN_SECONDS, MAX_SECONDS, DEFAULT_SECONDS = 15, 300, 150
FULL_SONG = 120, 210  # seconds, when the user sets no length
MAX_SECTION_BARS = 32
GRID = 24  # smallest time step: 1/24 beat, which fits 32nds and triplets

DRUMS = ("none", "half", "rock", "drive", "blast", "four", "boombap", "trap", "break", "soft", "build",
         "hammer", "double", "slam", "doom", "tribal", "machine")
GUITAR = ("none", "sustain", "chug", "gallop", "strum", "pick")
BASS = ("none", "long", "8", "root5", "octave", "walk", "riff")
KEYS = ("none", "block", "offbeat", "stabs", "ballad")
ENDINGS = ("ring", "hold", "stop", "fade", "decay")  # ring climbs out in bells, hold is a plain last chord, decay dies away
HELD = ("ring", "hold")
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
        "feel": _choice(raw.get("feel", "auto"), FEELS, "auto"),
        "ending": _choice(raw.get("ending"), ENDINGS, "hold"),
        "sounds": {slot: pick(slot, sounds_raw.get("drums") if slot == "kit" and "kit" not in sounds_raw else sounds_raw.get(slot)) for slot in OWN},
        "mix": {b: _number(mix_raw.get(b), 1, 0.3, 2) for b in (*BUSES, *(t for t in TONES if t not in BUSES)) if b in mix_raw},
        "sections": sections,
        "order": order,
        "seed": int(seed) & 0x7FFFFFFF,
        **_character(raw.get("character")),
        **_pedals(raw.get("pedals")),
        **({"pick": chosen} if (chosen := picks(raw["pick"] if isinstance(raw.get("pick"), dict) else {} if "seed" in raw else raw, SONG_FIELDS)) else {}),
        **({"mood": mood} if (mood := re.sub(r"\s+", " ", str(raw.get("mood") or raw.get("feeling") or "")).strip()[:240]) else {}),
        **({"fit_octave": True} if raw.get("fit_octave") is True else {}),
    }


def _pedals(raw):
    boards = {}
    for part, wanted in raw.items() if isinstance(raw, dict) else ():
        wanted = re.findall(r"[a-z]+", wanted.lower()) if isinstance(wanted, str) else wanted if isinstance(wanted, list) else []
        if part in (*BUSES, *TONES) and any(p in wanted for p in PEDALS):
            boards[part] = [p for p in PEDALS if p in wanted]
    return {"pedals": boards} if boards else {}


def _character(raw):
    if not isinstance(raw, dict):
        return {}
    raw = {"unstable": raw.get("worn", 0), **raw}
    return {"character": {trait: _number(raw.get(trait), 0, 0, 1) for trait in TRAITS}}


def _shift(body):
    return int(_number(body.get("shift", 0), 0, -7, 7))


def _extras(body, bars, beats):
    """The optional parts of a section. Only what was asked for is kept."""
    out = {}
    finished = "lead_level" in body  # one of our own sections, read back
    chosen = picks(body.get("pick") if isinstance(body.get("pick"), dict) else {} if finished else body, SECTION_FIELDS)
    if chosen:
        out["pick"] = chosen
    if body.get("energy") is not None:
        out["energy"] = _number(body["energy"], 6, 0, 10)

    def lines(value):
        found = [str(bar) for bar in ([value] if isinstance(value, str) else value if isinstance(value, (list, tuple)) else [])]
        return [found[i % len(found)] for i in range(bars)] if parse_riff(found, beats) else None

    riff = body.get("riff")
    riff = riff if isinstance(riff, dict) else {"crunch": riff} if riff else {}
    riff = {tone: lines(value) for tone, value in riff.items() if tone in TONES}
    riff = {tone: value for tone, value in riff.items() if value}
    if riff:
        out["riff"] = riff
    if lines(body.get("bass_line")):
        out["bass_line"] = lines(body["bass_line"])
    steps = lambda value: re.sub(r"[^1-9rt\-]", ".", re.sub(r"\s", "", str(value)).replace("x", "8"))[:beats * 4]
    grids = body.get("beat")
    grids = [{name: steps(line) for name, line in grid.items() if name in DRUM_NAMES}
             for grid in ([grids] if isinstance(grids, dict) else grids if isinstance(grids, list) else []) if isinstance(grid, dict)]
    if any(grids):
        out["beat"] = grids
    comp = body.get("comp") if isinstance(body.get("comp"), dict) else {}
    comp = {part: [steps(line) for line in ([lines_] if isinstance(lines_, str) else lines_)]
            for part, lines_ in comp.items() if part in ("keys", "guitar") and lines_ and isinstance(lines_, (str, list))}
    if comp:
        out["comp"] = comp
    if "tempo" in body:
        out["tempo"] = _number(body["tempo"], 1, .3, 2)
    if "level" in body:
        out["level"] = _number(body["level"], 0, -24, 3)
    gestures = []
    for g in body.get("gestures") if isinstance(body.get("gestures"), list) else []:
        if isinstance(g, str):  # just a name: it goes where it usually belongs
            kind = next((k for k in GESTURES if k in g.lower()), None)
            whole = {"wind": bars * beats, "drone": bars * beats, "crackle": bars * beats}
            last = {"reverse": (0, beats), "feedback": (0, beats * 1.5), "scrape": (beats - 1.5, 1), "stop": (beats - 1, 1)}
            g = {"kind": kind, "beats": whole.get(kind, beats), **({"bar": bars - 1, "beat": last[kind][0], "beats": last[kind][1]} if kind in last else {})}
        if isinstance(g, dict) and g.get("kind") in GESTURES:
            gestures.append({
                "kind": g["kind"], "bar": int(_number(g.get("bar"), 0, 0, bars - 1)), "beat": _number(g.get("beat"), 0, 0, beats),
                "beats": _number(g.get("beats"), beats, .25, bars * beats + 16), "gain": _number(g.get("gain"), 1, 0, 2),
                **({"note": g["note"]} if note_to_midi(g.get("note")) is not None else {}),
            })
    if gestures:
        out["gestures"] = gestures
    return out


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
        **_extras(body, bars, beats),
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
        up = (new.tonic - old.tonic + 6) % 12 - 6
        if "riff" in section:
            section["riff"] = {tone: shift_riff(bars, up, new) for tone, bars in section["riff"].items()}
        if "bass_line" in section:
            section["bass_line"] = shift_riff(section["bass_line"], up, new)
    song["key"] = str(new)
    return song


def settle_key(song):
    """Trust the chords over the stated key: small models name one key and write in another."""
    stated = parse_key(song["key"])
    chords = [parse_chord(c) for e in song["order"] for bar in song["sections"][e["section"]]["chords"] for c in bar.split()]
    fit = lambda key: sum(pc in key.scale for c in chords for pc in c.pitch_classes[:3]) / sum(len(c.pitch_classes[:3]) for c in chords)

    def score(key):
        home = sum(c.root == key.tonic and c.minor_third == key.minorish for c in chords) / len(chords)
        ends = sum(c.root == key.tonic and c.minor_third == key.minorish for c in (chords[0], chords[-1]))
        return fit(key) + .1 * home + .03 * ends + .06 * (key.tonic == stated.tonic)

    best = max((Key(tonic, mode) for tonic in range(12) for mode in ("major", "minor")), key=score)
    if fit(best) - fit(stated) < .08:
        return song
    for section in song["sections"].values():
        section["chords"] = [" ".join(parse_chord(c).name(best) for c in bar.split()) for bar in section["chords"]]
    song["key"] = str(best)
    return song


def lengthen(song):
    """Play a four-bar sung section's chords twice, so its melody has room to develop."""
    for section in song["sections"].values():
        if len(section["chords"]) == 4 and section["lead_role"] != "none" and not section["lead"]:
            for part in ("chords", "drums", "guitar", "bass", "keys", "pad", "arp"):
                section[part] = section[part] * 2
            if "riff" in section:
                section["riff"] = {tone: bars * 2 for tone, bars in section["riff"].items()}
            if "bass_line" in section:
                section["bass_line"] = section["bass_line"] * 2
            if section["drums"][3] == "build":  # only the second time leads into the next section
                section["drums"][3] = section["drums"][2]
            section["fills"] = [b + 4 for b in section["fills"]]
    for entry in song["order"]:
        for part in ("drums", "guitar", "bass", "keys"):
            if part in entry and len(entry[part]) == 4 and len(song["sections"][entry["section"]]["chords"]) == 8:
                entry[part] = entry[part] * 2
    return song


def natural_length(song):
    """The plan's own length, kept within what a full song usually runs."""
    ring = 2 if song["ending"] in HELD else 0
    return max(FULL_SONG[0], min(FULL_SONG[1], (total_bars(song) + ring) * bar_seconds(song)))


def _worth(name, names):
    """How much a song loses when this entry is dropped."""
    if names.count(name) > 1:
        return 0
    base = re.sub(r"_?\d+$", "", name)
    return 3 if base in ("chorus", "hook", "drop", "refrain", "final_chorus") else 2 if base in ("verse", "main", "theme") else 1


def fit_length(song, seconds):
    """Repeat or drop whole sections until the song is close to `seconds`."""
    seconds = max(MIN_SECONDS, min(MAX_SECONDS, seconds or DEFAULT_SECONDS))
    ring = 2 if song["ending"] in HELD else 0  # the last chord is held for two more bars
    target = max(4, round(seconds / bar_seconds(song)) - ring)
    limit = int(MAX_SECONDS / bar_seconds(song)) - ring
    order = song["order"]
    size = lambda entry: section_bars(song, entry)
    if sum(len(s["chords"]) for s in song["sections"].values()) > target:  # make room by trimming the edges first
        for name, section in song["sections"].items():
            if re.search(r"intro|outro|ending", name) and len(section["chords"]) > 4:
                _truncate(song, name, 4)
    total = sum(size(e) for e in order)

    # Too long: drop whole middle sections, best fit first; keep the first and last.
    while len(order) > 2 and total > target:
        choices = [i for i in range(1, len(order) - 1)
                   if abs(total - size(order[i]) - target) < total - target]
        if not choices:
            break
        # Drop repeats first, then bridges and the like. The verse and the chorus are the song.
        names = [e["section"] for e in order]
        i = min(choices, key=lambda i: (_worth(names[i], names), abs(total - size(order[i]) - target), -i))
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
    if "riff" in section:
        section["riff"] = {tone: lines[:bars] for tone, lines in section["riff"].items()}
    if "bass_line" in section:
        section["bass_line"] = section["bass_line"][:bars]
    if "gestures" in section:
        section["gestures"] = [g for g in section["gestures"] if g["bar"] < bars]
    for entry in song["order"]:
        if entry["section"] == name:
            for part in ("drums", "guitar", "bass", "keys"):
                if part in entry:
                    entry[part] = entry[part][:bars]


# ---------- chords in time ----------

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
