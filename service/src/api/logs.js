"use strict";

const crypto = require("crypto");
const { parseLogQuery, readLogEntries } = require("../utils/readLog");

function sendJson(res, status, body) {
  res.statusCode = status;
  res.setHeader("Content-Type", "application/json");
  res.setHeader("Cache-Control", "no-store");
  res.end(JSON.stringify(body));
}

function tokenMatches(provided, expected) {
  const a = Buffer.from(String(provided));
  const b = Buffer.from(String(expected));
  return a.length === b.length && crypto.timingSafeEqual(a, b);
}

/**
 * GET /logs?since=&until=&level=&event=&q=&limit=&source=service|cloudflared
 * Bearer must equal PARASCENE_API_KEY. Refuses when the key is unset so the
 * provider's dev default token never unlocks logs.
 */
function createLogsHandler({ servicePath, getApiKey = () => process.env.PARASCENE_API_KEY }) {
  return async function logsHandler(req, res) {
    const apiKey = getApiKey();
    if (!apiKey) return sendJson(res, 503, { error: "PARASCENE_API_KEY is not configured" });
    const header = String(req.headers.authorization || "");
    const token = header.startsWith("Bearer ") ? header.slice(7).trim() : "";
    if (!token || !tokenMatches(token, apiKey)) {
      return sendJson(res, 401, { error: "Unauthorized" });
    }

    const params = Object.fromEntries(new URL(req.url, "http://localhost").searchParams);
    const source = params.source || "service";
    const sources = {
      service: servicePath,
      cloudflared: process.env.CLOUDFLARED_LOG_PATH || null,
    };
    if (!(source in sources)) return sendJson(res, 400, { error: `Unknown source: ${source}` });
    if (!sources[source]) {
      return sendJson(res, 404, { error: `Log source ${source} is not configured` });
    }

    try {
      const result = await readLogEntries(sources[source], parseLogQuery(params));
      return sendJson(res, 200, {
        source,
        count: result.entries.length,
        truncated: result.truncated,
        files: result.files,
        entries: result.entries,
      });
    } catch (err) {
      return sendJson(res, 500, { error: "Log read failed", message: err.message });
    }
  };
}

module.exports = {
  createLogsHandler,
};
