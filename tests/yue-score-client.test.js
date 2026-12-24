/* eslint-env jest */
"use strict";

const fs = require("fs");
const http = require("http");
const os = require("os");
const path = require("path");

const mockComfy = { COMFY_HOST: "127.0.0.1", COMFY_PORT: 0 };
jest.mock("../server/generator/managed-instance.js", () => ({
  get COMFY_HOST() { return mockComfy.COMFY_HOST; },
  get COMFY_PORT() { return mockComfy.COMFY_PORT; },
  ensureManagedComfyReady: async () => {},
  recycleManagedComfy: async () => {},
  captureComfyLogCheckpoint: () => null,
  comfyLogTextSince: () => "",
}));

const ABC = 'X:1\nK:C\nV: Vocal\n"C"E2G2A2G2|';
let outputs;
const server = http.createServer((req, res) => {
  if (req.url.startsWith("/view")) return res.end("audio");
  res.setHeader("Content-Type", "application/json");
  res.end(JSON.stringify(req.url === "/prompt" ? { prompt_id: "p1" } : { p1: { outputs } }));
});

beforeAll(async () => {
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  mockComfy.COMFY_PORT = server.address().port;
});
afterAll(() => {
  server.closeAllConnections();
  return new Promise((resolve) => server.close(resolve));
});

it.each([
  ["text2audio-yue2", "33:14", "planned", "full"],
  ["audio2audio-yue2_cover", "33:44", "transcribed", "melody"],
])("%s returns the score with the audio file", async (managedWorkflowId, node, source, mode) => {
  const { runComfyGeneration } = require("../server/generator/client.js");
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "yue-client-"));
  const audio = [{ filename: "a.mp3", subfolder: "audio", type: "output" }];
  outputs = { [node]: { text: [ABC] }, 10: { audio } };
  const result = await runComfyGeneration({ managedWorkflowId, prompt: "pop", seed: 1 }, dir);
  expect(result.media_kind).toBe("audio");
  expect(fs.readFileSync(result.file_path, "utf8")).toBe("audio");
  expect(result.score).toEqual({ abc: ABC, mode, source });

  outputs = { 10: { audio } };
  const bare = await runComfyGeneration({ managedWorkflowId, prompt: "pop", seed: 1 }, dir);
  expect(bare.ok).toBe(true);
  expect(bare.score).toBeUndefined();
});
