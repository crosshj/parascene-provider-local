/* eslint-env jest */
"use strict";

/**
 * Every image and video model, at every aspect ratio, from the API body to the
 * canvas in the finished Comfy graph. A new model is covered automatically: it
 * must render at the 1024 table, or be listed below with its own size.
 */

const fs = require("fs");
const os = require("os");
const path = require("path");
const sharp = require("sharp");

const mockInputDir = fs.mkdtempSync(path.join(os.tmpdir(), "gen-sizes-"));

jest.mock("../server/lib/comfy-paths.js", () => ({
  ...jest.requireActual("../server/lib/comfy-paths.js"),
  getComfyInputDir: () => mockInputDir,
}));
jest.mock("../server/generator/image-input.js", () => ({
  downloadImagesToComfyInput: jest.fn(async (urls) =>
    urls.map((url) => url.split("/").pop()),
  ),
  ensureAudio2videoPlaceholderImage: jest.fn(async () => "placeholder.png"),
}));
jest.mock("../server/generator/audio-input.js", () => ({
  downloadAudioToComfyInput: jest.fn(async () => ["audio.mp3"]),
}));
jest.mock("../server/generator/video-input.js", () => ({
  downloadVideoToComfyInput: jest.fn(async () => ["video.mp4"]),
}));
jest.mock("../server/lib/video-prepare.js", () => ({
  ...jest.requireActual("../server/lib/video-prepare.js"),
  prepareControlVideo: jest.fn(async () => ({
    filename: "prepared.mp4",
    effectiveDurationSeconds: 5,
    targetFps: 24,
    startOffsetSeconds: 0,
  })),
}));
jest.mock("../server/lib/model-registry.js", () => ({
  resolveModel: jest.fn(),
  getModels: jest.fn(() => []),
}));

const { resolveModel } = require("../server/lib/model-registry.js");
const { MODEL_DIRS } = require("../server/configs/model-dirs-config.js");
const aliases = require("../server/configs/api-model-aliases.js");
const { buildComfyArgs } = require("../server/lib/comfy-args.js");
const {
  getModelDefaults,
  _loadTemplateDefaults,
} = require("../server/workflows/_defaults.js");
const { buildWorkflowByFamily } = require("../server/workflows/_index.js");

const RATIOS = ["1:1", "16:9", "9:16", "4:5"];
const SIZES = {
  480: ["640x640", "832x480", "480x832", "576x720"],
  512: ["512x512", "768x432", "432x768", "512x640"],
  640: ["640x640", "960x544", "544x960", "640x800"],
  1024: ["1024x1024", "1344x768", "768x1344", "896x1120"],
};

/** Models that deliberately do not use the 1024 table. */
const REQUEST_BASE = {
  "text2image-sd15-checkpoint": 512,
  wan_animate: 640,
  wan_scail: 640,
  wan_scail_fp16: 640,
  bernini_r_v2v: 480,
};

/** First-pass canvas of a two-pass graph whose second pass doubles it. */
const CANVAS = {
  ltx25_a2v: ["512x512", "672x384", "384x672", "448x560"],
};

/** Graphs that take their canvas from the scaled input picture instead. */
const CANVAS_FROM_INPUT = new Set([
  "flux_kontext_i2i",
  "qwen_edit_i2i",
  "qwen_rapid_i2i",
  "omnigen2_edit_i2i",
  "bernini_r_i2i",
]);

const PRESETS = {
  image2image: aliases.IMAGE2IMAGE_MODEL_PRESETS,
  text2video: aliases.TEXT2VIDEO_MODEL_PRESETS,
  image2video: aliases.IMAGE2VIDEO_MODEL_PRESETS,
  audio2video: aliases.AUDIO2VIDEO_MODEL_PRESETS,
  video2video: aliases.VIDEO2VIDEO_MODEL_PRESETS,
  reference2video: aliases.REFERENCE2VIDEO_MODEL_PRESETS,
};
const textToImage = [
  ...new Map(MODEL_DIRS.map((spec) => [spec.managedWorkflowId, spec])).values(),
];
const CASES = [
  ...textToImage.map((spec) => ["text2image", spec.managedWorkflowId]),
  ...Object.entries(PRESETS).flatMap(([method, presets]) =>
    Object.keys(presets).map((model) => [method, model]),
  ),
];

const CANVAS_NODE =
  /^(Empty\w*Latent\w*|Wan\w*ToVideo|MiniMaxH3\w*ToVideo|BerniniConditioning)$/;

/**
 * Math that leaves the final size alone: two-pass graphs halve the canvas and
 * upscale it back, and SCAIL snaps to 32 (its sizes already are).
 */
const SAME_SIZE_MATH = new Set(["a/2", "(a // 32) * 32"]);

