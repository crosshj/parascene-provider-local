"use strict";

/**
 * YuE2 and ACE Music graphs show the ABC score in a PreviewAny node, so Comfy history has it
 * next to the audio. Node ids match the workflow JSON.
 */
const SCORE_NODES = {
  "text2audio-yue2": { preview: "33:14", music: "33:25" },
  "audio2audio-yue2_cover": { preview: "33:44", music: "33:25" },
  "text2audio-ace_music_flash": { preview: "12" },
  "text2audio-ace_music_flash_yue2": { preview: "12" },
  "audio2audio-ace_music_flash_cover": { preview: "12", mode: "melody" },
  "audio2audio-ace_music_flash_yue2_cover": { preview: "12", mode: "melody" },
  // Our render node shows its ABC itself: melody and chords only.
  "text2audio-score_synth": { preview: "8", mode: "melody" },
  "audio2audio-score_synth_cover": { preview: "8", mode: "melody" },
};

function scoreText(slot) {
  const raw = Array.isArray(slot?.text) ? slot.text[0] : slot?.text;
  let text = typeof raw === "string" ? raw.trim() : "";
  // PreviewAny prints a list input as JSON.
  if (/^\[\s*"/.test(text)) {
    try {
      text = String(JSON.parse(text)[0] ?? "").trim();
    } catch {
      return "";
    }
  }
  // An ABC score always has header lines such as "K:C".
  return /^[A-Z]:/m.test(text) ? text : "";
}

/**
 * @returns {{ abc: string, mode: string, source: "planned"|"supplied"|"transcribed" } | null}
 */
function extractYueScore(outputs, input, workflow) {
  const nodes = SCORE_NODES[input?.managedWorkflowId];
  if (!nodes) return null;
  const abc = scoreText(outputs?.[nodes.preview]);
  if (!abc) return null;
  const source =
    input.managedWorkflowId.startsWith("audio2audio-")
      ? "transcribed"
      : String(input.abc ?? "").trim()
        ? "supplied"
        : "planned";
  return {
    abc,
    mode: String(nodes.mode || workflow?.[nodes.music]?.inputs?.mode || "full"),
    source,
  };
}

module.exports = { extractYueScore, SCORE_NODES };
