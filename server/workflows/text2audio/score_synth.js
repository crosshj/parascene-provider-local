"use strict";

const path = require("path");
const fs = require("fs");

const WORKFLOW_TEMPLATE = JSON.parse(
  fs.readFileSync(path.join(__dirname, "score_synth.json"), "utf8"),
);

const NODES = { request: "3", planner: "4", plan: "5", melodist: "7", render: "8", requestWithScore: "10" };

/** What the first LLM pass is asked for. */
function songRequest({ prompt, durationSeconds, bpm, musicKey, abc, abcFrom }) {
  const lines = [`SONG REQUEST: ${String(prompt ?? "").trim()}`];
  if (bpm) lines.push(`TEMPO: exactly ${bpm} BPM`);
  if (abc || abcFrom) {
    lines.push(
      "",
      "The melody and chords are already written, in the ABC below. Do not change them.",
      "Plan only the arrangement: feeling, groove, bass, color, character and sounds, then energy, riff, keys, pad and gestures for each section.",
      "Name your sections after the sections in the ABC. Still fill in \"chords\" with one bar per section.",
      "",
      abc,
    );
    return lines.join("\n");
  }
  if (musicKey) lines.push(`KEY: exactly ${musicKey}`);
  const seconds = durationSeconds;
  if (!seconds) {
    lines.push('LENGTH: a full song of 2 to 3 minutes. List enough sections in "order" to fill it: verses, choruses and a bridge.');
    return lines.join("\n");
  }
  lines.push(
    bpm
      ? `LENGTH: about ${seconds} seconds, which is ${Math.max(4, Math.round((seconds * bpm) / 240))} bars of 4/4 in total, counting repeats`
      : `LENGTH: about ${seconds} seconds, counting repeats (total bars of 4/4 = ${seconds} x bpm / 240)`,
  );
  return lines.join("\n");
}

/**
 * Score Synth: an LLM writes a score, and our node plays it.
 *
 * Overrides: prompt, seed, durationSeconds, bpm, musicKey, leadSound, abc.
 * abcFrom is a node output that has the ABC, for a score only known while the graph runs.
 * Two LLM passes: the plan (sections, chords, parts), then the melodies.
 * ABC supplies the melody and chords, so it drops the second pass.
 */
function ScoreSynthText2AudioWorkflow(overrides = {}) {
  const workflow = JSON.parse(JSON.stringify(WORKFLOW_TEMPLATE));
  const seed = Number.isInteger(overrides.seed) && overrides.seed >= 0 ? overrides.seed : 0;
  const { abcFrom } = overrides;
  const abc = abcFrom ? "" : String(overrides.abc ?? "").trim();

  workflow[NODES.request].inputs.value = songRequest({ ...overrides, abc });
  Object.assign(workflow[NODES.plan].inputs, {
    style: String(overrides.prompt ?? "").trim(),
    seconds: overrides.durationSeconds || 0, // 0 = the song decides
    bpm: overrides.bpm || 0,
    key: overrides.musicKey || "",
    lead_sound: overrides.leadSound || "auto",
    abc: abcFrom || abc,
    seed,
  });
  workflow[NODES.render].inputs.seed = seed;
  for (const id of [NODES.planner, NODES.melodist]) {
    workflow[id].inputs["sampling_mode.seed"] = seed;
  }
  if (abcFrom) {
    workflow[NODES.requestWithScore] = {
      inputs: { string_a: [NODES.request, 0], string_b: abcFrom, delimiter: "" },
      class_type: "StringConcatenate",
      _meta: { title: "Song request with the score" },
    };
    workflow[NODES.planner].inputs.prompt = [NODES.requestWithScore, 0];
  }
  if (abc || abcFrom) {
    delete workflow[NODES.render].inputs.melodies;
    delete workflow[NODES.melodist];
    delete workflow["6"];
  }
  return workflow;
}

module.exports = ScoreSynthText2AudioWorkflow;
