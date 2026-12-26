"use strict";

const crypto = require("crypto");
const { sendJson } = require("../lib/http.js");
const { hasLorasRoot } = require("../lib/lora-files.js");
const {
  loraSyncStatus,
  missingLoras,
  startLoraSync,
} = require("../lib/lora-sync.js");

function digest(value) {
  return crypto.createHash("sha256").update(String(value)).digest();
}

/**
 * Same key as /api, but refuses when it is unset: these routes write to disk,
 * so the provider's dev default token must never unlock them.
 */
function authorized(req, res) {
  const expected = process.env.PARASCENE_API_KEY;
  if (!expected) {
    sendJson(res, 503, { error: "PARASCENE_API_KEY is not configured" });
    return false;
  }
  const header = String(req.headers.authorization || "");
  const token = header.startsWith("Bearer ") ? header.slice(7).trim() : "";
  if (!token || !crypto.timingSafeEqual(digest(token), digest(expected))) {
    sendJson(res, 401, { error: "Unauthorized" });
    return false;
  }
  return true;
}

/** GET /api/loras — what is installed, missing, downloading, or failed. */
function handleLorasGet(req, res) {
  if (!authorized(req, res)) return;
  sendJson(res, 200, { folder_found: hasLorasRoot(), ...loraSyncStatus() });
}

/**
 * POST /api/loras/sync — download the catalog LoRAs that are missing.
 * The Civitai key comes in X-Civitai-Token and is never stored or logged.
 * Callers cannot name a file or URL; only the catalog decides what is fetched.
 */
function handleLorasSync(req, res) {
  if (!authorized(req, res)) return;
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
