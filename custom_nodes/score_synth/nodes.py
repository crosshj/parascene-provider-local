"""ComfyUI nodes: plan a song, play it, and save a tagged MP3."""

import datetime
import io
import json
import os

from .abc_io import apply_abc, read_abc, write_abc
from .cover import draw_cover
from .feel import amount, default_swing
from .instruments import find_bank
from .menu import cook
from .melody import lead_request, merge_leads
from .score import (
    ScoreError, bar_seconds, extract_json, fit_length, lengthen, natural_length, normalise,
    rekey, settle_key, timeline, to_json, total_bars,
)
from .tags import tag_mp3
from .theory import parse_key

AUTO = "auto"

# Used when the user supplied ABC and the language model's reply was unusable.
PLAIN_ARRANGEMENT = {
    "sections": [
        {"name": "intro", "chords": ["C"], "drums": "none", "keys": "ballad", "bass": "long", "pad": 0.2},
        {"name": "verse", "chords": ["C"], "drums": "soft", "keys": "block", "bass": "long", "pad": 0.1},
        {"name": "chorus", "chords": ["C"], "drums": "rock", "keys": "block", "bass": "8", "pad": 0.2, "arp": 0.12},
        {"name": "bridge", "chords": ["C"], "drums": "half", "keys": "ballad", "bass": "long", "pad": 0.2},
        {"name": "outro", "chords": ["C"], "drums": "none", "keys": "ballad", "bass": "long", "pad": 0.2},
    ],
}


def plan_song(text, seconds=0, bpm=0, key="", lead_sound=AUTO, abc="", seed=0, style=""):
    """LLM text -> a checked song without melodies (unless they came from ABC)."""
    given = str(abc or "").strip()
    try:
        raw = extract_json(text)
        if given:  # the chords come from the ABC, so the LLM may leave them out
            for section in raw.get("sections") if isinstance(raw.get("sections"), list) else []:
                if isinstance(section, dict) and not section.get("chords"):
                    section["chords"] = ["C"]
        song = normalise(raw, seed)
    except ScoreError:
        if not given:
            raise
        song = normalise(PLAIN_ARRANGEMENT, seed)
    if bpm:
        song["bpm"] = int(max(50, min(220, bpm)))
    if lead_sound and lead_sound != AUTO:
        song["sounds"]["lead"] = lead_sound
    if given:
        # The user's notes win. Only the arrangement comes from the LLM.
        song = apply_abc(song, read_abc(abc))
        if bpm:
            song["bpm"] = int(max(50, min(220, bpm)))
        wanted = parse_key(key)
        if wanted:
            up = (wanted.tonic - parse_key(song["key"]).tonic + 6) % 12 - 6
            for entry in song["order"]:
                entry["shift"] = up
        if total_bars(song) * bar_seconds(song) > 300:
            raise ScoreError("The ABC is longer than 5 minutes at this tempo.")
        song["fit_octave"] = True  # the notes are the user's, so the player finds the instrument's octave
        return cook(song, style, fixed_bpm=bool(bpm or read_abc(abc)["bpm"]), fixed_key=True)
    song = settle_key(song)
    if song["swing"] < .1:
        song["swing"] = default_swing(song["genre"], style)
    if not seconds or seconds >= 60:
        song = lengthen(song)
    if parse_key(key):
        song = rekey(song, parse_key(key))
    song = cook(song, style, fixed_bpm=bool(bpm), fixed_key=bool(parse_key(key)))  # sets the tempo, so it comes before the length
    return fit_length(song, seconds or natural_length(song))


def finish_song(plan, leads_text="", seed=0):
    """Add the LLM's melodies to a plan. Returns (song, sections that got a fallback melody)."""
    song = normalise(json.loads(plan), seed)
    try:
        leads = extract_json(leads_text) if str(leads_text or "").strip() else {}
    except ScoreError:
        leads = {}
    return merge_leads(song, leads, seed)


