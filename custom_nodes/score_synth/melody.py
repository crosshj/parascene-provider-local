"""Melodies: code writes the rhythm and shape of every phrase, the language model picks the notes.

A small model asked for whole melodies copies one rhythm into every bar, and repeats the same
notes whenever a chord comes back. So each bar's rhythm is decided here, and the model is asked
for exactly that many notes. `merge_leads` then checks them.
"""

import random
import re
from fractions import Fraction

from .instruments import SAMPLED
from .score import _tokens, chord_segments, lead_text, section_name
from .theory import parse_chord, parse_key

# Rhythms in beats; negative = rest. Half-bar cells, then whole bars of 4/4.
SUNG = ((2,), (1.5, .5), (1, 1), (.5, .5, 1), (1, .5, .5), (.5, 1, .5), (-.5, .5, 1), (.5, 1.5), (-.5, .5, .5, .5))
SUNG_BARS = ((1.5, 1.5, 1), (3, .5, .5), (-1, .5, .5, 1, 1), (.5, .5, .5, 1.5, 1), (.5, 1, 1, 1.5), (2, 1.5, .5), (-.5, 1, .5, 2))
SLOW = ((1.5, .25, .25), (.75, .25, 1), (1, .75, .25))  # extra detail when there is time for it
RIFF = ((.5,) * 4, (.75, .75, .5), (.5, .25, .25, .5, .5), (-.5, .5, .5, .5), (.5, 1, .5), (.25, .25, .5, 1), (1, .5, .5))
SPARSE_BARS = ((4,), (-1, 3), (-2, 2), (3, -1), (2.5, 1.5), (-1.5, 2.5), (1, 3))  # wide open songs
SOLO = ((.25,) * 8, (.5, .25, .25, .5, .25, .25), (.25, .25, .5, .25, .25, .5), (1, .25, .25, .25, .25), (1.5, .25, .25), (.5,) * 4)

# Lowest and highest note by kind of section, so sections contrast. The chorus sits on top.
RANGES = (("pre", 69, 81), ("chorus", 73, 86), ("hook", 73, 86), ("drop", 73, 86), ("solo", 69, 88), ("bridge", 64, 78), ("verse", 66, 78))
LOWEST, HIGHEST = 55, 91


def lead_sections(song):
    return [n for n, s in song["sections"].items() if s["lead_role"] != "none" and not s["lead"]]


def note_range(name, role, song=None):
    low, high = next(((low, high) for word, low, high in RANGES if word in name), (69, 88) if role == "solo" else (67, 81))
    if song and song.get("character") and not song.get("fit_octave"):  # these melodies are played where they are written
        lead = song["sounds"]["lead"]
        move = (12 * SAMPLED[lead][3] if lead in SAMPLED else 0) - round(9 * trait(song, "dark"))
        low, high = low + move, high + move
    return low, high


def trait(song, name):
    return song.get("character", {}).get(name, 0)


def sparse(song):
    return trait(song, "space") >= .75 and trait(song, "grit") < .5 and song["beats"] == 4


# ---------- rhythm ----------

