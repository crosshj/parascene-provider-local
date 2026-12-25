"""Run from custom_nodes: python -m unittest score_synth.tests.test_melody"""

import json
import re
import unittest

from score_synth import melody, nodes, score, theory
from score_synth.tests.test_score import CHATTY

# What Qwen planned on Blue: it said E dorian and wrote E major.
NEON = json.dumps({
    "title": "Neon Horizon", "bpm": 140, "key": "E dorian", "sections": [
        {"name": "verse", "chords": ["E", "C#m", "B", "A"], "drums": ["rock", "rock", "rock", "build"]},
        {"name": "chorus", "chords": ["B", "E", "C#m", "A"]},
        {"name": "bridge", "chords": ["F#m", "D", "E", "C#m"]},
    ], "order": ["verse", "chorus", "bridge", "chorus"]})


def parrot(request):
    """A model that gives a chord the same notes every time, and too few of them."""
    out = {}
    for name, body in re.findall(r"\[(\w+)\] \d+ bars.*?\n((?:\d+: .*\n?)+)", request):
        out[name] = [" ".join(f"{n}5" for n in re.search(r"\((.*?)\)", line)[1].split()[:3]) for line in body.strip().splitlines()]
    return json.dumps(out)


def song_from(plan, seed=1, **options):
    planned = nodes.plan_song(plan, options.pop("seconds", 90), seed=seed, **options)
    return nodes.finish_song(score.to_json(planned), parrot(melody.lead_request(planned)), seed)


def bars_of(song, section):
    beats, bars = song["beats"], {}
    for start, length, pitch in score.parse_lead(section["lead"], len(section["chords"]), beats):
        bars.setdefault(int(start // beats), []).append((start % beats, length, pitch))
    return [tuple(bars.get(i, ())) for i in range(len(section["chords"]))]


class KeyCheck(unittest.TestCase):
    def test_the_chords_decide(self):
        self.assertEqual(nodes.plan_song(NEON)["key"], "E")
        for stated, chords, meant in (
            ("Em", ["E", "A", "B", "E"], "E"), ("C", ["Am", "F", "G", "Am"], "C"), ("Am", ["Am", "F", "C", "G"], "Am"),
            ("Em", ["Em", "C", "Am", "B"], "Em"), ("Dm", ["Dm7", "G7", "Cm7", "F7", "Dm7", "Bb7"], "Dm"), ("D dorian", ["Dm", "G", "Dm", "C"], "Ddor"),
            ("Gb", ["Am", "F", "C", "G"], "Am"),
        ):
            song = nodes.plan_song(json.dumps({"key": stated, "sections": [{"name": "verse", "chords": chords}]}))
            self.assertEqual(song["key"], meant, (stated, chords))

    def test_the_users_key_still_wins(self):
        song = nodes.plan_song(NEON, key="Em")
        self.assertEqual(song["key"], "Em")
        self.assertEqual(song["sections"]["verse"]["chords"][0], "Em")


class Melodies(unittest.TestCase):
    def test_rhythms_fill_every_bar_and_vary(self):
        for beats in (2, 3, 4, 5, 7):
            for role in ("sing", "riff", "solo"):
                song = nodes.plan_song(json.dumps({"beats": beats, "bpm": 80, "key": "C", "sections": [
                    {"name": n, "chords": ["C", "F", "G", "C"], "lead_role": role} for n in ("verse", "chorus")]}), seed=beats)
                plan = melody.plan_rhythms(song)
                self.assertEqual(plan, melody.plan_rhythms(song))
                for bars in plan.values():
                    self.assertEqual(len(bars), 8)
                    self.assertTrue(all(sum(map(abs, bar)) == beats and any(v > 0 for v in bar) for bar in bars), (beats, bars))
                if beats > 2:
                    self.assertGreaterEqual(len({b for bars in plan.values() for b in bars}), 6)

    def test_a_parrot_still_gets_a_varied_tune(self):
        for seed in range(20):
            song, filled = song_from(NEON, seed)
            self.assertEqual(filled, [])
            key = theory.parse_key(song["key"])
            everything = []
            for name, section in song["sections"].items():
                bars = bars_of(song, section)
                low, high = melody.note_range(name, "sing")
                for i, bar in enumerate(bars):
                    self.assertTrue(bar)
                    self.assertTrue(all(low - 9 <= p <= high + 9 for _s, _d, p in bar), (name, bar))
                    tones = theory.parse_chord(section["chords"][i]).pitch_classes
                    self.assertTrue(all(p % 12 in tones or p % 12 in key.scale for _s, d, p in bar if d >= .5))
                    self.assertTrue(all(p % 12 in tones for _s, d, p in bar if d >= 2), (name, bar))
                everything += bars
            self.assertGreaterEqual(len(set(everything)) / len(everything), .7)
            self.assertGreaterEqual(len({tuple((s, d) for s, d, _p in bar) for bar in everything}), 8)

    def test_lengths_and_wrong_counts_are_tolerated(self):
        planned = nodes.plan_song(CHATTY, 90, seed=2)
        reply = {"verse": ["D5:1 F5:.5 A5:.5 G5 F5 E5 D5 C5"] * 8, "chorus": [["Bb4", "D5"], "C5"] * 4, "outro": "G4 Bb4 | D5 | A4 | F4"}
        song, filled = nodes.finish_song(score.to_json(planned), json.dumps(reply), 2)
        self.assertEqual(filled, [])
        for name, rhythms in melody.plan_rhythms(planned).items():
            for bar, rhythm in zip(bars_of(song, song["sections"][name]), rhythms):
                self.assertEqual([float(d) for _s, d, _p in bar], [v for v in rhythm if v > 0])


if __name__ == "__main__":
    unittest.main()
