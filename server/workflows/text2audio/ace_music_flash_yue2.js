"use strict";

const path = require("path");
const fs = require("fs");
const { buildAceMusicWorkflow } = require("../_ace-music.js");

const WORKFLOW_TEMPLATE = JSON.parse(
  fs.readFileSync(path.join(__dirname, "ace_music_flash_yue2.json"), "utf8"),
);

/** ACE Music V1 Flash writes the song and YuE2 turns its music tokens into sound. */
function AceMusicFlashYue2Workflow(overrides = {}) {
  return buildAceMusicWorkflow(WORKFLOW_TEMPLATE, overrides);
}

module.exports = AceMusicFlashYue2Workflow;
