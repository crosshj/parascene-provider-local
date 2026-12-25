"use strict";

/** Options for the Score Synth models. The engine is custom_nodes/score_synth. */

const MIN_SECONDS = 15;
const MAX_SECONDS = 300;
const MIN_BPM = 50;
const MAX_BPM = 220;
const AUTO = "auto";

const LEAD_SOUNDS = [
  { label: "Auto", value: AUTO },
  { label: "Bright synth", value: "saw" },
  { label: "Chiptune", value: "square" },
  { label: "Soft flute", value: "soft" },
  { label: "Plucked string", value: "pluck" },
  { label: "Bell", value: "bell" },
  { label: "Electric piano", value: "keys" },
];

const TONICS = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"];
const KEYS = [
  { label: "Auto", value: AUTO },
  ...TONICS.map((note) => ({ label: `${note} major`, value: note })),
  ...TONICS.map((note) => ({ label: `${note} minor`, value: `${note}m` })),
];

const SCORE_SYNTH_FIELDS = {
  duration_seconds: {
    label: "Length (seconds)",
    type: "number",
    required: false,
    min: MIN_SECONDS,
    max: MAX_SECONDS,
    step: 1,
    description: "Approximate length. Sections are kept whole. Leave empty for a full song, about 2 to 3.5 minutes.",
  },
  bpm: {
    label: "Tempo (BPM)",
    type: "number",
    required: false,
    min: MIN_BPM,
    max: MAX_BPM,
    step: 1,
    description: "Leave empty to let the song decide.",
  },
  key: {
    label: "Key",
    type: "select",
    required: false,
    default: AUTO,
    options: KEYS,
  },
  lead_sound: {
    label: "Lead sound",
    type: "select",
    required: false,
    default: AUTO,
    options: LEAD_SOUNDS,
  },
};

/** A cover is as long as the song it follows. */
const { duration_seconds: _length, ...SCORE_SYNTH_COVER_FIELDS } = SCORE_SYNTH_FIELDS;

function optionalNumber(value, label, min, max) {
  if (value === undefined || value === null || String(value).trim() === "") return undefined;
  const n = Number(value);
  if (!Number.isFinite(n) || n < min || n > max) {
    throw new Error(`${label} must be between ${min} and ${max}.`);
  }
  return Math.round(n);
}

function optionalChoice(value, label, options) {
  const chosen = String(value ?? "").trim();
  if (!chosen || chosen === AUTO) return undefined;
  if (!options.some((option) => option.value === chosen)) {
    throw new Error(`Unknown ${label} "${chosen}".`);
  }
  return chosen;
}

/** Validate before the job queues, so a bad value fails right away. */
function resolveScoreSynthArgs(body) {
  const out = {
    durationSeconds: optionalNumber(
      body.duration_seconds ?? body.durationSeconds ?? body.duration,
      "Length",
      MIN_SECONDS,
      MAX_SECONDS,
    ),
    bpm: optionalNumber(body.bpm, "Tempo", MIN_BPM, MAX_BPM),
    musicKey: optionalChoice(body.key, "key", KEYS),
    leadSound: optionalChoice(body.lead_sound, "lead sound", LEAD_SOUNDS),
  };
  const abc = String(body.abc ?? "").trim();
  if (abc) {
    if (!/^\s*K:\s*\S/m.test(abc)) {
      throw new Error('The ABC needs a key line, such as "K:Em".');
    }
    out.abc = abc;
  }
  return Object.fromEntries(
    Object.entries(out).filter(([, value]) => value !== undefined),
  );
}

module.exports = { SCORE_SYNTH_FIELDS, SCORE_SYNTH_COVER_FIELDS, KEYS, LEAD_SOUNDS, resolveScoreSynthArgs };
