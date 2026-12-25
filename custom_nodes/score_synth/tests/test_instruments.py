"""Instrument names and the SoundFont player. Builds its own tiny SoundFont, so nothing is downloaded."""

import json
import os
import re
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from score_synth import instruments, score, synth
from score_synth.sf2 import SR, SoundFont, SoundFontError
from score_synth.tests.test_audio import tiny

GRAPH = Path(__file__).parents[3] / "server" / "workflows" / "text2audio" / "score_synth.json"


def tiny_bank(path):
    """One looped 441 Hz sine (root key A4) behind preset 0:40, and unlooped behind drum kit 128:0."""
    chunk = lambda name, data: name + struct.pack("<I", len(data)) + data + b"\0" * (len(data) & 1)
    wave = (np.sin(2 * np.pi * np.arange(4410) / 100) * 16000).astype("<i2").tobytes() + bytes(200)
    gen = lambda *pairs: b"".join(struct.pack("<Hh", *p) for p in pairs)
    head = lambda name, program, bank, bag: struct.pack("<20sHHHIII", name, program, bank, bag, 0, 0, 0)
    pdta = b"".join((
        chunk(b"phdr", head(b"Violin", 40, 0, 0) + head(b"Kit", 0, 128, 1) + head(b"EOP", 0, 0, 2)),
        chunk(b"pbag", struct.pack("<6H", 0, 0, 1, 0, 2, 0)), chunk(b"pmod", bytes(10)),
        chunk(b"pgen", gen((41, 0), (41, 1), (0, 0))),
        chunk(b"inst", struct.pack("<20sH20sH20sH", b"a", 0, b"b", 1, b"EOI", 2)),
        chunk(b"ibag", struct.pack("<6H", 0, 0, 2, 0, 3, 0)), chunk(b"imod", bytes(10)),
        chunk(b"igen", gen((54, 1), (53, 0), (53, 0), (0, 0))),
        chunk(b"shdr", struct.pack("<20sIIIIIBbHH", b"sine", 0, 4410, 1000, 2000, 44100, 69, 0, 0, 1) + bytes(46)),
    ))
    body = b"sfbk" + chunk(b"LIST", b"sdta" + chunk(b"smpl", wave)) + chunk(b"LIST", b"pdta" + pdta)
    Path(path).write_bytes(chunk(b"RIFF", body))


