"""Needs numpy, scipy and Pillow. Run from custom_nodes: python -m unittest score_synth.tests.test_audio"""

import json
import unittest
from pathlib import Path

import numpy as np

from score_synth import cover, instruments, midi_io, nodes, score, synth, tags

HORIZON = json.loads((Path(__file__).parents[1] / "songs" / "beyond_the_horizon.json").read_text())


def tiny(beats=4, sounds=None, **section):
    body = {"chords": ["Am", "F G"], "drums": "none", "bass": "none", "lead_role": "none", "fills": [], **section}
    return score.normalise({"bpm": 160, "key": "Am", "beats": beats, "ending": "stop", "sounds": sounds or {},
                            "sections": {"a": body}, "order": ["a"]})


class Audio(unittest.TestCase):
    def check(self, song):
        audio, notes = synth.render(song)
        self.assertEqual(audio.dtype, np.float32)
        self.assertTrue(np.isfinite(audio).all())
        self.assertLessEqual(np.abs(audio).max(), 1)
        self.assertGreater(np.sqrt(np.mean(audio ** 2)), .05)
        return audio, notes

    def test_every_style_makes_sound(self):
        for part, styles in (("drums", score.DRUMS), ("guitar", score.GUITAR), ("bass", score.BASS), ("keys", score.KEYS)):
            for style in styles[1:]:
                with self.subTest(part=part, style=style):
                    self.check(tiny(**{part: style}))

    def test_every_sound_makes_sound(self):
        tune = {"lead": "A4:1 C5:3 | E5:4", "lead_role": "sing"}
        uses = {"lead": tune, "harmony": {**tune, "harmony": .5}, "arp": {"arp": .3}, "bass": {"bass": "8"}, "kit": {"drums": "rock"},
                "keys": {"keys": "block"}, "pad": {"pad": .3}, "guitar": {"guitar": "chug"}}
        for slot, choices in instruments.OWN.items():
            for choice in choices:
                with self.subTest(slot=slot, choice=choice):
                    self.check(tiny(sounds={slot: choice}, **uses[slot]))

    def test_other_meters(self):
        for beats in (2, 3, 5, 7):
            with self.subTest(beats=beats):
                self.check(tiny(beats, drums="rock", guitar="chug", bass="walk", keys="ballad", fills=[1]))

    def test_silent_song_is_refused(self):
        with self.assertRaises(score.ScoreError):
            synth.render(tiny())

    def test_same_seed_same_audio(self):
        song = tiny(drums="rock", bass="8")
        self.assertTrue(np.array_equal(synth.render(song)[0], synth.render(song)[0]))

    def test_the_whole_package(self):
        song = score.normalise(HORIZON, 7)
        audio, notes = self.check(song)
        self.assertAlmostEqual(len(audio) / synth.SR, 105.5, delta=.1)
        art = cover.draw_cover(song, notes)
        self.assertEqual(art.size, (1024, 1024))
        self.assertGreater(min(np.asarray(art, float).std(axis=(0, 1))), 12)  # Parascene rejects flat covers
        abc, facts = nodes.package(song, nodes.jpeg(art))
        self.assertEqual(facts["custom"]["ABC"], abc)
        self.assertEqual(set(facts["custom"]), {"ABC", "Instruments", "Swing", "Feel", "SoundFont"})  # ABC is the only score
        self.assertEqual((facts["key"], facts["custom"]["Swing"], facts["custom"]["Feel"]), ("Em", "0", "auto (0.6)"))
        self.assertEqual([c[2] for c in facts["chapters"]][:3], ["Intro", "Riff", "Verse"])
        tagged = tags.tag_mp3(b"\xff\xfbAUDIO", **facts)
        self.assertTrue(tagged.startswith(b"ID3\x03"))
        self.assertEqual(tags.strip_id3(tagged), b"\xff\xfbAUDIO")
        self.assertEqual(tags.tag_mp3(tagged, **facts), tagged)  # tagging twice doesn't stack
        for frame in (b"TIT2", b"TBPM", b"TKEY", b"APIC", b"CHAP", b"TXXX"):
            self.assertIn(frame, tagged)

    def test_midi_note_lengths(self):
        data = midi_io.write_midi([("lead", 0, 1, 60, .5), ("lead", 1, 1, 60, .5)], 120)
        self.assertEqual(data.count(b"\x90\x3c"), 2)
        self.assertEqual(data.count(b"\x80\x3c\x00"), 2)


if __name__ == "__main__":
    unittest.main()