def package(song, cover_jpeg=None):
    """The ABC and the MP3 tags. ABC is the only score format that leaves this pack."""
    chapters, at = [], 0
    for _bar, name, _shift, section in timeline(song):
        end = at + len(section["chords"]) * bar_seconds(song) / section.get("tempo", 1)
        chapters.append((at, end, name.replace("_", " ").title()))
        at = end
    abc = write_abc(song)
    key = parse_key(song["key"]).transposed(song["order"][0].get("shift", 0))
    return abc, {
        "title": song["title"], "genre": song["genre"], "bpm": song["bpm"], "key": key.names[key.tonic] + ("m" if key.minorish else ""),  # the tag allows only this form
        "custom": {"ABC": abc, "Instruments": ", ".join(f"{part}: {name}" for part, name in song["sounds"].items()),
                   "Swing": f"{song['swing']:g}", "Feel": f"{song['feel']} ({amount(song):g})",
                   "SoundFont": os.path.basename(find_bank() or "none")}, "chapters": chapters,
        **({"cover": cover_jpeg} if cover_jpeg else {}),
    }


def jpeg(image, quality=88):
    out = io.BytesIO()
    image.convert("RGB").save(out, "JPEG", quality=quality)
    return out.getvalue()


class ScoreSynthPlan:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "text": ("STRING", {"forceInput": True, "tooltip": "Song plan JSON from the language model."}),
                "style": ("STRING", {"default": "", "multiline": True, "tooltip": "What the user asked for."}),
                "seconds": ("INT", {"default": 0, "min": 0, "max": 300, "tooltip": "Target length. 0 = a full song, as long as the plan makes it."}),
                "bpm": ("INT", {"default": 0, "min": 0, "max": 220, "tooltip": "0 = let the language model choose."}),
                "key": ("STRING", {"default": "", "tooltip": "Such as 'F#m'. Empty = let the language model choose."}),
                "lead_sound": ((AUTO, "saw", "square", "soft", "pluck", "bell", "keys"),),
                "abc": ("STRING", {"default": "", "multiline": True, "tooltip": "Optional. Uses this melody and these chords."}),
                "seed": ("INT", {"default": 0, "min": 0, "max": 0xFFFFFFFF}),
            }
        }

    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("plan", "melody_request")
    FUNCTION = "plan"
    CATEGORY = "audio/score synth"
    DESCRIPTION = "Checks and repairs a song plan, fits it to a length, and writes the request for its melodies."

    def plan(self, text, style, seconds, bpm, key, lead_sound, abc, seed):
        song = plan_song(text, seconds, bpm, key, lead_sound, abc, seed, style)
        return to_json(song), lead_request(song, style)


class ScoreSynthRender:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "plan": ("STRING", {"forceInput": True, "tooltip": "A plan, or a complete score in JSON."}),
                "seed": ("INT", {"default": 0, "min": 0, "max": 0xFFFFFFFF}),
            },
            "optional": {
                "melodies": ("STRING", {"forceInput": True, "tooltip": "Melody JSON from the language model."}),
            },
        }

    RETURN_TYPES = ("AUDIO", "IMAGE", "MP3_TAGS", "STRING")
    RETURN_NAMES = ("audio", "cover", "tags", "abc")
    FUNCTION = "render"
    CATEGORY = "audio/score synth"
    OUTPUT_NODE = True
    DESCRIPTION = "Plays a score on the CPU. Also returns cover art, ABC, and tags for Save MP3 with Tags."

    def render(self, plan, seed, melodies=""):
        import numpy as np
        import torch

        from .synth import render

        song, filled = finish_song(plan, melodies, seed)
        if filled:
            print(f"[score_synth] fallback melody used for: {', '.join(filled)}")
        samples, notes = render(song)
        art = draw_cover(song, notes)
        abc, tags = package(song)
        audio = {"waveform": torch.from_numpy(samples.T.copy()).float().unsqueeze(0), "sample_rate": 44100}
        image = torch.from_numpy(np.asarray(art, dtype=np.float32) / 255.0).unsqueeze(0)
        return {"ui": {"text": (abc,)}, "result": (audio, image, tags, abc)}


