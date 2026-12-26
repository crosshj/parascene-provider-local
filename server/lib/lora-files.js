"use strict";

const fs = require("fs");
const path = require("path");
const { MODELS_BASE } = require("../configs/model-dirs-config.js");
const { listPublicLoras } = require("../configs/lora-catalog.js");

/** Comfy's loras folder. Read per call so tests can point it at a temp folder. */
function lorasRoot() {
  return process.env.LORAS_ROOT || path.join(MODELS_BASE, "loras");
}

function hasLorasRoot() {
  return fs.existsSync(lorasRoot());
}

/** Catalog paths use Windows separators because Comfy wants them that way. */
function loraFilePath(entry) {
  return path.join(lorasRoot(), ...entry.file.split("\\"));
}

function isLoraInstalled(entry) {
  try {
    return fs.statSync(loraFilePath(entry)).size > 0;
  } catch {
    return false;
  }
}

/**
 * Whether a request may use the LoRA. When the whole loras folder is missing
 * (a dev machine, or a wrong path) nothing can be known, so nothing is hidden.
 */
function isLoraUsable(entry) {
  return !hasLorasRoot() || isLoraInstalled(entry);
}

function listUsablePublicLoras() {
  return listPublicLoras(isLoraUsable);
}

module.exports = {
  hasLorasRoot,
  isLoraInstalled,
  isLoraUsable,
  listUsablePublicLoras,
  loraFilePath,
  lorasRoot,
};
