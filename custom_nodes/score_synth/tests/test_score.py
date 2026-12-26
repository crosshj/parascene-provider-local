"""Run from custom_nodes: python -m unittest discover -s score_synth/tests -t ."""

import json
import random
import unittest
from pathlib import Path

from score_synth import abc_io, melody, nodes, score, theory

HORIZON = (Path(__file__).parents[1] / "songs" / "beyond_the_horizon.json").read_text()
CHATTY = '''Sure! Here is the plan:
```json
{"title":"Rain on Glass","genre":"Lo-fi","bpm":"78 BPM","key":"D minor","time_signature":"4/4","swing":0.6,
"sounds":{"lead":"piano","kit":"lofi"},
"sections":[
 {"name":"Intro","chords":["Dm9","Bbmaj7","Gm7","A7"],"drums":"none","bass":"none","lead_role":"none"},
 {"name":"Verse","bars":8,"chords":["Dm9","Gm7 C7","Fmaj7","Bbmaj7"],"drums":"lo-fi","keys":"stabs",},
 {"name":"Chorus","bars":8,"chords":["Bbmaj7","C7","Am7","Dm9"],"drums":"boombap","harmony":0.3},
 {"name":"Outro","chords":["Gm7","Dm9"],"drums":"none","bass":"long"}
],"order":["intro","verse","chorus","verse","chorus","outro"]}
```
Enjoy!'''
ABC = """X:1
T:Little Tune
M:3/4
L:1/8
Q:1/4=140
K:Dm
% Verse
A2|"Dm"d2 ^c2 d2|"A7"e>f (3efe ^c2|"Dm"[Ad]4 z2|
% Chorus
"Bb"B6-|B2 d2 f2|"Dm"d6|]
"""


class Theory(unittest.TestCase):
    def test_keys_and_chords(self):
        self.assertEqual([str(theory.parse_key(k)) for k in ("E minor", "F#m", "Bb", "d dorian", "C sharp minor", "Ebm")],
                         ["Em", "F#m", "Bb", "Ddor", "C#m", "Ebm"])
        self.assertEqual(theory.parse_chord("F#m7/C#").pitch_classes, [6, 9, 1, 4])
        self.assertEqual(theory.parse_chord("Gweird").suffix, "")
        self.assertIsNone(theory.parse_chord("N.C."))

    def test_voicings_match_the_original_song(self):
        for name, notes in {"Em": "E4 G4 B4", "C": "E4 G4 C5", "D": "F#4 A4 D5", "G": "D4 G4 B4",
                            "Bm": "D4 F#4 B4", "Am": "E4 A4 C5", "B": "D#4 F#4 B4"}.items():
            self.assertEqual(theory.parse_chord(name).voicing(), [theory.note_to_midi(n) for n in notes.split()], name)

    def test_harmony_stays_in_the_key(self):
        self.assertEqual(theory.Key(4, "minor").step(theory.note_to_midi("G5"), -2), theory.note_to_midi("E5"))


