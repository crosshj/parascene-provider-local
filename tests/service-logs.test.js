"use strict";

const fs = require("fs");
const os = require("os");
const path = require("path");
const http = require("http");
const { createLogger } = require("../service/src/utils/logger");
const { parseLogQuery, readLogEntries } = require("../service/src/utils/readLog");
const { createLogsHandler } = require("../service/src/api/logs");
const { isServiceRoute } = require("../service/src/supervisor/proxy");

function tmpRoot() {
  return fs.mkdtempSync(path.join(os.tmpdir(), "svc-logs-"));
}

function request(port, urlPath, token) {
  return new Promise((resolve, reject) => {
    const req = http.get(
      {
        host: "127.0.0.1",
        port,
        path: urlPath,
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      },
      (res) => {
        let body = "";
        res.on("data", (c) => (body += c));
        res.on("end", () => resolve({ status: res.statusCode, body: JSON.parse(body) }));
      },
    );
    req.on("error", reject);
  });
}

async function withHandler(handler, fn) {
  const server = http.createServer(handler);
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  try {
    await fn(server.address().port);
  } finally {
    server.close();
  }
}

describe("service logs", () => {
  test("logger rotates by size and reader returns newest first", async () => {
    const root = tmpRoot();
    const log = createLogger(root, { maxBytes: 300, keep: 3 });
    for (let i = 0; i < 20; i++) log.info("test.event", { i });
    log.warn("gpu.probe.degraded", { failures: 3 });

    const names = fs.readdirSync(path.join(root, "logs")).sort();
    expect(names).toEqual(["service.log", "service.log.1", "service.log.2"]);

    const all = await readLogEntries(log.path, parseLogQuery({}));
    expect(all.entries[0].event).toBe("gpu.probe.degraded");
    expect(all.entries[1].data.i).toBe(19);

    const gpu = await readLogEntries(log.path, parseLogQuery({ event: "gpu." }));
    expect(gpu.entries.map((e) => e.event)).toEqual(["gpu.probe.degraded"]);

    const warn = await readLogEntries(log.path, parseLogQuery({ level: "warn" }));
    expect(warn.entries).toHaveLength(1);
  });

  test("/logs is a supervisor route", () => {
    expect(isServiceRoute("/logs")).toBe(true);
  });

  test("/logs refuses when PARASCENE_API_KEY is unset", async () => {
    const root = tmpRoot();
    const log = createLogger(root);
    log.info("x", {});
    const handler = createLogsHandler({ servicePath: log.path, getApiKey: () => "" });
    await withHandler(handler, async (port) => {
      const res = await request(port, "/logs", "parascene-local-dev-token");
      expect(res.status).toBe(503);
    });
  });

  test("/logs requires the bearer key and filters", async () => {
    const root = tmpRoot();
    const log = createLogger(root);
    log.info("proxy.backend_error", { code: "ECONNREFUSED" });
    log.info("nodeapp.stdout", { line: "hello" });
    const handler = createLogsHandler({ servicePath: log.path, getApiKey: () => "secret-key" });
    await withHandler(handler, async (port) => {
      expect((await request(port, "/logs")).status).toBe(401);
      expect((await request(port, "/logs", "wrong")).status).toBe(401);
      expect((await request(port, "/logs?source=nope", "secret-key")).status).toBe(400);

      const res = await request(port, "/logs?event=proxy.backend_error", "secret-key");
      expect(res.status).toBe(200);
      expect(res.body.count).toBe(1);
      expect(res.body.entries[0].data.code).toBe("ECONNREFUSED");
    });
  });
});
