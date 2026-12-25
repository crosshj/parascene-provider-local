"""Run from custom_nodes: python -m unittest score_synth.tests.test_feel"""

import json
import unittest
from fractions import Fraction

import numpy as np

from score_synth import nodes, score, synth
from score_synth.feel import Feel
from score_synth.tests.test_audio import tiny


def onsets(feel, kit="studio", **section):
    """When each note was placed, in ms from the grid."""
    song = tiny(sounds={"kit": kit}, **section)
    song["feel"] = feel
    arranger, placed = synth.Arranger(song), []
    put = arranger.put
    arranger.put = lambda bus, signal, beat, gain=1.0, pan=0.0, late=0.0: (placed.append((bus, float(beat), late * 1000, gain)), put(bus, signal, beat, gain, pan, late))
    arranger.arrange()
    return placed


class Humanize(unittest.TestCase):
    parts = dict(drums="rock", bass="8", keys="block", lead="A4:1 C5:1 E5:2 | D5:1 D5:1 C5:2")

    def test_players_drift_but_stay_together(self):
        late = [ms for _b, _t, ms, _g in onsets("loose", **self.parts)]
        self.assertGreater(np.std(late), 3)
        self.assertLess(np.abs(late).max(), 75)
        drums = [ms for b, _t, ms, _g in onsets("loose", **self.parts) if b == "drums"]
        self.assertLess(np.abs(drums).max(), 25)  # the beat itself stays steady

    def test_machines_stay_on_the_grid(self):
        self.assertTrue(all(ms == 0 for _b, _t, ms, _g in onsets("auto", kit="chip", **self.parts)))
        self.assertLess(np.std([ms for *_x, ms, _g in onsets("tight", **self.parts)]), 2)

    def test_repeated_hits_differ_in_strength(self):
        self.assertGreater(len({round(g, 3) for b, _t, _ms, g in onsets("natural", kit="acoustic", drums="rock") if b == "drums"}), 8)

    def test_phrasing(self):
        song = tiny(sounds={"kit": "jazz"})
        one = Fraction(1)
        (a, _), (b, joined), (c, _), (d, _) = Feel(song).phrase([(0 * one, one, 69), (one, one, 71), (2 * one, one, 71), (3 * one, one, 60)])
        self.assertGreater(a, 1)       # slurred into its neighbour
        self.assertTrue(joined)
        self.assertLess(b, .9)         # the same note again: a gap first
        self.assertLess(d, 1)          # a breath at the end

    def test_feel_is_read_and_saved(self):
        body = {"key": "C", "feel": "Loose", "sections": [{"name": "a", "chords": ["C"]}]}
        song = score.normalise(body)
        self.assertEqual((song["feel"], score.normalise({**body, "feel": "wobbly"})["feel"]), ("loose", "auto"))
        self.assertEqual(Feel(song).amount, 1)

    def test_jazz_swings_unless_told_otherwise(self):
        def swing(genre, style="", **plan):
            text = json.dumps({"genre": genre, "key": "C", "sections": [{"name": "a", "chords": ["C"]}], **plan})
            return nodes.plan_song(text, style=style)["swing"]
        for genre, expected in (("Jazz", .65), ("Lo-Fi Hip Hop", .35), ("lofi", .35), ("Lo-fi Jazz", .35), ("12-bar Blues", .65), ("Electro Swing", .65),
                                ("Bossa Nova", 0), ("Latin Jazz", 0), ("Jazz Fusion", 0), ("Anime Rock", 0), ("Bluegrass", 0), ("Techno", 0)):
            self.assertEqual(swing(genre), expected, genre)
        self.assertEqual(swing("Jazz", swing=.4), .4)  # the plan's own choice wins
        self.assertEqual(swing("Jazz", "jazz with straight eighths"), 0)

    def test_envelope(self):
        t = np.arange(synth.SR) / synth.SR
        e = synth.adsr(t, .7, .02, .1, .6, .15)
        at = lambda s: e[int(s * synth.SR)]
        self.assertEqual(at(0), 0)
        self.assertGreater(at(.02), .95)
        self.assertAlmostEqual(at(.65), .6, delta=.01)
        self.assertLess(at(.9), .01)


if __name__ == "__main__":
    unittest.main()
