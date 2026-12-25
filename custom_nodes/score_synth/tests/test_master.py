"""Needs numpy and scipy. Run from custom_nodes: python -m unittest score_synth.tests.test_master"""

import unittest

import numpy as np

from score_synth import master, score, synth

T = np.arange(master.SR * 4) / master.SR


def tone(f=1000, gain=1.0):
    x = (np.sin(2 * np.pi * f * T) * gain).astype(np.float32)
    return np.stack([x, x], 1)


class Master(unittest.TestCase):
    def test_loudness_matches_the_standard(self):
        # BS.1770: a 1 kHz tone at full scale in both channels is 0 LUFS (-3.01 per channel).
        self.assertAlmostEqual(master.loudness(tone()), 0, delta=.1)
        self.assertAlmostEqual(master.loudness(tone(gain=.1)), -20, delta=.1)

    def test_quiet_and_sparse_sounds_are_measured_fairly(self):
        sparse = tone(gain=.001)
        sparse[master.SR:] = 0
        self.assertAlmostEqual(master.loudness(sparse), -60, delta=1.5)
        self.assertEqual(master.loudness(np.zeros((1000, 2), np.float32)), -np.inf)

    def test_compression_narrows_the_gap(self):
        x = tone()
        x[: len(x) // 2] *= .1
        rms = lambda y: 20 * np.log10(np.sqrt(np.mean(y ** 2)))
        gap = lambda y: rms(y[-master.SR:]) - rms(y[master.SR // 2:master.SR])
        self.assertLess(gap(master.compress(x, 4, .01, .1)), gap(x) - 1)

    def test_width_vanishes_in_mono(self):
        x = tone(440, .5)
        wide = master.widen(x, 1.5, .5)
        self.assertGreater(np.abs(wide[:, 0] - wide[:, 1]).max(), .1)
        np.testing.assert_allclose(wide.mean(1), x.mean(1), atol=1e-5)
        low = master.widen(tone(50), 1.5, .5)
        self.assertLess(np.abs(low[:, 0] - low[:, 1]).max(), .15)  # bass stays centred

    def test_limiter_never_goes_over(self):
        rng = np.random.default_rng(1)
        x = (rng.standard_normal((master.SR, 2)) * rng.choice([.1, 3], (master.SR, 1))).astype(np.float32)
        self.assertLessEqual(np.abs(master.limit(x)).max(), master.db(-1) + 1e-4)

    def test_songs_of_any_style_land_at_the_same_loudness(self):
        def song(**part):
            body = {"chords": ["Am", "F", "C", "G"], "drums": "none", "bass": "none", "lead_role": "none", "fills": [], **part}
            return score.normalise({"bpm": 120, "key": "Am", "ending": "stop", "sections": {"a": body}, "order": ["a"]})
        for part in ({"drums": "blast", "guitar": "gallop", "bass": "8"}, {"keys": "ballad", "drums": "soft"}, {"pad": .2}):
            with self.subTest(part=part):
                audio, _ = synth.render(song(**part))
                self.assertAlmostEqual(master.loudness(audio), synth.LOUDNESS, delta=1)
                self.assertLessEqual(np.abs(audio).max(), master.db(-1) + 1e-4)


if __name__ == "__main__":
    unittest.main()
