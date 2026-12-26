"use strict";

const { sendJson } = require("../lib/http.js");
const { ensureAuthorized } = require("./api.js");
const { hasLorasRoot } = require("../lib/lora-files.js");
const {
  loraSyncStatus,
  missingLoras,
  startLoraSync,
} = require("../lib/lora-sync.js");

/** GET /api/loras — what is installed, missing, downloading, or failed. */
function handleLorasGet(req, res) {
  if (!ensureAuthorized(req, res)) return;
  sendJson(res, 200, { folder_found: hasLorasRoot(), ...loraSyncStatus() });
}

/**
 * POST /api/loras/sync — download the catalog LoRAs that are missing.
 * The Civitai key comes in X-Civitai-Token and is never stored or logged.
 * Callers cannot name a file or URL; only the catalog decides what is fetched.
 */
function handleLorasSync(req, res) {
  if (!ensureAuthorized(req, res)) return;
  if (!hasLorasRoot()) {
    return sendJson(res, 409, { error: "The loras folder was not found on this machine." });
  }
  if (!missingLoras().length) {
    return sendJson(res, 200, { started: false, ...loraSyncStatus() });
  }
  const token = String(req.headers["x-civitai-token"] || "").trim();
  if (!/^[\w-]{8,256}$/.test(token)) {
    return sendJson(res, 400, { error: "A valid X-Civitai-Token header is required." });
  }
  const started = startLoraSync(token);
  sendJson(res, 202, { started, ...loraSyncStatus() });
}

module.exports = { handleLorasGet, handleLorasSync };
