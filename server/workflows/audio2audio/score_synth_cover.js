"use strict";

const ScoreSynthText2AudioWorkflow = require("../text2audio/score_synth.js");

// Score Synth refuses scores over five minutes, and a transcription can round up by a bar or two.
const MAX_SOURCE_SECONDS = 290;

const NODES = { trim: "40", score: "41", encoder: "43", audio: "45" };

/**
 * Score Synth cover: transcribe the input audio, then play that score in the requested style.
 * It is the text2audio graph with a transcriber where the supplied ABC would be, so the LLM
 * instructions stay in one place.
 *
 * Overrides: prompt, seed, bpm, musicKey, leadSound, inputAudioFilename.
 * The song is as long as its score. "full" also transcribes the chords, which Score Synth plays.
 */
function ScoreSynthCoverWorkflow(overrides = {}) {
  const workflow = ScoreSynthText2AudioWorkflow({
    ...overrides,
    durationSeconds: undefined,
    abcFrom: [NODES.score, 0],
  });
  workflow[NODES.audio] = {
    inputs: { audio: String(overrides.inputAudioFilename || "reference_song.mp3") },
    class_type: "LoadAudio",
    _meta: { title: "Load Audio" },
  };
  workflow[NODES.trim] = {
    inputs: { audio: [NODES.audio, 0], start_index: 0, duration: MAX_SOURCE_SECONDS },
    class_type: "TrimAudioDuration",
    _meta: { title: "Trim Audio Duration" },
  };
  workflow[NODES.encoder] = {
    inputs: { audio_encoder_name: "sheetsage2_bf16.safetensors" },
    class_type: "AudioEncoderLoader",
    _meta: { title: "Load Audio Encoder" },
  };
  workflow[NODES.score] = {
    inputs: { mode: "full", audio_encoder: [NODES.encoder, 0], audio: [NODES.trim, 0] },
    class_type: "SheetSage2AudioToABC",
    _meta: { title: "SheetSage2 Audio to ABC" },
  };
  return workflow;
}

module.exports = ScoreSynthCoverWorkflow;
