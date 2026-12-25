"""Write a Standard MIDI File from the notes the arranger played."""

import struct

TICKS = 480
# part -> (channel, General MIDI program)
PARTS = {
    "lead": (0, 81), "harmony": (1, 81), "guitar": (2, 30), "bass": (3, 33),
    "keys": (4, 4), "pad": (5, 90), "arp": (6, 11), "drums": (9, 0),
}


def _vlq(value):
    out = [value & 0x7F]
    value >>= 7
    while value:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    return bytes(reversed(out))


def _track(events):
    data = bytearray()
    last = 0
    for tick, _order, message in sorted(events, key=lambda e: (e[0], e[1])):
        data += _vlq(tick - last) + message
        last = tick
    data += b"\x00\xff\x2f\x00"
    return b"MTrk" + struct.pack(">I", len(data)) + bytes(data)


def _text(kind, value):
    raw = value.encode("utf-8")
    return b"\xff" + bytes([kind]) + _vlq(len(raw)) + raw


def write_midi(notes, bpm, beats_per_bar=4, title="Score Synth"):
    """notes: iterable of (part, start_beat, beats, midi, velocity 0-1)."""
    tempo = round(60_000_000 / bpm)
    tracks = [_track([
        (0, 0, _text(3, title)),
        (0, 1, b"\xff\x51\x03" + tempo.to_bytes(3, "big")),
        (0, 2, bytes([0xFF, 0x58, 4, int(beats_per_bar), 2, 24, 8])),
    ])]
    by_part = {}
    for part, start, beats, pitch, velocity in notes:
        by_part.setdefault(part, []).append((start, beats, pitch, velocity))
    for part, (channel, program) in PARTS.items():
        if part not in by_part:
            continue
        events = [(0, 0, _text(3, part)), (0, 1, bytes([0xC0 | channel, program]))]
        for start, beats, pitch, velocity in by_part[part]:
            on = max(0, round(start * TICKS))
            off = max(on + 1, round((start + beats) * TICKS))
            pitch = max(0, min(127, int(pitch)))
            level = max(1, min(127, round(velocity * 127)))
            # Note-offs sort first so a repeated note restarts cleanly.
            events.append((off, 2, bytes([0x80 | channel, pitch, 0])))
            events.append((on, 3, bytes([0x90 | channel, pitch, level])))
        tracks.append(_track(events))
    return b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks), TICKS) + b"".join(tracks)
