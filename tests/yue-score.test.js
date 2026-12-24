/* eslint-env jest */
"use strict";

const fs = require("fs");
const os = require("os");
const path = require("path");

process.env.DATA_ROOT = fs.mkdtempSync(path.join(os.tmpdir(), "yue-score-"));
const OUTPUT_DIR = path.join(process.env.DATA_ROOT, "out");
const ABC = 'X:1\nM:4/4\nL:1/16\nK:C\n% verse\nV: Vocal\n"C"E2G2A2G2E2D2C4|';

jest.mock("../server/generator/index.js", () => ({
  runComfyGeneration: jest.fn(),
  hasWorkflow: jest.fn(() => true),
  ensureManagedComfyReady: jest.fn(async () => ({ running: true })),
  getManagedComfyStatus: jest.fn(),
}));

const { runComfyGeneration } = require("../server/generator/index.js");
const { handleApiPost } = require("../server/handlers/api.js");
const { markDataRemoved, getJob } = require("../server/lib/scheduler.js");
const { extractYueScore, SCORE_NODES } = require("../server/lib/yue-score.js");
const { buildWorkflowByFamily } = require("../server/workflows/_index.js");

const SONG = { managedWorkflowId: "text2audio-yue2", prompt: "pop" };
const COVER = {
  managedWorkflowId: "audio2audio-yue2_cover",
  prompt: "jazz",
  inputAudioFilename: "a.mp3",
};

async function post(args) {
  const body = JSON.stringify({ method: "text2audio", args });
  const res = { headers: {} };
  const done = new Promise((resolve) => {
    res.setHeader = (k, v) => (res.headers[k] = v);
    res.writeHead = (code, headers) => {
      res.statusCode = code;
      Object.assign(res.headers, headers);
    };
    res.end = (data) => {
      res.body = data;
      resolve();
    };
  });
  await handleApiPost(
    {
      headers: { authorization: `Bearer ${process.env.PARASCENE_API_KEY || "parascene-local-dev-token"}` },
      setEncoding() {},
      on(event, cb) {
        if (event === "data") cb(body);
        if (event === "end") cb();
        return this;
      },
    },
    res,
    { outputDir: OUTPUT_DIR },
  );
  await done;
  return res;
}

async function finishedJob(prompt, result) {
  fs.mkdirSync(OUTPUT_DIR, { recursive: true });
  fs.writeFileSync(path.join(OUTPUT_DIR, "song.mp3"), "audio");
  runComfyGeneration.mockResolvedValueOnce({
    ok: true,
    file_name: "song.mp3",
    media_kind: "audio",
    ...result,
  });
  const started = JSON.parse((await post({ model: "yue2", prompt })).body);
  for (let i = 0; i < 100 && getJob(started.job_id).status !== "succeeded"; i += 1) {
    await new Promise((resolve) => setTimeout(resolve, 10));
  }
  return started.job_id;
}

describe("YuE2 score capture", () => {
  it.each([[SONG], [COVER]])("reads the node that previews the ABC", (input) => {
    const workflow = buildWorkflowByFamily(input);
    const { preview, music } = SCORE_NODES[input.managedWorkflowId];
    expect(workflow[preview].class_type).toBe("PreviewAny");
    expect(workflow[preview].inputs.source).toEqual(workflow[music].inputs.abc);
  });

  it("labels where the score came from", () => {
    const read = (input) =>
      extractYueScore(
        { [SCORE_NODES[input.managedWorkflowId].preview]: { text: [ABC] } },
        input,
        buildWorkflowByFamily(input),
      );
    expect(read(SONG)).toEqual({ abc: ABC, mode: "full", source: "planned" });
    expect(read({ ...SONG, abc: ABC }).source).toBe("supplied");
    expect(read(COVER)).toEqual({ abc: ABC, mode: "melody", source: "transcribed" });
  });

  it("ignores missing, empty and unrelated previews", () => {
    for (const outputs of [undefined, {}, { "33:14": { text: ["None"] } }, { "33:14": { text: [""] } }, { "33:23": { text: ["120.0"] } }]) {
      expect(extractYueScore(outputs, SONG, {})).toBeNull();
    }
    expect(extractYueScore({ "33:14": { text: [ABC] } }, { managedWorkflowId: "text2audio-minimax_music3" }, {})).toBeNull();
  });

  it("serves the score beside the audio, and after the audio expires", async () => {
    const score = { abc: ABC, mode: "full", source: "planned" };
    const jobId = await finishedJob("with score", { score });
    const audio = await post({ job_id: jobId });
    expect(audio.headers["Content-Type"]).toBe("audio/mpeg");
    expect(audio.headers["X-Score"]).toBe("1");
    expect(JSON.parse((await post({ job_id: jobId, artifact: "score" })).body).score).toEqual(score);

    markDataRemoved(jobId);
    expect((await post({ job_id: jobId })).statusCode).toBe(410);
    expect(JSON.parse((await post({ job_id: jobId, artifact: "score" })).body).score).toEqual(score);
  });

  it("still returns audio when there is no score", async () => {
    const jobId = await finishedJob("without score", {});
    const audio = await post({ job_id: jobId });
    expect(audio.statusCode).toBe(200);
    expect(audio.headers["X-Score"]).toBeUndefined();
    expect((await post({ job_id: jobId, artifact: "score" })).statusCode).toBe(404);
  });
});