def encode_mp3(waveform, sample_rate, quality):
    """waveform: float array (channels, samples). Same encoder settings as ComfyUI's own MP3 node."""
    import av
    import numpy as np

    out = io.BytesIO()
    layout = "mono" if waveform.shape[0] == 1 else "stereo"
    with av.open(out, mode="w", format="mp3") as container:
        stream = container.add_stream("libmp3lame", rate=sample_rate, layout=layout)
        if quality == "V0":
            stream.codec_context.qscale = 1
        else:
            stream.bit_rate = int(quality.rstrip("k")) * 1000
        interleaved = np.ascontiguousarray(waveform[:2].T, dtype=np.float32).reshape(1, -1)
        frame = av.AudioFrame.from_ndarray(interleaved, format="flt", layout=layout)
        frame.sample_rate = sample_rate
        frame.pts = 0
        container.mux(stream.encode(frame))
        container.mux(stream.encode(None))
    return out.getvalue()


class SaveMP3WithTags:
    @classmethod
    def INPUT_TYPES(cls):
        line = lambda tip: ("STRING", {"default": "", "tooltip": tip})
        return {
            "required": {
                "audio": ("AUDIO",),
                "filename_prefix": ("STRING", {"default": "audio/song"}),
                "quality": (("V0", "320k", "256k", "192k", "128k"),),
            },
            "optional": {
                "cover": ("IMAGE", {"tooltip": "Cover art. Cropped to a square."}),
                "title": line("Overrides the title in tags."),
                "artist": line("Artist name."),
                "album": line("Album name."),
                "genre": line("Overrides the genre in tags."),
                "comment": line("Any note to keep with the file."),
                "lyrics": ("STRING", {"default": "", "multiline": True}),
                "tags": ("MP3_TAGS", {"tooltip": "From Score Synth: tempo, key, chapters and ABC."}),
            },
        }

    RETURN_TYPES = ()
    FUNCTION = "save"
    CATEGORY = "audio"
    OUTPUT_NODE = True
    DESCRIPTION = "Saves an MP3 with cover art and other tags. Works with any audio, not only Score Synth."

    def save(self, audio, filename_prefix, quality, cover=None, tags=None, **text):
        import folder_paths

        fields = dict(tags or {})
        fields.update({name: value.strip() for name, value in text.items() if value and value.strip()})
        fields.setdefault("year", str(datetime.date.today().year))
        if cover is not None:
            fields["cover"] = self.square_jpeg(cover)
        folder, name, counter, subfolder, _ = folder_paths.get_save_image_path(
            filename_prefix, folder_paths.get_output_directory())
        saved = []
        for waveform in audio["waveform"].cpu():
            data = tag_mp3(encode_mp3(waveform.numpy(), int(audio["sample_rate"]), quality), **fields)
            filename = f"{name}_{counter:05}_.mp3"
            with open(os.path.join(folder, filename), "wb") as file:
                file.write(data)
            saved.append({"filename": filename, "subfolder": subfolder, "type": "output"})
            counter += 1
        return {"ui": {"audio": saved}}

    @staticmethod
    def square_jpeg(cover):
        from PIL import Image

        pixels = (cover[0].cpu().numpy()[..., :3] * 255).clip(0, 255).astype("uint8")
        image = Image.fromarray(pixels)
        side = min(image.size)
        left, top = (image.width - side) // 2, (image.height - side) // 2
        image = image.crop((left, top, left + side, top + side))
        return jpeg(image.resize((1024, 1024), Image.LANCZOS) if side > 1024 else image)


NODE_CLASS_MAPPINGS = {
    "ScoreSynthPlan": ScoreSynthPlan,
    "ScoreSynthRender": ScoreSynthRender,
    "SaveMP3WithTags": SaveMP3WithTags,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "ScoreSynthPlan": "Score Synth: Plan",
    "ScoreSynthRender": "Score Synth: Render",
    "SaveMP3WithTags": "Save MP3 with Tags",
}
