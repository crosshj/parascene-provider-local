"use strict";

const fs = require("fs/promises");
const path = require("path");

const LEVEL_RANK = { debug: 10, info: 20, warn: 30, error: 40 };
const CHUNK_BYTES = 1024 * 1024;

/** "15m", "2h", "1d", or anything Date.parse accepts. */
function parseLogTime(raw, now = Date.now()) {
  const s = String(raw ?? "").trim();
  if (!s) return null;
  const rel = /^(\d+)\s*([smhd])$/i.exec(s);
  if (rel) {
    const unit = { s: 1e3, m: 6e4, h: 36e5, d: 864e5 }[rel[2].toLowerCase()];
    return now - Number(rel[1]) * unit;
  }
  const t = Date.parse(s);
  return Number.isFinite(t) ? t : null;
}

function parseLogQuery(query = {}) {
  const limit = Math.min(
    2000,
    Math.max(1, Number.parseInt(String(query.limit ?? ""), 10) || 200),
  );
  const level = String(query.level || "").toLowerCase();
  return {
    since: parseLogTime(query.since),
    until: parseLogTime(query.until),
    minLevel: LEVEL_RANK[level] || 0,
    event: String(query.event || ""),
    q: String(query.q || "").toLowerCase(),
    limit,
  };
}

function entryTime(entry) {
  const t = Date.parse(entry?.timestamp || entry?.time || "");
  return Number.isFinite(t) ? t : null;
}

function parseLine(line) {
  try {
    const entry = JSON.parse(line);
    if (entry && typeof entry === "object") return entry;
  } catch {
    // plain-text line (e.g. cloudflared)
  }
  return { msg: line };
}

/** Lines of one file from the end, newest first, without loading the whole file. */
async function* linesFromEnd(file, budget) {
  let handle;
  try {
    handle = await fs.open(file, "r");
  } catch {
    return;
  }
  try {
    let pos = (await handle.stat()).size;
    let carry = "";
    while (pos > 0 && budget.bytes > 0) {
      const len = Math.min(CHUNK_BYTES, pos);
      pos -= len;
      budget.bytes -= len;
      const buf = Buffer.alloc(len);
      await handle.read(buf, 0, len, pos);
      const parts = (buf.toString("utf8") + carry).split("\n");
      carry = parts.shift() ?? "";
      for (let i = parts.length - 1; i >= 0; i--) {
        const line = parts[i].replace(/\r$/, "");
        if (line) yield line;
      }
    }
    if (pos === 0 && carry) yield carry.replace(/\r$/, "");
    if (pos > 0) budget.truncated = true;
  } finally {
    await handle.close();
  }
}

/**
 * Newest-first entries across rotated files (base, base.1, base.2, …).
 * Stops at `limit` matches, at `since`, or after scanning maxScanBytes.
 * `event` matches an exact event name or a prefix ending in "." (e.g. "gpu.").
 */
async function readLogEntries(baseFile, opts = {}) {
  const { since = null, until = null, minLevel = 0, event = "", q = "", limit = 200 } = opts;
  const budget = { bytes: opts.maxScanBytes || 64 * 1024 * 1024, truncated: false };
  const dir = path.dirname(baseFile);
  const base = path.basename(baseFile);
  let names = [];
  try {
    names = await fs.readdir(dir);
  } catch {
    return { entries: [], files: [], truncated: false };
  }
  const files = names
    .map((name) => {
      if (name === base) return { name, n: 0 };
      const m = name.startsWith(`${base}.`) ? /^\d+$/.exec(name.slice(base.length + 1)) : null;
      return m ? { name, n: Number(m[0]) } : null;
    })
    .filter(Boolean)
    .sort((a, b) => a.n - b.n)
    .map((f) => path.join(dir, f.name));

  const entries = [];
  outer: for (const file of files) {
    for await (const line of linesFromEnd(file, budget)) {
      const entry = parseLine(line);
      const t = entryTime(entry);
      if (since != null && t != null && t < since) break outer;
      if (until != null && t != null && t > until) continue;
      if (minLevel && (LEVEL_RANK[String(entry.level || "").toLowerCase()] || 0) < minLevel) continue;
      if (event) {
        const name = String(entry.event || "");
        if (event.endsWith(".") ? !name.startsWith(event) : name !== event) continue;
      }
      if (q && !line.toLowerCase().includes(q)) continue;
      entries.push(entry);
      if (entries.length >= limit) break outer;
    }
    if (budget.bytes <= 0) break;
  }
  return {
    entries,
    files: files.map((f) => path.basename(f)),
    truncated: budget.truncated || budget.bytes <= 0,
  };
}

module.exports = {
  parseLogTime,
  parseLogQuery,
  readLogEntries,
};
