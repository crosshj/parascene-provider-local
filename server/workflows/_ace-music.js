"use strict";

/**
 * Shared patching for the ACE Music V1 Flash graphs. They all use the same ids:
 * 2 caption, 3 lyrics, 4 length, 5 seed, 6 or 41 the ABC, 7 music tokens.
 */

const { DEFAULT_MUSIC_MAX_DURATION_SECONDS } = require("./_duration.js");

const MIN_SECONDS = 15;
const MAX_SECONDS = DEFAULT_MUSIC_MAX_DURATION_SECONDS;
const AUTO_MIN_SECONDS = 30;
const INSTRUMENTAL_SECONDS = 120;
const SECONDS_PER_LINE = 5;
const SECONDS_PER_EMPTY_SECTION = 10;
const INSTRUMENTAL = "[Instrumental]";

/** The settings Comfy's node uses to write its own plan. */
const GENERATE_PLAN = {
  plan_mode: "generate",
  "plan_mode.plan_temperature": 1,
  "plan_mode.plan_top_k": 30,
  "plan_mode.plan_top_p": 0.9,
  "plan_mode.plan_repetition_penalty": 1,
  "plan_mode.plan_penalty_window": 0,
};

const isTag = (line) => /^\[[^\]]*\]$/.test(line);

/** Seconds a written score lasts, or undefined when it does not say. */
function abcSeconds(abc) {
  const text = String(abc ?? "");
  const meter = text.match(/^M:\s*(\d+)\s*\/\s*(\d+)/m);
  const tempo = text.match(/^Q:\s*(?:(\d+)\s*\/\s*(\d+)\s*=\s*)?(\d+(?:\.\d+)?)/m);
  if (!tempo) return undefined;
  const barWholes = meter ? Number(meter[1]) / Number(meter[2]) : 1;
  const beatWholes = tempo[1] ? Number(tempo[1]) / Number(tempo[2]) : 1 / 4;
  const bars = new Map();
  let voice = "";
  for (const line of text.split(/\r?\n/)) {
    const named = line.match(/^\s*(?:\[?V:\s*)([^\s\]]+)/);
    if (named) voice = named[1];
    if (/^\s*(?:[A-Za-z]:|%)/.test(line)) continue;
    const music = line.replace(/"[^"]*"/g, "").replace(/\[[A-Za-z]:[^\]]*\]/g, "");
    const count = music.split("|").filter((bar) => /[A-Ga-gzxZ]/.test(bar)).length;
    bars.set(voice, (bars.get(voice) || 0) + count);
  }
  const longest = Math.max(0, ...bars.values());
  const seconds = (longest * barWholes * 60) / (beatWholes * Number(tempo[3]));
  return Number.isFinite(seconds) && seconds > 0 ? seconds : undefined;
}

/**
 * Comfy's node writes its plan before it reads a supplied score, so the plan can
 * name another tempo or key. Say what the score says, unless the style already names a tempo.
 */
function captionForScore(caption, abc) {
  const text = String(caption ?? "").trim();
  if (!abc || /\bbpm\b/i.test(text)) return text;
  const tempo = abc.match(/^Q:\s*(?:1\/4\s*=\s*)?(\d+(?:\.\d+)?)\s*$/m);
  const meter = abc.match(/^M:\s*(\d+\/\d+)/m);
  const key = abc.match(/^K:\s*([A-G][#b]?)\s*(m(?:in(?:or)?)?|maj(?:or)?)?\s*$/im);
  const facts = [
    tempo && `${Math.round(Number(tempo[1]))} BPM`,
    meter && meter[1],
    key && `${key[1][0].toUpperCase()}${key[1].slice(1)} ${/^m(in|$)/i.test(key[2] || "") ? "minor" : "major"}`,
  ].filter(Boolean);
  return facts.length ? `${text}\n${facts.join(", ")}.` : text;
}

/** A length that leaves room for every line. Sections without words are instrumental passages. */
function lyricsSeconds(lyrics) {
  const lines = String(lyrics ?? "")
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
  if (!lines.some((line) => !isTag(line))) return INSTRUMENTAL_SECONDS;
  let seconds = 0;
  lines.forEach((line, i) => {
    if (!isTag(line)) seconds += SECONDS_PER_LINE;
    else if (!lines[i + 1] || isTag(lines[i + 1])) seconds += SECONDS_PER_EMPTY_SECTION;
  });
  return Math.max(AUTO_MIN_SECONDS, seconds);
}

/**
 * ACE writes the length into its plan and aims for it, so the cap the other
 * music models use would make nearly every song five minutes long.
 * The order is: the user's length, the source song's, the score's, the lyrics'.
 */
function resolveAceSeconds({ durationSeconds, sourceSeconds, abc, lyrics }) {
  const wanted = [durationSeconds, sourceSeconds, abcSeconds(abc)].find((n) => Number(n) > 0);
  const seconds = Math.ceil(Number(wanted ?? lyricsSeconds(lyrics)));
  return Math.min(MAX_SECONDS, Math.max(MIN_SECONDS, seconds));
}

/**
 * Patch a copy of an ACE graph.
 *
 * Overrides: prompt (caption), lyrics, seed, durationSeconds, abc, sourceSeconds,
 * inputAudioFilename. Blank or tag-only lyrics are instrumental in the model itself.
 * A supplied abc takes the place of the node that writes one.
 */
function buildAceMusicWorkflow(template, overrides = {}) {
  const workflow = JSON.parse(JSON.stringify(template));
  const lyrics = String(overrides.lyrics ?? "");
  const abc = String(overrides.abc ?? "").trim();
  const seed = Number(overrides.seed);

  if (overrides.prompt !== undefined) {
    workflow["2"].inputs.value = captionForScore(overrides.prompt, abc);
  }
  workflow["3"].inputs.value = lyrics.trim() ? lyrics : INSTRUMENTAL;
  workflow["4"].inputs.value = resolveAceSeconds({ ...overrides, abc, lyrics });
  if (Number.isInteger(seed) && seed >= 0) workflow["5"].inputs.seed = seed;
  if (overrides.inputAudioFilename && workflow["45"]) {
    workflow["45"].inputs.audio = String(overrides.inputAudioFilename);
  }
  if (abc && workflow["6"]) {
    workflow["6"] = {
      inputs: { value: abc },
      class_type: "PrimitiveStringMultiline",
      _meta: { title: "Supplied ABC" },
    };
    // The plan came from the node just replaced.
    delete workflow["7"].inputs["plan_mode.plan"];
    Object.assign(workflow["7"].inputs, GENERATE_PLAN);
  }
  return workflow;
}

module.exports = {
  buildAceMusicWorkflow,
  resolveAceSeconds,
  abcSeconds,
  captionForScore,
  lyricsSeconds,
  MIN_SECONDS,
  MAX_SECONDS,
};
