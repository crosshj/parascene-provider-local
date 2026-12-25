"use strict";

/** Options for the ACE Music V1 Flash audio models. */

const { MIN_SECONDS, MAX_SECONDS } = require("../workflows/_ace-music.js");

// Comfy cuts the caption and lyrics, with their headings, at 4096 characters
// and says nothing. The end of the song would go missing.
const MAX_TEXT = 4060;

/** The model license asks every API that offers it to show this name and address. */
const ACE_MUSIC_CREDIT = "ACE Music (https://acemusic.ai)";

const ACE_MUSIC_FIELDS = {
  duration_seconds: {
    label: "Length (seconds)",
    type: "number",
    required: false,
    min: MIN_SECONDS,
    max: MAX_SECONDS,
    step: 1,
    description:
      "Target length. Songs can end a little early. Leave empty to match the source song, the ABC or the lyrics.",
  },
};

const isAceMusic = (presetKey) => String(presetKey).startsWith("ace_music_flash");

/** Validate before the job queues, so a bad value fails right away. */
function resolveAceMusicArgs(body) {
  const out = {};
  const raw = body.duration_seconds ?? body.durationSeconds ?? body.duration;
  if (raw !== undefined && raw !== null && String(raw).trim() !== "") {
    const seconds = Number(raw);
    if (!Number.isFinite(seconds) || seconds < MIN_SECONDS || seconds > MAX_SECONDS) {
      throw new Error(`Length must be between ${MIN_SECONDS} and ${MAX_SECONDS}.`);
    }
    out.durationSeconds = Math.round(seconds);
  }
  const length = [...String(body.prompt ?? "").trim(), ...String(body.lyrics ?? "").trim()].length;
  if (length > MAX_TEXT) {
    throw new Error(
      `ACE Music reads up to ${MAX_TEXT} characters of style and lyrics together. This has ${length}.`,
    );
  }
  return out;
}

module.exports = { ACE_MUSIC_CREDIT, ACE_MUSIC_FIELDS, isAceMusic, resolveAceMusicArgs };
