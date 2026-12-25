import json
import re
import unittest
from pathlib import Path

from score_synth import character, menu, nodes, score, synth
from score_synth.abc_io import read_abc

GRAPH = Path(__file__).parents[3] / "server" / "workflows" / "text2audio" / "score_synth.json"


def plan(style="", seed=1, sections=None, bpm=0, key="", **top):
    raw = {"title": "T", "genre": "Song", "bpm": 100, "key": "Dm", "sections": sections or [
        {"name": "verse", "chords": ["Dm", "Dm", "Gm", "A"], "energy": 5, "lead_role": "none"},
        {"name": "chorus", "chords": ["Dm", "Eb", "Bb", "A"], "energy": 9, "lead_role": "sing"}], "order": ["verse", "chorus"], **top}
    song = nodes.plan_song(json.dumps(raw), 0, bpm, key, seed=seed, style=style)
    return nodes.finish_song(score.to_json(song), "", seed)[0]


def kicks(song, name="chorus"):
    return [line for bar in song["sections"][name]["beat"] for drum, line in bar.items() if drum == "kick"]


class Data(unittest.TestCase):
    def test_every_bar_is_full_and_every_drum_exists(self):
        for name, (_tone, _low, patterns) in {**menu.BASSLINES, **menu.RIFFS}.items():
            for pattern in patterns:
                self.assertTrue(all(menu.NOTE.match(w) for w in pattern.split()), (name, pattern))
                length = sum(float(re.search(r":([\d.]+)", w)[1]) * int((re.search(r"\*(\d+)", w) or [0, 1])[1]) for w in pattern.split())
                self.assertAlmostEqual(length, 4, msg=f"{name}: {pattern}")
        for name, groove in menu.GROOVES.items():
            for drum, line in [*groove["beat"].items(), *groove["last"].items()]:
                self.assertIn(drum, character.DRUMS, name)
                self.assertEqual(len(line), 16, (name, drum))
            self.assertIn(groove["bass"], {**menu.BASSLINES, **menu.PLAIN_BASS}, name)
        for words, (groove, bass, quiet, loud, color, _traits, *twist) in menu.GENRES:
            for drum, line in (twist[0].get("beat", {}) if twist else {}).items():
                self.assertIn(drum, character.DRUMS, words)
                self.assertIn(len(line), (0, 16), (words, drum))
            self.assertLessEqual({groove}, {None, *menu.GROOVES})
            self.assertLessEqual({bass}, {None, *menu.BASSLINES, *menu.PLAIN_BASS})
            for riff in (quiet, loud):
                self.assertLessEqual({riff} if riff is None or isinstance(riff, str) else set(riff), {None, *menu.RIFFS})
            self.assertIn(color, menu.COLORS)

    def test_the_instructions_offer_exactly_this_menu(self):
        text = json.loads(GRAPH.read_text())["2"]["inputs"]["value"]
        for heading, names in (("GROOVE (", menu.GROOVES), ("BASS\n", {**menu.BASSLINES, **menu.PLAIN_BASS}), ("RIFF (", {**menu.RIFFS, "none": 0}), ("COLOR (", menu.COLORS)):
            start = text.index("\n" + heading) + 1
            block = text[start:text.index("\n\n", start)].split("\n", 1)[1]
            for name in names:
                self.assertRegex(block, rf"\b{name}\b")
            for name in re.findall(r"(\w+) = ", block):
                self.assertIn(name, names)

    def test_the_example_in_the_instructions_works(self):
        text = json.loads(GRAPH.read_text())["2"]["inputs"]["value"]
        song = nodes.plan_song(text[text.index('{"feeling":"A gun'):], style="a cowboy trip hop song")
        self.assertEqual((song["key"], song["bpm"], song["ending"]), ("F#m", 78, "decay"))
        self.assertIn("gunfighter", nodes.lead_request(song))


