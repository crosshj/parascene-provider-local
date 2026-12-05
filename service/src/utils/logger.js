"use strict";

const fs = require("fs");
const path = require("path");

const DEFAULT_MAX_BYTES = 25 * 1024 * 1024;
const DEFAULT_KEEP_FILES = 4;

/**
 * Structured JSON logger. Writes one JSON object per line to logs/service.log.
 * Creates the logs directory under baseRoot if it does not exist.
 * Rotates by size: service.log.1 is the newest rotated file, service.log.{keep-1} the oldest.
 */
function createLogger(baseRoot, options = {}) {
  const logsDir = path.join(baseRoot, "logs");
  const logPath = path.join(logsDir, "service.log");
  const maxBytes =
    options.maxBytes || Number(process.env.SERVICE_LOG_MAX_BYTES) || DEFAULT_MAX_BYTES;
  const keep =
    options.keep || Number(process.env.SERVICE_LOG_KEEP_FILES) || DEFAULT_KEEP_FILES;
  let size = null;

  function currentSize() {
    if (size === null) {
      try {
        size = fs.statSync(logPath).size;
      } catch {
        size = 0;
      }
    }
    return size;
  }

  function rotate() {
    for (let i = keep - 1; i >= 1; i--) {
      const from = i === 1 ? logPath : `${logPath}.${i - 1}`;
      try {
        fs.renameSync(from, `${logPath}.${i}`);
      } catch {
        // missing older file
      }
    }
    size = 0;
  }

  function ensureLogsDir() {
    try {
      fs.mkdirSync(logsDir, { recursive: true });
    } catch (err) {
      console.error("Failed to create logs dir:", err.message);
    }
  }

  function write(level, event, data = {}) {
    ensureLogsDir();
    const line =
      JSON.stringify({
        timestamp: new Date().toISOString(),
        level,
        event,
        data,
      }) + "\n";
    try {
      if (currentSize() + line.length > maxBytes) rotate();
      fs.appendFileSync(logPath, line);
      size += Buffer.byteLength(line);
    } catch (err) {
      console.error("Log write failed:", err.message);
    }
  }

  return {
    path: logPath,
    info(event, data) {
      write("info", event, data);
    },
    warn(event, data) {
      write("warn", event, data);
    },
    error(event, data) {
      write("error", event, data);
    },
  };
}

module.exports = {
  createLogger,
};
