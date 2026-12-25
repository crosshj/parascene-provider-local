import json
import os
import unittest

import numpy as np

from score_synth import character, score, synth

SONGS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "songs")


def small(**section):
    body = {"name": "a", "chords": ["B5", "C5"], "bass": "none", "drums": "none", "lead_role": "none", "fill": False, **section}
    return score.normalise({"bpm": 200, "key": "Bm", "ending": "stop", "character": {"dark": 1, "grit": 1}, "sections": [body]}, 3)


class Riffs(unittest.TestCase):
    def test_reads_lengths_styles_and_repeats(self):
        notes = character.parse_riff(["B1:.5m*2 -:1 F2:2d", "nonsense C2:9"], 4)
        self.assertEqual([(float(a), float(b), c, d) for a, b, c, d in notes],
                         [(0, .5, 35, "m"), (.5, .5, 35, "m"), (2, 2, 41, "d"), (4, 4, 36, "")])

    def test_moves_with_the_key(self):
        song = small(riff={"chainsaw": ["B1:4", "C2:4"]})
        score.rekey(song, score.parse_key("Dm"))
        self.assertEqual(song["sections"]["a"]["riff"]["chainsaw"], ["D2:4", "Eb2:4"])

    def test_bad_values_are_dropped(self):
        section = small(riff={"kazoo": ["B1:4"], "crunch": 5}, gestures=[{"kind": "explode"}, 4], bass_line="???")["sections"]["a"]
        self.assertFalse({"riff", "gestures", "bass_line"} & set(section))


class Playing(unittest.TestCase):
    def test_example_songs_survive_a_round_trip(self):
        for name in sorted(os.listdir(SONGS)):
            with open(os.path.join(SONGS, name)) as file:
                song = score.normalise(json.load(file), 1)
            self.assertEqual(score.normalise(json.loads(score.to_json(song)), 1), song)

    def test_section_tempo_changes_the_length(self):
        slow, fast = (len(synth.render(small(bass="long", tempo=tempo))[0]) for tempo in (.5, 1))
        self.assertAlmostEqual((slow - fast) / synth.SR, 2.4, places=1)

    def test_stop_is_silent_and_riff_is_not(self):
        song = small(riff={"chainsaw": ["B1:.5m*8", "F2:4d"]}, gestures=[{"kind": "stop", "bar": 1, "beat": 2, "beats": 1}])
        audio, _notes = synth.render(song)
        at = lambda beat, beats: np.abs(audio[int((beat * .3 + .03) * synth.SR):int(((beat + beats) * .3 - .03) * synth.SR)]).max()
        self.assertGreater(at(0, 4), .1)
        self.assertLess(at(6, 1), .001)
        self.assertGreater(at(7, 1), .1)

    def test_every_gesture_and_tone_is_finite(self):
        rng = np.random.default_rng(1)
        for kind in character.MAKE:
            sound = character.gesture(kind, 1, 40, rng)
            self.assertTrue(np.isfinite(sound).all() and np.abs(sound).max() > .05, kind)
        for tone in character.TONES:
            audio, _notes = synth.render(small(riff={tone: ["B2:1p B2:1v B2:1n B2:1t", "B2:4w"]}))
            self.assertTrue(np.isfinite(audio).all() and np.abs(audio).max() > .1, tone)

    def test_written_beats_and_chord_rhythms(self):
        song = small(beat=[{"kick": "9.......r.......", "kazoo": "9999"}, {"hat": "t..."}], comp={"keys": "9--.....5......."})
        section = song["sections"]["a"]
        self.assertEqual(section["beat"][0], {"kick": "9.......r......."})
        _audio, notes = synth.render(song)
        at = lambda pitch: [round(beat, 3) for part, beat, _l, p, _g in notes if part == "drums" and p == pitch]
        self.assertEqual(at(36), [0, 2, 2.125])
        self.assertEqual(at(42), [4, 4.083, 4.167])
        self.assertEqual({beat for part, beat, *_ in notes if part == "keys"}, {0, 2, 4, 6})

    def test_breakbeat_kit_is_short_and_its_ghost_notes_are_quiet(self):
        song = small(beat={"snare": "9.......2......."}, chords=["B5"])
        song["sounds"]["kit"], song["character"]["grit"] = "breakbeat", 0
        player = synth.Arranger(song)
        player.arrange()
        hit = lambda beat, late=0: np.abs(player.buses["drums"][int((beat * .3 + late) * synth.SR):][:2000]).max()
        self.assertLess(hit(2), hit(0) * .3)
        self.assertLess(hit(0, .25), hit(0) * .1)

    def test_pedals_and_pump_change_the_sound(self):
        song = lambda **k: score.normalise({"bpm": 120, "key": "Am", "ending": "stop", **k, "sections": [
            {"name": "a", "chords": ["Am"], "drums": "four", "bass": "long", "keys": "block", "lead_role": "none", "fill": False}]}, 1)
        plain, _notes = synth.render(song())
        for extra in ({"character": {"pump": 1}}, *({"pedals": {"keys": [p]}} for p in character.PEDALS)):
            audio, _notes = synth.render(song(**extra))
            self.assertTrue(np.isfinite(audio).all())
            self.assertGreater(np.abs(audio - plain).max(), .01, extra)
        self.assertNotIn("pedals", song(pedals={"keys": "banana", "sofa": ["fuzz"]}))

    def test_drums_work_without_a_soundfont(self):
        song = small(drums=["hammer", "slam"])
        song["sounds"]["kit"] = "acoustic"
        self.assertTrue(np.isfinite(synth.render(song)[0]).all())


if __name__ == "__main__":
    unittest.main()
