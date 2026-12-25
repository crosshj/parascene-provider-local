"use strict";

const path = require("path");
const fs = require("fs");
const { buildAceMusicWorkflow } = require("../_ace-music.js");

const WORKFLOW_TEMPLATE = JSON.parse(
  fs.readFileSync(path.join(__dirname, "ace_music_flash_cover.json"), "utf8"),
);

/** Music cover: SheetSage2 transcribes the melody, ACE writes a new song on it, ACE performs it. */
function AceMusicFlashCoverWorkflow(overrides = {}) {
  return buildAceMusicWorkflow(WORKFLOW_TEMPLATE, overrides);
}

module.exports = AceMusicFlashCoverWorkflow;