def pitch(audio):
    x = audio[2000:2000 + SR // 2, 0]
    return np.argmax(np.abs(np.fft.rfft(x * np.hanning(len(x)), SR * 4))) / 4


class Names(unittest.TestCase):
    def test_every_name_in_the_llm_instructions_exists(self):
        text = json.loads(GRAPH.read_text())["2"]["inputs"]["value"]
        block = text[text.index("SOUNDS\n"):text.index("CHOOSING")]
        lists = {}
        for line in block.splitlines():
            found = re.match(r" (\w+)(?: \([^)]*\))?: (.+)", line)
            if found and "any instrument" not in line:
                names = re.sub(r"\([^)]*\)|or for strum and pick:", "", found[2])
                lists[found[1]] = [n.strip() for n in names.split(",") if n.strip()]
        self.assertEqual(set(instruments.OWN) - set(lists), {"lead", "harmony", "arp"})
        for group, names in lists.items():
            for name in names:
                slot = group if group in instruments.OWN else "lead"
                self.assertEqual(instruments.pick(slot, name), name, group)

    def test_loose_wording(self):
        for slot, said, meant in (
            ("lead", "Solo Violin", "violin"), ("lead", "French Horns", "french_horn"), ("lead", "warm felt piano", "piano"),
            ("lead", "electric piano", "keys"), ("keys", "Rhodes", "tine_piano"), ("keys", "keys", "epiano"), ("pad", "saw", "supersaw"),
            ("bass", "double bass", "upright_bass"), ("bass", "808", "sub"), ("bass", "saw", "synth"), ("arp", "saw", "square"),
            ("guitar", "electric guitar", "heavy"), ("guitar", "acoustic guitar", "steel_guitar"),
            ("kit", "TR-808", "808"), ("kit", "brushes", "brush"), ("harmony", None, "same"), ("lead", "kazoo", "saw"), ("kit", 7, "acoustic"),
        ):
            self.assertEqual(instruments.pick(slot, said), meant, (slot, said))

    def test_the_bundled_bank_has_every_instrument(self):
        with mock.patch.dict(os.environ, SCORE_SYNTH_SOUNDFONT=""):
            bank = instruments.load_bank()
        for name, (number, program, *_rest) in {**instruments.SAMPLED, **instruments.KITS}.items():
            self.assertIn((number, program), bank.index, name)

    def test_every_sampled_instrument_has_a_stand_in(self):
        for slot, own in instruments.OWN.items():
            allowed = instruments.OWN["lead"] if slot == "harmony" else own
            for name in instruments.KITS if slot == "kit" else instruments.SAMPLED:
                self.assertIn(instruments.fallback(slot, name), allowed)


class Player(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.path = os.path.join(cls.folder.name, "tiny.sf2")
        tiny_bank(cls.path)

    def test_pitch_length_and_velocity(self):
        bank = SoundFont(self.path)
        for key, hz in ((69, 441), (81, 882), (57, 220.5)):
            self.assertAlmostEqual(pitch(bank.note(0, 40, key, 100, 1)), hz, delta=1)
        loud, soft = bank.note(0, 40, 69, 127, 2), bank.note(0, 40, 69, 64, 2)
        self.assertAlmostEqual(len(loud) / SR, 2, delta=.05)  # the loop carries a 0.1 s recording
        self.assertAlmostEqual(20 * np.log10(np.abs(loud).max() / np.abs(soft).max()), 11.9, delta=.3)
        self.assertLess(len(bank.note(128, 0, 69, 100, 2)) / SR, .11)  # no loop: ends with the recording

    def test_a_damaged_file_is_refused(self):
        for data in (b"", b"RIFFxxxxsfbk", Path(self.path).read_bytes()[:9000]):
            path = os.path.join(self.folder.name, "bad.sf2")
            Path(path).write_bytes(data)
            with self.assertRaises(SoundFontError):
                SoundFont(path)

    def test_songs_mix_both_sources_and_survive_without_the_bank(self):
        song = tiny(sounds={"lead": "violin", "bass": "synth", "kit": "studio", "pad": "strings"},
                    lead="A4:1 C5:3 | E5:4", harmony=.5, bass="8", drums="rock", pad=.2)
        audio = []
        for path, sampled in ((self.path, {"lead", "kit"}), ("missing.sf2", set())):  # the tiny bank has no strings
            with mock.patch.dict(os.environ, SCORE_SYNTH_SOUNDFONT=path):
                self.assertEqual(set(synth.Arranger(song).sampled), sampled)
                x, notes = synth.render(song)
            self.assertTrue(np.isfinite(x).all())
            self.assertGreater(np.sqrt(np.mean(x ** 2)), .05)
            audio.append(x)
        self.assertFalse(np.array_equal(*audio))
        self.assertEqual(score.normalise(json.loads(score.to_json(song))), {**song, "seed": 0})

    def test_low_instruments_play_melodies_lower(self):
        with mock.patch.dict(os.environ, SCORE_SYNTH_SOUNDFONT=self.path), \
                mock.patch.dict(instruments.SAMPLED, cello=(0, 40, "saw", -2)):
            for written in ("A5", "A4", "A3"):  # wherever it was written, it lands in the cello's range
                notes = synth.render(tiny(sounds={"lead": "cello"}, lead=f"{written}:4"))[1]
                self.assertEqual([n[3] for n in notes if n[0] == "lead"], [57], written)


if __name__ == "__main__":
    unittest.main()
