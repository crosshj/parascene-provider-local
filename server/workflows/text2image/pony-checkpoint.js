"use strict";

const path = require("path");
const { applyModelLoraStack } = require("../_lora-stack.js");
const fs = require("fs");
const WORKFLOW_TEMPLATE = JSON.parse(
  fs.readFileSync(path.join(__dirname, "pony-checkpoint.json"), "utf8"),
);

function toPositiveInt(value, fallback) {
  const n = Number(value);
  return Number.isFinite(n) && n > 0 ? Math.floor(n) : fallback;
}

function toNumber(value, fallback) {
  const n = Number(value);
  return Number.isFinite(n) ? n : fallback;
}

function cloneBaseWorkflow() {
  return JSON.parse(JSON.stringify(WORKFLOW_TEMPLATE));
}

function PonyWorkflow(overrides = {}) {
  const workflow = cloneBaseWorkflow();
  if (overrides.modelFile) {
    const group = overrides.comfyCheckpointGroup || "pony";
    workflow["30"].inputs.ckpt_name = group + "\\" + overrides.modelFile;
  }
  workflow["6"].inputs.text = overrides.prompt || "";
  workflow["33"].inputs.text = overrides.negativePrompt || "";
  if (overrides.seed !== undefined) {
    workflow["31"].inputs.seed = toPositiveInt(
      overrides.seed,
      workflow["31"].inputs.seed,
    );
  }
  if (overrides.steps !== undefined) {
    workflow["31"].inputs.steps = toPositiveInt(
      overrides.steps,
      workflow["31"].inputs.steps,
    );
  }
  if (overrides.cfg !== undefined) {
    workflow["31"].inputs.cfg = toNumber(
      overrides.cfg,
      workflow["31"].inputs.cfg,
    );
  }
  if (overrides.width !== undefined) {
    workflow["27"].inputs.width = toPositiveInt(
      overrides.width,
      workflow["27"].inputs.width,
    );
  }
  if (overrides.height !== undefined) {
    workflow["27"].inputs.height = toPositiveInt(
      overrides.height,
      workflow["27"].inputs.height,
    );
  }
  applyModelLoraStack(workflow, overrides.loras);
  return workflow;
}

module.exports = PonyWorkflow;