/** Follow a link to the number it carries, or null if a node computes it. */
function literal(workflow, value, field) {
  let current = value;
  for (let hops = 0; Array.isArray(current) && hops < 8; hops += 1) {
    const node = workflow[current[0]];
    if (node?.class_type === "GetImageSize") {
      const image = workflow[node.inputs.image?.[0]]?.inputs;
      current =
        image?.[`resize_type.${field}`] ??
        image?.[`target_${field}`] ??
        image?.[field];
    } else if (node?.inputs?.value !== undefined) {
      current = node.inputs.value;
    } else if (node?.class_type === "ComfyMathExpression") {
      if (!SAME_SIZE_MATH.has(node.inputs.expression)) return null;
      current = node.inputs["values.a"];
    } else {
      current = node?.inputs?.[field];
    }
  }
  return Number.isFinite(current) ? current : null;
}

function canvasSizes(workflow) {
  // A latent decoded straight to a picture is LTX text-to-video's stand-in start
  // frame, which the graph bypasses. It is not the canvas.
  const standIns = new Set(
    Object.values(workflow)
      .filter((node) => node?.class_type === "VAEDecode")
      .map((node) => node.inputs.samples?.[0]),
  );
  return Object.entries(workflow)
    .filter(([id]) => !standIns.has(id))
    .map(([, node]) => node)
    .filter((node) => CANVAS_NODE.test(node?.class_type || ""))
    .filter((node) => node.inputs?.width !== undefined)
    .map((node) => [
      literal(workflow, node.inputs.width, "width"),
      literal(workflow, node.inputs.height, "height"),
    ])
    .filter(([width, height]) => width && height)
    .map(([width, height]) => `${width}x${height}`);
}

async function build(method, model, ratio) {
  const [w, h] = ratio.split(":").map(Number);
  for (const name of ["first.png", "last.png"]) {
    await sharp({
      create: { width: w * 20, height: h * 20, channels: 3, background: "#000" },
    })
      .png()
      .toFile(path.join(mockInputDir, name));
  }
  const preset = PRESETS[method]?.[model];
  const body = { method, model, prompt: "test", aspect_ratio: ratio, seed: 1 };
  // Callers send an aspect ratio only. A stray size must change nothing.
  Object.assign(body, { width: 333, height: 222 });
  if (!method.startsWith("text2")) {
    body.input_images = ["https://example.com/first.png"];
    if (preset.requiresEndFrame) {
      body.input_images.push("https://example.com/last.png");
    }
  }
  if (method === "audio2video") {
    body.input_audio_urls = ["https://example.com/a.mp3"];
  }
  if (method === "video2video") {
    body.input_video_urls = ["https://example.com/v.mp4"];
  }
  const { payload } = await buildComfyArgs(body, "/fake/output");
  return { payload, workflow: buildWorkflowByFamily(payload) };
}

describe("generation sizes", () => {
  beforeAll(() => {
    resolveModel.mockImplementation((id) => {
      const spec = textToImage.find((row) => row.managedWorkflowId === id);
      if (!spec) return null;
      const file = spec.file || "model.safetensors";
      return {
        ...spec,
        file,
        fullPath: file,
        diffusionModelComfyName: file,
        defaults: getModelDefaults(spec.family, file, id),
      };
    });
  });

  afterAll(() => {
    fs.rmSync(mockInputDir, { recursive: true, force: true });
  });

  it.each(CASES)("%s %s", async (method, model) => {
    const expected = SIZES[REQUEST_BASE[model] || 1024];
    for (const [index, ratio] of RATIOS.entries()) {
      const { payload, workflow } = await build(method, model, ratio);
      expect([ratio, `${payload.width}x${payload.height}`]).toEqual([
        ratio,
        expected[index],
      ]);
      const canvas = CANVAS_FROM_INPUT.has(model)
        ? []
        : [(CANVAS[model] || expected)[index]];
      expect([ratio, ...new Set(canvasSizes(workflow))]).toEqual([
        ratio,
        ...canvas,
      ]);
    }
  });

  it("reads real defaults for every text-to-image template", () => {
    for (const { managedWorkflowId } of textToImage) {
      // Turbo has a fixed sigma schedule, so its step count is not in the graph.
      if (managedWorkflowId === "text2image-qwen-image-2_1_turbo") continue;
      expect([managedWorkflowId, _loadTemplateDefaults(managedWorkflowId)]).toEqual([
        managedWorkflowId,
        expect.objectContaining({ width: expect.any(Number) }),
      ]);
    }
    expect(getModelDefaults("krea2", "", "text2image-krea2_turbo")).toEqual({
      steps: 8,
      cfg: 1,
      width: 1024,
      height: 1024,
    });
    expect(getModelDefaults("qwen", "", "text2image-qwen-image-2_1")).toEqual({
      steps: 25,
      cfg: 1,
      width: 1024,
      height: 1024,
    });
  });

  it("never falls back to 512 for a template it cannot read", () => {
    expect(getModelDefaults("new", "", "text2image-not-a-template")).toEqual(
      expect.objectContaining({ width: 1024, height: 1024 }),
    );
  });

  it("pads the LTX 2.3 reference sheet to the video's shape", async () => {
    const { workflow } = await build("reference2video", "ltx_ingredients", "9:16");
    expect(workflow["722"].inputs).toMatchObject({
      target_width: 768,
      target_height: 1344,
    });
  });
});