class Repair(unittest.TestCase):
    def test_reads_a_chatty_reply(self):
        song = nodes.plan_song(CHATTY, 90)
        self.assertEqual((song["title"], song["bpm"], song["key"]), ("Rain on Glass", 78, "Dm"))
        self.assertEqual((song["sounds"]["lead"], song["sounds"]["kit"], song["sounds"]["harmony"]), ("piano", "lofi", "same"))
        self.assertEqual(song["sections"]["verse"]["drums"], ["boombap"] * 8)
        self.assertEqual(melody.lead_sections(song), ["verse", "chorus", "outro"])

    def test_reads_a_reply_that_was_cut_off(self):
        song = nodes.plan_song(CHATTY[:CHATTY.index('{"name":"Outro"') + 20])
        self.assertIn("chorus", song["sections"])

    def test_user_settings_win(self):
        song = nodes.plan_song(CHATTY, 60, 150, "F# major", "square")
        self.assertEqual((song["bpm"], song["key"], song["sounds"]["lead"]), (150, "F#", "square"))
        scale = theory.parse_key("F#").scale
        for section in song["sections"].values():
            for bar in section["chords"]:
                for chord in bar.split():
                    self.assertIn(theory.parse_chord(chord).root, scale)

    def test_length_is_close(self):
        for text in (CHATTY, HORIZON):
            for seconds in (30, 60, 90, 180, 300):
                song = nodes.plan_song(text, seconds)
                length = (score.total_bars(song) + 2) * score.bar_seconds(song)
                self.assertLessEqual(length, 300.01)
                self.assertLess(abs(length - seconds), max(15, seconds * .15), (song["title"], seconds, length))

    def test_trimming_keeps_the_verse_and_the_chorus(self):
        order = ["intro", "verse", "pre_chorus", "chorus", "verse", "chorus", "bridge", "chorus", "outro"]
        for bpm in range(60, 200, 10):
            for bars in (1, 2):
                plan = {"bpm": bpm, "key": "Am", "order": order, "sections": [
                    {"name": n, "chords": ["Am", "F", "C", "G"] * bars, "lead_role": "none" if n in ("intro", "outro") else "sing"} for n in dict.fromkeys(order)]}
                self.assertLessEqual({"verse", "chorus"}, set(nodes.plan_song(json.dumps(plan), 90)["sections"]), (bpm, bars))

    def test_no_length_means_a_full_song(self):
        for bpm in (60, 78, 100, 140, 200):
            text = CHATTY.replace("78 BPM", str(bpm))
            song = nodes.plan_song(text)
            self.assertTrue(100 <= score.total_bars(song) * score.bar_seconds(song) <= 215, bpm)
        self.assertLess(score.total_bars(nodes.plan_song(CHATTY, 45)) * score.bar_seconds(nodes.plan_song(CHATTY, 45)), 60)

    def test_bars_always_add_up(self):
        notes = score.parse_lead(["C5:1 D5:1", "E5:.5 F5:.5 G5:.5 A5:.5 B5:4", "nonsense", "C5:8 D5:8"], 4, 4)
        self.assertTrue(all(int(s // 4) == int((s + d - score.Fraction(1, 24)) // 4) for s, d, _ in notes))
        self.assertEqual(notes[0][1], 2)  # half-length bar: the rhythm is kept and stretched

    def test_missing_melodies_get_a_fallback(self):
        plan = score.to_json(nodes.plan_song(CHATTY, 90))
        song, filled = nodes.finish_song(plan, '{"verse": ["D5:1 F5:1 A5:2", "G5:4"]}')
        self.assertEqual(filled, ["chorus", "outro"])
        self.assertTrue(all(s["lead"] for n, s in song["sections"].items() if n != "intro"))
        self.assertEqual(nodes.finish_song(plan, "I can't do that")[1], ["verse", "chorus", "outro"])

    def test_useless_text_is_refused(self):
        for text in ("", "no", "{}", '{"sections": []}', '{"sections": [{"name": "a", "chords": ["?"]}]}'):
            with self.assertRaises(score.ScoreError):
                nodes.plan_song(text)

    def test_saved_score_reads_back_the_same(self):
        song = score.normalise(json.loads(HORIZON), 7)
        self.assertEqual(score.normalise(json.loads(score.to_json(song)), 7), song)

    def test_damaged_scores_never_crash(self):
        rng, usable = random.Random(1), 0
        for i in range(400):
            text = rng.choice((HORIZON, CHATTY))
            for _ in range(rng.randint(1, 12)):
                at, roll = rng.randrange(len(text) or 1), rng.random()
                if roll < .1:
                    text = text[:at]
                elif roll < .5:
                    text = text[:at] + text[at + rng.randint(1, 30):]
                else:
                    text = text[:at] + rng.choice('{}[]",:x9- ') + text[at:]
            try:
                plan = nodes.plan_song(text, rng.choice((0, 20, 120)), rng.choice((0, 140)), rng.choice(("", "Am", "Eb")))
            except score.ScoreError:
                continue
            song, _ = nodes.finish_song(score.to_json(plan), "", i)
            abc_io.write_abc(song)
            self.assertLessEqual(score.total_bars(song) * score.bar_seconds(song), 300.01)
            usable += 1
        self.assertGreater(usable, 100)


class Abc(unittest.TestCase):
    def test_reads_common_notation(self):
        abc = abc_io.read_abc(ABC)
        self.assertEqual((abc["title"], abc["bpm"], str(abc["key"]), abc["beats"], abc["bars"]), ("Little Tune", 140, "Dm", 3, 7))
        name = lambda n: theory.SHARP_NAMES[n[2] % 12] + str(n[2] // 12 - 1)
        self.assertEqual([name(n) for n in abc["notes"][:6]], ["A4", "D5", "C#5", "D5", "E5", "F5"])
        self.assertEqual(abc["notes"][0][0], 2)  # the pickup lands on beat 3
        self.assertEqual([n[1] for n in abc["notes"][4:6]], [score.Fraction(3, 4), score.Fraction(1, 4)])
        self.assertIn(4, [n[1] for n in abc["notes"]])  # tied across the bar line
        self.assertEqual([m[1] for m in abc["marks"]], ["Verse", "Chorus"])

    def test_round_trip_with_a_key_change(self):
        song = score.normalise(json.loads(HORIZON))
        played = [
            (bar * 4 + s, d, p + shift)
            for bar, _name, shift, section in score.timeline(song)
            for s, d, p in score.parse_lead(section["lead"], len(section["chords"]), 4)
        ]
        self.assertEqual(abc_io.read_abc(abc_io.write_abc(song))["notes"], played)

    def test_user_abc_keeps_every_note(self):
        song = nodes.plan_song(HORIZON, abc=ABC)
        self.assertEqual((song["title"], song["bpm"], song["beats"], song["key"]), ("Little Tune", 140, 3, "Dm"))
        self.assertEqual(melody.lead_sections(song), [])
        self.assertEqual([n[1:] for n in abc_io.read_abc(abc_io.write_abc(song))["notes"]],
                         [n[1:] for n in abc_io.read_abc(ABC)["notes"]])

    def test_the_key_applies_to_voices_named_before_it(self):
        # YuE2 and ACE Music scores list their voices first. In G, a plain f is F sharp.
        text = "X:1\nM:4/4\nL:1/4\nV: Vocal\nV: Ins\nK:G\nV: Vocal\nf=f^cg|\nV: Ins\nZ|"
        self.assertEqual([n[2] for n in abc_io.read_abc(text)["notes"]], [78, 77, 73, 79])

    def test_user_abc_survives_a_bad_llm_reply(self):
        for reply in ("Sorry!", '{"sections":[{"name":"verse","drums":"rock"}]}'):
            song = nodes.plan_song(reply, abc=ABC)
            self.assertEqual(list(song["sections"]), ["intro", "verse", "chorus"][-len(song["sections"]):])
            self.assertEqual(len(abc_io.read_abc(abc_io.write_abc(song))["notes"]), len(abc_io.read_abc(ABC)["notes"]))

    def test_unusable_abc_is_refused(self):
        for text in ("hello", "X:1\nK:C\nz4|", "X:1\nM:1/8\nK:C\nc|"):
            with self.assertRaises(score.ScoreError):
                abc_io.read_abc(text)


if __name__ == "__main__":
    unittest.main()