class Requests(unittest.TestCase):
    def test_the_users_words_beat_a_timid_model(self):
        song = plan("death metal about a crypt", key="", bpm=0, genre="Death Metal", swing=.5, feel="loose", sounds={"kit": "orchestral"})
        self.assertGreaterEqual(song["bpm"], 170)
        self.assertEqual((song["swing"], song["feel"], song["sounds"]["kit"]), (0, "tight", "power"))
        self.assertIn("chainsaw", song["sections"]["chorus"]["riff"])
        self.assertGreater(song["character"]["dark"], .8)

    def test_the_longer_name_wins(self):
        for text, groove, riff in (("djent", "machine", "djent"), ("crabcore", "double_kick", ("power_chords", "trance")), ("goth rock", "drum_machine", "wall"), ("pop punk", "punk", "power_chords"),
                                   ("post-punk", "drum_machine", "wall"), ("melodic death metal", "double_kick", "gallop"), ("death metal", "blast", "tremolo"), ("dubstep", "half_time", None), ("dub", "one_drop", None),
                                   ("dub techno", "four_floor", "raindrops"), ("deep house", "four_floor", None), ("minimal techno", "four_floor", "raindrops"), ("bluegrass", "train", "picking"), ("country rock", "rock", "power_chords"), ("folk punk", "punk", "power_chords"), ("happy hardcore", "four_floor", ("trance", "stabs")), ("witch house", "half_time", "wall"), ("hard rock", "rock", "power_chords"), ("reggaeton", "dembow", None),
                                   ("ska punk", "ska", "power_chords"), ("synthpop", "gated", "raindrops"), ("latin jazz", "latin", None), ("afrobeats", "afro", None), ("cyberpunk", "gated", "stabs"), ("spaghetti western", "train", "surf"),
                                   ("doom metal", "doom", "doom"), ("stoner rock", "doom", "doom"), ("folk metal", "double_kick", "wall")):
            found = menu.heard(text)
            self.assertEqual([(f[0], f[3]) for f in found], [(groove, riff)], text)

    def test_djent_drifts_and_the_kick_follows_it(self):
        song = plan("djent", sections=[{"name": "chorus", "chords": ["Dm"] * 4, "energy": 9, "lead_role": "none"}], order=["chorus"])
        section = song["sections"]["chorus"]
        guitar = next(v for k, v in section["riff"].items() if k in ("crunch", "chainsaw"))
        hits = {int(at * 4) for at, *_ in character.parse_riff(guitar, 4)}
        beat = "".join(section["beat"][bar % len(section["beat"])]["kick"] for bar in range(4))
        self.assertEqual({i for i, c in enumerate(beat) if c == "9"}, hits)
        self.assertNotEqual(beat[:16], beat[16:32])

    def test_a_drumless_style_does_not_silence_another(self):
        self.assertTrue(kicks(plan("djent with ambient breaks", groove="none")))
        self.assertNotIn("beat", plan("ambient", groove="rock")["sections"]["chorus"])

    def test_subgenres_change_their_groove(self):
        deep, hard = plan("deep house"), plan("hard techno")
        self.assertLess(deep["bpm"], 126)
        self.assertGreater(hard["bpm"], 137)
        self.assertNotEqual(deep["sections"]["chorus"]["beat"], hard["sections"]["chorus"]["beat"])
        self.assertNotIn("clap", hard["sections"]["chorus"]["beat"][0])

    def test_trap_is_not_metal(self):
        words = "dark trap beat, eerie bells, heavy 808s, fast hats"
        sections = [{"name": "drop", "chords": ["Dm"] * 4, "energy": 9, "lead_role": "none", "riff": "tremolo"}]
        drop = plan(words, sections=sections, order=["drop"], bass="sliding_808")["sections"]["drop"]
        self.assertEqual(list(drop["riff"]), ["808"])
        self.assertEqual(drop["lead_role"], "sing")
        for wanted in ("trap metal", "trap with heavy guitars"):
            self.assertTrue({"chainsaw", "crunch"} & set(plan(wanted, sections=sections, order=["drop"])["sections"]["drop"]["riff"]), wanted)

    def test_a_blend_takes_from_both(self):
        song = plan("goth reggae", groove="boom_bap", bass="dub")
        self.assertEqual(kicks(song)[0], "........9.......")  # reggae's beat
        self.assertIn("flanger", song["pedals"]["guitar"])  # goth's sound
        self.assertGreater(song["character"]["dark"], .6)

    def test_the_users_settings_win(self):
        song = plan("death metal", key="G", bpm=90)
        self.assertEqual((song["key"], song["bpm"]), ("G", 90))
        self.assertEqual(plan("jazz with straight eighths", genre="Jazz")["swing"], 0)

    def test_everyday_words_are_not_genres(self):
        for text, count in (("the trap door in the old house by the jungle", 0), ("dark house music for a trap door", 1), ("house", 1), ("a drill song about rain", 1), ("sweaty funk, tight drums, late night", 1), ("a kiss on the old rock, waves and wind", 0)):
            self.assertEqual(len(menu.heard(text, "Song")), count, text)
        self.assertEqual(len(menu.heard("the trap door in the old house", "Trap")), 1)  # the model heard trap too

    def test_the_model_chooses_when_no_genre_is_named(self):
        song = plan("music for a lonely car wash", groove="heartbeat", bass="funk", color="icy")
        self.assertIn("bass_line", song["sections"]["chorus"])
        self.assertIn("reverb", song["pedals"]["lead"])

    def test_songs_in_one_style_differ_and_the_seed_repeats(self):
        beats = {json.dumps(plan("trap", seed=n)["sections"]["chorus"]["beat"]) for n in range(8)}
        self.assertGreater(len(beats), 5)
        self.assertEqual(plan("trap", seed=3), plan("trap", seed=3))

    def test_quiet_sections_are_quiet(self):
        song = plan(groove="rock", sections=[{"name": n, "chords": ["Dm"] * 4, "energy": e, "lead_role": "none"} for n, e in (("a", 1), ("b", 9))], order=["a", "b"])
        a, b = (song["sections"][n] for n in "ab")
        self.assertLess(a["level"], b["level"] - 5)
        self.assertNotIn("beat", a)
        self.assertEqual(set(a["drums"]), {"none"})


