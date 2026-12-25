"use strict";

const path = require("path");
const fs = require("fs");
const { buildAceMusicWorkflow } = require("../_ace-music.js");

const WORKFLOW_TEMPLATE = JSON.parse(
  fs.readFileSync(path.join(__dirname, "ace_music_flash.json"), "utf8"),
);

/** ACE Music V1 Flash text-to-music: ACE writes the song and performs it. */
function AceMusicFlashWorkflow(overrides = {}) {
  return buildAceMusicWorkflow(WORKFLOW_TEMPLATE, overrides);
}

module.exports = AceMusicFlashWorkflow;
