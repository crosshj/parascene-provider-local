# Score Synth

A language model writes a song as data. This node pack checks it and plays it with `numpy` and `scipy`, on the CPU, using its own synth and a bundled SoundFont. No model download and no extra Python packages: ComfyUI already includes everything it uses.

## Install

On Blue, a push is enough: the deploy restarts the managed ComfyUI, which loads `custom_nodes` from the new release. Elsewhere, copy or link this folder into ComfyUI's `custom_nodes`, then restart ComfyUI. The managed workflow also needs `qwen3.5_9b_w4a8_gptq.safetensors` in `text_encoders` (the MOSS image workflow uses the same file).

### Sampled instruments

[GeneralUser GS](https://github.com/mrbumpy409/GeneralUser-GS) 2.0.3 by S. Christian Collins ships in `soundfonts/`, with its license. It allows commercial music and use in software; the license has the author's note about sample origins. To try another bank, set `SCORE_SYNTH_SOUNDFONT` to its path.

If the file can't be read, songs still render: our own synth plays the closest sound for each sampled instrument, and the ComfyUI log says which ones.

## Nodes

| Node | What it does |
| --- | --- |
| Score Synth: Plan | Repairs the LLM's song plan, applies the user's tempo, key, length and ABC, and writes the request for the melodies. |
| Score Synth: Render | Adds the melodies and plays the song. Returns audio, cover art, ABC and tags. Also accepts a complete score, such as `songs/beyond_the_horizon.json`. |
| Save MP3 with Tags | Saves an MP3 with cover art, title, artist, genre and lyrics. Works with any audio. With Score Synth it also adds tempo, key, section chapters, the ABC, and the instruments used. |

## Files

- `score.py`: the song format, repair, key check, length fitting
- `melody.py`: writes every bar's rhythm, asks the LLM for the notes, and checks them
- `theory.py`: keys, chords and voicings
- `abc_io.py`: ABC in and out. ABC is the only score format that leaves this pack
- `midi_io.py`: writes MIDI. Not connected to any node
- `instruments.py`: every instrument a song can name, and what plays it. Add one here, then name it in node 2's instructions
- `feel.py`: humanizing: timing, loudness and phrasing. The amount comes from the song's `feel`, or from its drum kit
- `sf2.py`: plays SoundFont notes with numpy
- `synth.py`: our own synth, arrangement and mix settings (`LEVELS`, `COMPRESSION`, `WIDTH`, `DUCKING`, `LOUDNESS`)
- `master.py`: loudness, compression, stereo width and limiting
- `cover.py`, `tags.py`: cover art and ID3 tags

The LLM instructions are in `server/workflows/text2audio/score_synth.json` (nodes 2 and 6). The cover workflow, `audio2audio/score_synth_cover.js`, reuses that graph and gets its ABC from a transcription of the input audio.

Sound sources to try next: `_docs/score_synth_options.md`.

## Tests

From `custom_nodes`: `python -m unittest discover -s score_synth/tests -t .`
`test_nodes` needs `torch` and `av`, and is skipped without them.