def _bar(rng, role, beats, bpm, wide=False):
    if wide and role == "sing" and rng.random() < .75:
        return rng.choice(SPARSE_BARS)
    cells = {"riff": RIFF, "solo": SOLO if bpm < 150 else RIFF + SOLO[3:]}.get(role) or SUNG + (SLOW if bpm < 85 else ())
    if role == "sing" and beats == 4 and rng.random() < .45:
        return rng.choice(SUNG_BARS)
    out = []
    for _ in range(beats // 2):
        out += rng.choice(cells)
    if beats % 2:
        out += rng.choice(((1,), (.5, .5)))
    return tuple(out)


def _ending(rng, role, beats, closing):
    """The last bar of a phrase: a held note, then room to breathe or a run into the next bar."""
    if closing:
        return rng.choice(((beats - 1, -1), (1, beats - 1)) if beats > 2 else ((beats,),))
    if role != "sing":
        return (.5, .5, beats - 1) if beats > 2 else (.5, .5, 1)
    return rng.choice(((beats - 1, .5, .5), (.5, .5, beats - 2, -1)) if beats > 2 else ((1, 1),))


def plan_rhythms(song):
    """{section: one rhythm per bar}. The same song and seed always give the same plan."""
    rng, used, out = random.Random(f"rhythm:{song['seed']}"), set(), {}

    def fresh(role):
        for _ in range(30):
            bar = _bar(rng, role, song["beats"], song["bpm"], sparse(song))
            if bar not in used and any(v > 0 for v in bar):
                break
        used.add(bar)
        return bar

    for name in lead_sections(song):
        section = song["sections"][name]
        role, count = section["lead_role"], len(section["chords"])
        bars = []
        while len(bars) < count:  # a b a' ending, then a b c ending
            a, b, c = (fresh(role) for _ in range(3))
            bars += [a, b, a, _ending(rng, role, song["beats"], False), a, b, c, _ending(rng, role, song["beats"], True)]
        out[name] = bars[:count]
        if count >= 2:
            out[name][-1] = _ending(rng, role, song["beats"], True)
    return out


# ---------- asking ----------

def mood_lines(song):
    lines = [f"MOOD: {song['mood']}"] if song.get("mood") else []
    if trait(song, "dark") >= .6:
        lines.append("This song is dark. Do not write a cheerful tune. Lean on the b2, b3, b5 and b6 of the key, let notes rub a semitone "
                     "against the chord, fall more than you climb, and end phrases unresolved.")
    if sparse(song):
        lines.append("Leave the notes room. Each one should feel chosen.")
    return lines


def lead_request(song, style=""):
    """The second LLM request: how many notes each bar needs, over which chords."""
    key, rhythms = parse_key(song["key"]), plan_rhythms(song)
    lines = [
        f"SONG: {song['title']}",
        f"STYLE: {re.sub(chr(10), ' ', style).strip()[:600]}",
        f"KEY: {key.label}. Scale notes: {' '.join(key.names[pc] for pc in sorted(key.scale, key=lambda p: (p - key.tonic) % 12))}",
        f"TEMPO: {song['bpm']} BPM",
        *mood_lines(song),
        "",
        "Write one string for every numbered bar below, with exactly the number of notes it asks for.",
        "The numbers in brackets are the lengths of those notes in beats. Do not write lengths yourself.",
    ]
    for name, bars in rhythms.items():
        section = song["sections"][name]
        low, high = note_range(name, section["lead_role"], song)
        lines += ["", f"[{name}] {len(bars)} bars, part: {section['lead_role']}, between {key.note_name(low)} and {key.note_name(high)}"]
        for i, (chords, rhythm) in enumerate(zip(section["chords"], bars), 1):
            shown = ", ".join(
                f"{c} ({' '.join(key.names[pc] for pc in parse_chord(c).pitch_classes)})" for c in chords.split())
            lengths = [f"{v:g}" for v in rhythm if v > 0]
            lines.append(f"{i}: {shown}: {len(lengths)} note{'s' if len(lengths) > 1 else ''} [{' '.join(lengths)}]")
    names = ", ".join(f'"{n}": [{len(bars)} strings]' for n, bars in rhythms.items())
    lines += ["", f"Return JSON only: {{{names}}}"]
    return "\n".join(lines)


# ---------- checking ----------

def _nearest(pitch, classes):
    return min(range(pitch - 6, pitch + 7), key=lambda p: (p % 12 not in classes, abs(p - pitch), p))


def _chord_at(segments, beat):
    return next((c for s, d, c in reversed(segments) if s <= beat), segments[0][2])


def _fit_count(pitches, count, key):
    """Exactly `count` notes: drop from the middle, or fill the widest gaps with scale notes."""
    pitches = list(pitches)
    if len(pitches) > count:
        if count == 1:
            return pitches[:1]
        return [pitches[round(i * (len(pitches) - 1) / (count - 1))] for i in range(count)]
    while len(pitches) < count:
        if len(pitches) == 1:
            pitches.append(key.step(pitches[0], 1))
            continue
        i = max(range(len(pitches) - 1), key=lambda i: abs(pitches[i + 1] - pitches[i]))
        a, b = pitches[i], pitches[i + 1]
        pitches.insert(i + 1, _nearest((a + b) // 2, key.scale) if abs(a - b) > 2 else key.step(a, 1 if i % 2 else -1))
    return pitches


def _invent(count, bar, contour, previous, key):
    """Notes for a bar the model left out: steps that follow the section's contour."""
    out, pitch = [], previous
    for i in range(count):
        pitch = key.step(pitch, contour[(bar * 3 + i) % len(contour)])
        out.append(pitch)
    return out


def _settle(pitches, starts, lengths, segments, key, low, high, previous, tense=False):
    """Keep the notes in range, singable and in tune with the chord."""
    out = []
    for pitch, start, length in zip(pitches, starts, lengths):
        while pitch < low - 2:
            pitch += 12
        while pitch > high + 2:
            pitch -= 12
        if previous is not None:  # no wild leaps
            if pitch - previous > 9 and pitch - 12 >= low - 2:
                pitch -= 12
            elif previous - pitch > 9 and pitch + 12 <= high + 2:
                pitch += 12
        tones = set(_chord_at(segments, start).pitch_classes)
        beat = start.denominator == 1 and length >= 1
        first = start == starts[0]
        if tense and pitch % 12 in key.scale and start != 0:
            pass  # dark songs may lean on a wrong note
        elif pitch % 12 not in tones:
            if (first and length >= 1) or length >= 2:
                pitch = _nearest(pitch, tones)  # the notes you hear most belong to the chord
            elif pitch % 12 not in key.scale and length >= Fraction(1, 2):
                pitch = _nearest(pitch, tones)
            elif beat and (pitch - 1) % 12 in tones:
                pitch -= 1  # a held note a semitone above a chord tone grates
        out.append(pitch)
        previous = pitch
    return out


def _varied(pitches, attempt, key):
    """The same bar with a different answer: keep the first note, bend the rest."""
    move = (2, -2, 1, -1, 3, -3)[attempt % 6]
    return [p if i == 0 and len(pitches) > 1 else key.step(p, move if i >= len(pitches) / 2 else move // abs(move))
            for i, p in enumerate(pitches)]


def merge_leads(song, raw, seed=0):
    """Put the LLM's notes into the planned rhythms. Returns (song, names that needed a fallback)."""
    key, beats, filled, seen = parse_key(song["key"]), song["beats"], [], set()
    if isinstance(raw, dict) and isinstance(raw.get("leads"), dict):
        raw = raw["leads"]
    found = {}
    for name, value in (raw or {}).items():
        if isinstance(value, dict):
            value = value.get("lead") or value.get("bars") or value.get("notes")
        if isinstance(value, str):
            value = value.strip().strip("|").split("|")
        found[section_name(name, "")] = value if isinstance(value, list) else []
    for name, rhythms in plan_rhythms(song).items():
        section = song["sections"][name]
        segments = chord_segments(section, beats)
        rng = random.Random(f"{seed}:{name}")
        contour = [rng.choice((-2, -1, -1, 1, 1, 2)) for _ in range(16)]
        low, high = note_range(name, section["lead_role"], song)
        given = [[kind for kind, _length in _tokens(" ".join(map(str, bar)) if isinstance(bar, list) else bar)
                  if isinstance(kind, int)] for bar in found.get(name, [])]
        if sum(map(bool, given)) < min(2, len(rhythms)):
            filled.append(name)
            given = []
        elif len(given) < len(rhythms):  # it stopped early: start its bars again, varied below
            given = [given[i % len(given)] for i in range(len(rhythms))]
        notes, previous, before = [], None, []
        for bar, rhythm in enumerate(rhythms):
            at, starts, lengths = Fraction(bar * beats), [], []
            for value in rhythm:
                if value > 0:
                    starts.append(at)
                    lengths.append(Fraction(value))
                at += Fraction(abs(value))
            pitches = given[bar] if bar < len(given) else []
            pitches = _fit_count(pitches, len(starts), key) if pitches else \
                _invent(len(starts), bar, contour, previous or (low + high) // 2, key)
            settle = lambda p: _settle(p, starts, lengths, segments, key, low, high, previous, trait(song, "dark") >= .6)
            pitches = settle(pitches)
            echo = bar % 8 in (4, 5) and pitches == before[bar - 4]  # bars 5-6 may repeat bars 1-2
            plain = pitches
            for attempt in range(6):
                if echo or len(pitches) < 2 or tuple(pitches) not in seen:
                    break
                pitches = settle(_varied(plain, attempt, key))
            seen.add(tuple(pitches))
            before.append(pitches)
            notes += zip(starts, lengths, pitches)
            previous = pitches[-1]
        section["lead"] = lead_text(notes, len(rhythms), beats, key)
    return song, filled
