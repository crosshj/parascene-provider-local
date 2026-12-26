"use strict";

const crypto = require("crypto");
const fs = require("fs");
const path = require("path");
const { Readable, Transform } = require("stream");
const { pipeline } = require("stream/promises");
const { LORA_CATALOG } = require("../configs/lora-catalog.js");
const { isLoraInstalled, loraFilePath } = require("./lora-files.js");

const CIVITAI_DOWNLOAD = "https://civitai.com/api/download/models/";
const MAX_REDIRECTS = 5;
const MAX_ATTEMPTS = 3;
const RETRY_DELAY_MS = 5_000;
const STALL_TIMEOUT_MS = 60_000;

/** Progress and failures for this process. Installed or missing comes from disk. */
const progress = new Map();
let running = null;

class PermanentError extends Error {}

/**
 * Open the file on Civitai. The key goes to Civitai only: redirects are followed
 * by hand so the storage host never receives it. Errors never include URLs,
 * because the redirect target is a signed link.
 */
async function openDownload(versionId, token, signal) {
  let url = new URL(CIVITAI_DOWNLOAD + versionId);
  const civitai = url.origin;
  for (let hop = 0; hop <= MAX_REDIRECTS; hop += 1) {
    if (url.protocol !== "https:") {
      throw new PermanentError("Download was redirected to an insecure address.");
    }
    const res = await fetch(url, {
      redirect: "manual",
      signal,
      headers: url.origin === civitai ? { Authorization: `Bearer ${token}` } : {},
    });
    const location = res.headers.get("location");
    if (res.status >= 300 && res.status < 400 && location) {
      await res.body?.cancel();
      url = new URL(location, url);
      continue;
    }
    if (res.status === 401 || res.status === 403) {
      await res.body?.cancel();
      throw new PermanentError(`Civitai refused the download (HTTP ${res.status}). Check the API key.`);
    }
    if (!res.ok || !res.body) {
      await res.body?.cancel();
      throw new Error(`Download failed (HTTP ${res.status}).`);
    }
    if (String(res.headers.get("content-type")).includes("text/html")) {
      await res.body.cancel();
      throw new PermanentError("Civitai returned a web page instead of the file. Check the API key.");
    }
    return res;
  }
  throw new PermanentError("Too many redirects.");
}

async function download(entry, token, state) {
  const dest = loraFilePath(entry);
  const part = `${dest}.part`;
  const abort = new AbortController();
  let stall;
  const touch = () => {
    clearTimeout(stall);
    stall = setTimeout(
      () => abort.abort(new Error("Download stalled.")),
      STALL_TIMEOUT_MS,
    );
  };
  try {
    touch();
    const res = await openDownload(entry.source.civitaiVersionId, token, abort.signal);
    state.bytes = 0;
    state.total_bytes = Number(res.headers.get("content-length")) || null;
    const hash = crypto.createHash("sha256");
    const meter = new Transform({
      transform(chunk, _encoding, done) {
        touch();
        hash.update(chunk);
        state.bytes += chunk.length;
        done(null, chunk);
      },
    });
    fs.mkdirSync(path.dirname(dest), { recursive: true });
    await pipeline(Readable.fromWeb(res.body), meter, fs.createWriteStream(part), {
      signal: abort.signal,
    });
    if (hash.digest("hex") !== entry.source.sha256) {
      throw new Error("Checksum did not match, so the file was discarded.");
    }
    fs.renameSync(part, dest);
  } catch (err) {
    fs.rmSync(part, { force: true });
    throw abort.signal.aborted ? abort.signal.reason : err;
  } finally {
    clearTimeout(stall);
  }
}

async function install(entry, token, retryDelayMs) {
  const state = progress.get(entry.id);
  for (let attempt = 1; ; attempt += 1) {
    state.state = "downloading";
    state.error = null;
    try {
      await download(entry, token, state);
      progress.delete(entry.id);
      console.log(`[loras] installed ${entry.id}`);
      return;
    } catch (err) {
      state.error = err.message;
      console.warn(`[loras] ${entry.id} attempt ${attempt} failed: ${err.message}`);
      if (err instanceof PermanentError || attempt >= MAX_ATTEMPTS) {
        state.state = "failed";
        return;
      }
      await new Promise((resolve) => setTimeout(resolve, retryDelayMs * attempt));
    }
  }
}

function missingLoras() {
  return LORA_CATALOG.filter((entry) => !isLoraInstalled(entry));
}

/**
 * Download every catalog LoRA that is not on disk, one at a time.
 * Returns false when a sync is already running. The token lives only in this run.
 */
function startLoraSync(token, { retryDelayMs = RETRY_DELAY_MS } = {}) {
  if (running) return false;
  const queue = missingLoras();
  progress.clear();
  for (const entry of queue) {
    progress.set(entry.id, { state: "queued", bytes: 0, total_bytes: null, error: null });
  }
  running = (async () => {
    for (const entry of queue) await install(entry, token, retryDelayMs);
  })()
    .catch((err) => console.error(`[loras] sync stopped: ${err.message}`))
    .finally(() => {
      running = null;
    });
  return true;
}

function loraSyncStatus() {
  return {
    syncing: Boolean(running),
    loras: LORA_CATALOG.map((entry) => ({
      id: entry.id,
      label: entry.label,
      ...(isLoraInstalled(entry)
        ? { state: "installed" }
        : progress.get(entry.id) || { state: "missing" }),
    })),
  };
}

module.exports = {
  loraSyncStatus,
  missingLoras,
  startLoraSync,
  waitForLoraSync: () => running || Promise.resolve(),
};