class Music(unittest.TestCase):
    def test_every_groove_bass_and_riff_plays(self):
        names = [*menu.GROOVES], [*menu.BASSLINES, *menu.PLAIN_BASS], [*menu.RIFFS], [*menu.COLORS]
        for i in range(max(map(len, names))):
            groove, bass, riff, color = (group[i % len(group)] for group in names)
            song = plan(groove=groove, bass=bass, color=color, character={"dark": .7}, order=["chorus"],
                        sections=[{"name": "chorus", "chords": ["Dm", "Eb Gm"], "energy": 9, "lead_role": "none", "riff": riff}])
            song["sections"]["chorus"] = {k: v[:2] if isinstance(v, list) and k not in ("gestures", "fills", "crashes", "beat") else v for k, v in song["sections"]["chorus"].items()}
            song["order"], song["ending"] = song["order"][:1], "stop"
            player = synth.Arranger(score.normalise(json.loads(score.to_json(song)), 1))
            player.arrange()
            self.assertTrue(player.notes, (groove, bass, riff, color))

    def test_other_meters_fill_the_bar(self):
        for meter, size in (("3/4", 12), ("5/4", 20)):
            section = plan("goth", time_signature=meter)["sections"]["chorus"]
            self.assertEqual({len(line) for bar in section["beat"] for line in bar.values()}, {size})

    def test_dark_songs_turn_minor_and_sour_notes_stay_out_of_bright_ones(self):
        major = [{"name": "a", "chords": ["C", "F", "G", "C"], "energy": 8, "lead_role": "none", "riff": "chug"}]
        raw = {"key": "C", "sections": major, "order": ["a"], "groove": "rock", "riff": "chug"}
        bright = nodes.plan_song(json.dumps({**raw, "character": {"dark": 0}}))
        dark = nodes.plan_song(json.dumps({**raw, "character": {"dark": .9}}))
        self.assertEqual((bright["key"], dark["key"]), ("C", "Cm"))
        text = lambda song: " ".join(sum(song["sections"]["a"]["riff"].values(), []))
        self.assertNotIn("Gb", text(bright) + text(bright).replace("F#", "Gb"))
        self.assertRegex(text(dark), r"Db|Gb")

    def test_the_users_abc_is_kept_note_for_note(self):
        abc = "X:1\nT:Mine\nM:4/4\nL:1/8\nQ:1/4=90\nK:G\n% verse\n" + '"G"G2B2d2B2|"C"c2e2g2e2|"D"A2d2f2d2|"G"g8|' * 2
        raw = {"groove": "one_drop", "bass": "dub", "color": "goth", "sections": [{"name": "verse", "chords": ["G"], "energy": 8}], "order": ["verse"]}
        song = nodes.finish_song(score.to_json(nodes.plan_song(json.dumps(raw), abc=abc, style="goth reggae")), "")[0]
        given, back = read_abc(abc), read_abc(nodes.package(song)[0])
        self.assertEqual([n[2] for n in given["notes"]], [n[2] for n in back["notes"]])
        self.assertEqual((song["key"], song["bpm"]), ("G", 90))
        self.assertTrue(all("bass_line" in section for section in song["sections"].values()))

    def test_a_song_without_a_melody_still_returns_a_tune_as_abc(self):
        song = plan("death metal")
        abc = nodes.package(song)[0]
        self.assertGreater(len(read_abc(abc)["notes"]), 50)


if __name__ == "__main__":
    unittest.main()
