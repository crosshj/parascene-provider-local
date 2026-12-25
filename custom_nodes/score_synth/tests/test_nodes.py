"""The ComfyUI nodes, wired as in the workflow. Needs torch and av, which ComfyUI has; skipped without them."""

import json
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path

try:
    import av
    import torch
except ImportError:
    av = None

from score_synth import NODE_CLASS_MAPPINGS as NODES
from score_synth.tests.test_score import CHATTY

GRAPH = Path(__file__).parents[3] / "server" / "workflows" / "text2audio" / "score_synth.json"


@unittest.skipIf(av is None, "torch and av are not installed")
class Nodes(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        fake = types.ModuleType("folder_paths")
        fake.get_output_directory = lambda: self.folder.name
        fake.get_save_image_path = lambda prefix, out: (out, Path(prefix).name, 1, "audio", prefix)
        sys.modules["folder_paths"] = fake
        self.addCleanup(sys.modules.pop, "folder_paths")

    def test_graph_matches_the_nodes(self):
        for node in json.loads(GRAPH.read_text()).values():
            if node["class_type"] in NODES:
                spec = NODES[node["class_type"]].INPUT_TYPES()
                self.assertLessEqual(set(node["inputs"]), {*spec["required"], *spec.get("optional", {})})
                self.assertLessEqual(set(spec["required"]), set(node["inputs"]))

    def test_run_the_graph(self):
        replies = iter([CHATTY, '{"verse": ["D5:1 F5:1 A5:2"]}'])
        ran = {}
        for id, node in sorted(json.loads(GRAPH.read_text()).items(), key=lambda n: int(n[0])):
            inputs = {k: ran[v[0]][v[1]] if isinstance(v, list) else v for k, v in node["inputs"].items()
                      if not (isinstance(v, list) and v[0] == "1")}
            kind = node["class_type"]
            if kind == "TextGenerate":
                ran[id] = (next(replies),)
            elif kind == "PrimitiveStringMultiline":
                ran[id] = (inputs["value"],)
            elif kind in NODES:
                node_class = NODES[kind]
                out = getattr(node_class(), node_class.FUNCTION)(**inputs)
                ran[id] = out if isinstance(out, tuple) else out.get("result", ())
                last = out
                if kind == "ScoreSynthRender":
                    self.assertRegex(out["ui"]["text"][0], re.compile("^K:Dm$", re.M))
                    self.assertIn("T:Rain on Glass", out["ui"]["text"][0])
                    self.assertEqual(ran[id][0]["waveform"].shape[:2], (1, 2))
                    self.assertEqual(ran[id][1].shape, (1, 1024, 1024, 3))
        saved = last["ui"]["audio"][0]
        self.assertEqual(saved, {"filename": "ScoreSynth_00001_.mp3", "subfolder": "audio", "type": "output"})
        with av.open(str(Path(self.folder.name) / saved["filename"])) as mp3:
            tags = {k.lower(): v for k, v in mp3.metadata.items()}
            self.assertEqual((tags["title"], tags["artist"], tags["genre"], tags["tbpm"]), ("Rain on Glass", "Parascene", "Lo-fi", "156"))  # the graph's request says metal
            self.assertEqual(len(mp3.streams.video), 1)  # the cover
            self.assertGreater(mp3.duration / 1e6, 60)
        self.assertEqual([file.name for file in Path(self.folder.name).iterdir()], ["ScoreSynth_00001_.mp3"])

    def test_save_works_for_any_audio(self):
        audio = {"waveform": torch.zeros(1, 1, 22050), "sample_rate": 22050}
        cover = torch.rand(1, 300, 500, 3)
        out = NODES["SaveMP3WithTags"]().save(audio, "audio/x", "192k", cover=cover, title="Hi", genre=" ")
        with av.open(str(Path(self.folder.name) / out["ui"]["audio"][0]["filename"])) as mp3:
            self.assertEqual(mp3.metadata["title"], "Hi")
            self.assertEqual((mp3.streams.video[0].width, mp3.streams.video[0].height), (300, 300))


if __name__ == "__main__":
    unittest.main()
