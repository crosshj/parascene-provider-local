"""ID3v2.3 tags: cover art, song facts and chapters."""

import struct


def _text(value):
    return b"\x01" + str(value).encode("utf-16") + b"\x00\x00"


def _frame(name, body):
    return name.encode("ascii") + struct.pack(">IH", len(body), 0) + body


def _syncsafe(n):
    return bytes([(n >> 21) & 0x7F, (n >> 14) & 0x7F, (n >> 7) & 0x7F, n & 0x7F])


def strip_id3(data):
    """Remove a leading ID3v2 tag, so there is only ever one."""
    while data[:3] == b"ID3" and len(data) > 10:
        size = (data[6] << 21) | (data[7] << 14) | (data[8] << 7) | data[9]
        data = data[10 + size + (10 if data[5] & 0x10 else 0):]
    return data


def build_id3(title="", artist="", album="", genre="", year="", bpm=None, key="", lyrics="", comment="",
              cover=None, custom=None, chapters=None):
    """cover: JPEG bytes. custom: {name: text}. chapters: [(start s, end s, title)]."""
    frames = []
    for name, value in (("TIT2", title), ("TPE1", artist), ("TALB", album), ("TCON", genre), ("TYER", year),
                        ("TBPM", str(round(bpm)) if bpm else ""), ("TKEY", key[:3])):
        if value:
            frames.append(_frame(name, _text(value)))
    for name, value in (("USLT", lyrics), ("COMM", comment)):
        if value:
            frames.append(_frame(name, b"\x01eng" + "".encode("utf-16") + b"\x00\x00" + _text(value)[1:-2]))
    if cover:
        frames.append(_frame("APIC", b"\x00image/jpeg\x00\x03\x00" + cover))
    for name, value in (custom or {}).items():
        if value:
            frames.append(_frame("TXXX", _text(name) + str(value).encode("utf-16")))
    if chapters:
        ids = [f"ch{i}".encode() for i in range(len(chapters))]
        frames.append(_frame("CTOC", b"toc\x00\x03" + bytes([len(ids)]) + b"".join(i + b"\x00" for i in ids)))
        for i, (start, end, name) in zip(ids, chapters):
            times = struct.pack(">IIII", round(start * 1000), round(end * 1000), 0xFFFFFFFF, 0xFFFFFFFF)
            frames.append(_frame("CHAP", i + b"\x00" + times + _frame("TIT2", _text(name))))
    body = b"".join(frames)
    return b"ID3\x03\x00\x00" + _syncsafe(len(body)) + body if body else b""


def tag_mp3(data, **tags):
    return build_id3(**tags) + strip_id3(data)
