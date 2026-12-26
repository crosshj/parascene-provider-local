"use strict";

const crypto = require("crypto");
const fs = require("fs");
const os = require("os");
const path = require("path");
const { LORA_CATALOG, resolveLoraStack } = require("../server/configs/lora-catalog.js");
const files = require("../server/lib/lora-files.js");
const sync = require("../server/lib/lora-sync.js");
const { handleLorasGet, handleLorasSync } = require("../server/handlers/loras.js");

const TOKEN = "civitai-secret-token";
const entry = LORA_CATALOG.find((item) => item.id === "ultrareal_krea2");
const realSource = entry.source;
const body = Buffer.from("fake weights");
const realFetch = global.fetch;
let root;
let logs;

function call(handler, headers = {}) {
  const out = { headers: {} };
  const res = {
    setHeader() {},
    writeHead(status) { out.status = status; },
    end(text) { out.text = text; out.body = JSON.parse(text); },
  };
  handler({ headers }, res);
  return out;
}

const auth = { authorization: "Bearer provider-key" };

beforeEach(() => {
  root = fs.mkdtempSync(path.join(os.tmpdir(), "loras-"));
  process.env.LORAS_ROOT = root;
  process.env.PARASCENE_API_KEY = "provider-key";
  entry.source = {
    civitaiVersionId: 42,
    sha256: crypto.createHash("sha256").update(body).digest("hex"),
  };
  // Everything else is already installed.
  for (const other of LORA_CATALOG) {
    if (other === entry) continue;
    fs.mkdirSync(path.dirname(files.loraFilePath(other)), { recursive: true });
    fs.writeFileSync(files.loraFilePath(other), "x");
  }
  logs = [];
  for (const level of ["log", "warn", "error"]) {
    jest.spyOn(console, level).mockImplementation((...args) => logs.push(args.join(" ")));
  }
});

afterEach(async () => {
  await sync.waitForLoraSync();
  jest.restoreAllMocks();
  global.fetch = realFetch;
  entry.source = realSource;
  delete process.env.LORAS_ROOT;
  delete process.env.PARASCENE_API_KEY;
  fs.rmSync(root, { recursive: true, force: true });
});

function redirectThen(payload) {
  global.fetch = jest.fn(async (url) =>
    new URL(url).hostname === "civitai.com"
      ? new Response(null, { status: 307, headers: { location: "https://storage.example/f?sig=signed" } })
      : new Response(payload, { headers: { "content-length": String(payload.length) } }),
  );
}

it("every catalog LoRA has a version id and checksum", () => {
  for (const item of LORA_CATALOG) {
    const source = item === entry ? realSource : item.source;
    expect(Number.isInteger(source.civitaiVersionId)).toBe(true);
    expect(source.sha256).toMatch(/^[a-f0-9]{64}$/);
  }
});

it("installs a missing LoRA and only gives the key to Civitai", async () => {
  redirectThen(body);
  expect(files.listUsablePublicLoras().map((l) => l.id)).not.toContain(entry.id);

  const res = call(handleLorasSync, { ...auth, "x-civitai-token": TOKEN });
  expect(res.status).toBe(202);
  expect(res.body.started).toBe(true);
  expect(call(handleLorasSync, { ...auth, "x-civitai-token": TOKEN }).body.started).toBe(false);
  await sync.waitForLoraSync();

  expect(fs.readFileSync(files.loraFilePath(entry))).toEqual(body);
  expect(fs.existsSync(`${files.loraFilePath(entry)}.part`)).toBe(false);
  expect(files.listUsablePublicLoras().map((l) => l.id)).toContain(entry.id);

  const [first, second] = global.fetch.mock.calls;
  expect(String(first[0])).toBe("https://civitai.com/api/download/models/42");
  expect(first[1].headers.Authorization).toBe(`Bearer ${TOKEN}`);
  expect(second[1].headers).toEqual({});
  const status = call(handleLorasGet, auth);
  expect(status.body.loras.every((l) => l.state === "installed")).toBe(true);
  expect(logs.join("\n") + res.text + status.text).not.toMatch(/civitai-secret|signed/);
});

it("retries a bad file, then reports it failed and keeps nothing", async () => {
  redirectThen(Buffer.from("tampered"));
  sync.startLoraSync(TOKEN, { retryDelayMs: 0 });
  await sync.waitForLoraSync();
  expect(global.fetch).toHaveBeenCalledTimes(6);
  expect(fs.readdirSync(path.dirname(files.loraFilePath(entry)))).toEqual([]);
  const row = call(handleLorasGet, auth).body.loras.find((l) => l.id === entry.id);
  expect(row.state).toBe("failed");
  expect(row.error).toMatch(/Checksum/);
});

it("does not retry a rejected key", async () => {
  global.fetch = jest.fn(async () => new Response("no", { status: 401 }));
  sync.startLoraSync(TOKEN, { retryDelayMs: 0 });
  await sync.waitForLoraSync();
  expect(global.fetch).toHaveBeenCalledTimes(1);
  expect(sync.loraSyncStatus().loras.find((l) => l.id === entry.id).error).toMatch(/API key/);
});

it("guards both routes", () => {
  global.fetch = jest.fn();
  expect(call(handleLorasGet).status).toBe(401);
  expect(call(handleLorasSync, { authorization: "Bearer nope", "x-civitai-token": TOKEN }).status).toBe(401);
  expect(call(handleLorasSync, auth).status).toBe(400);
  process.env.LORAS_ROOT = path.join(root, "absent");
  expect(call(handleLorasSync, { ...auth, "x-civitai-token": TOKEN }).status).toBe(409);
  delete process.env.PARASCENE_API_KEY;
  expect(call(handleLorasGet, { authorization: "Bearer parascene-local-dev-token" }).status).toBe(503);
  expect(global.fetch).not.toHaveBeenCalled();
});

it("skips a requested LoRA that is not installed", () => {
  const request = [{ id: entry.id, strength: 0.7 }];
  const options = { method: "text2image", family: "krea2", isUsable: files.isLoraUsable };
  expect(resolveLoraStack(request, options)).toEqual([]);
  // With no loras folder at all, nothing is known, so nothing is hidden.
  process.env.LORAS_ROOT = path.join(root, "absent");
  expect(resolveLoraStack(request, options)).toHaveLength(1);
});
