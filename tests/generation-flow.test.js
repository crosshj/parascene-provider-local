/* eslint-env jest */
"use strict";

/**
 * generation-flow.test.js
 *
 * Asserts that the correct arguments reach runComfyGeneration for all four
 * generation entry points:
 *   - text2image via generate.js  (app.html sync path)
 *   - image2image via generate.js
 *   - text2image via api.js       (app-new.html async/scheduler path)
 *   - image2image via api.js
 *
 * Only side-effectful boundaries are mocked:
 *   - resolveModel (avoids filesystem model scan)
 *   - downloadImagesToComfyInput (avoids network/disk)
 *   - runComfyGeneration (avoids Comfy server)
 *   - scheduler._schedule (avoids setImmediate loop)
 */

// ── Fake model entries ──────────────────────────────────────────────────────

const FAKE_SDXL_TEXT2IMAGE = {
  modelId: "fake-sdxl-t2i",
  name: "fake_sdxl",
  file: "fake_sdxl.safetensors",
  fullPath: "D:/models/fake_sdxl.safetensors",
  family: "sdxl",
  loadKind: "checkpoint",
  managedWorkflowId: "text2image-sdxl-checkpoint",
  comfyCheckpointGroup: "checkpoints",
  diffusionModelComfyName: null,
  defaults: { width: 1024, height: 1024, steps: 20, cfg: 7 },
};

const FAKE_SDXL_I2I = {
  ...FAKE_SDXL_TEXT2IMAGE,
  modelId: "fake-sdxl-i2i",
  managedWorkflowId: "image2image-sdxl-checkpoint",
};

jest.mock("../server/lib/aspect-ratio.js", () => {
  const actual = jest.requireActual("../server/lib/aspect-ratio.js");
  return {
    ...actual,
    resolveAspectRatioFromInputImage: jest.fn(async ({ body, inputFilename }) => {
      const explicit = String(body.aspect_ratio ?? "").trim();
      const aspectRatio =
        explicit ||
        actual.classifyDimensions(1344, 768, 1024, 1024) ||
        "16:9";
      const dims = actual.resolveAspectRatioDimensions(
        aspectRatio,
        1024,
        1024,
      );
      return {
        aspectRatio: dims.requested,
        width: dims.width,
        height: dims.height,
        inputFilename,
      };
    }),
  };
});

// ── Mocks ───────────────────────────────────────────────────────────────────
// jest.mock paths must be string literals (Jest hoists them before var init).

jest.mock("../server/lib/model-registry.js", () => ({
  resolveModel: jest.fn(),
  getModels: jest.fn(() => []),
}));

jest.mock("../server/generator/image-input.js", () => ({
  downloadImagesToComfyInput: jest.fn(),
  ensureAudio2videoPlaceholderImage: jest.fn(),
  COMFY_INPUT_DIR: "/fake/comfy/input",
  A2V_PLACEHOLDER_IMAGE_FILENAME: "a2v_placeholder.png",
}));

jest.mock("../server/generator/audio-input.js", () => ({
  downloadAudioToComfyInput: jest.fn(),
}));

jest.mock("../server/generator/video-input.js", () => ({
  downloadVideoToComfyInput: jest.fn(),
}));

jest.mock("../server/generator/index.js", () => ({
  runComfyGeneration: jest.fn(),
  hasWorkflow: jest.fn(() => true),
  ensureManagedComfyReady: jest.fn(),
  getManagedComfyStatus: jest.fn(),
}));

// ── Imports (after mocks are set up) ────────────────────────────────────────

const { resolveModel } = require("../server/lib/model-registry.js");
const {
  downloadImagesToComfyInput,
  ensureAudio2videoPlaceholderImage,
  A2V_PLACEHOLDER_IMAGE_FILENAME,
} = require("../server/generator/image-input.js");
const {
  downloadAudioToComfyInput,
} = require("../server/generator/audio-input.js");
const {
  downloadVideoToComfyInput,
} = require("../server/generator/video-input.js");
const { runComfyGeneration } = require("../server/generator/index.js");
const { buildComfyArgs } = require("../server/lib/comfy-args.js");
const { enqueueGenerationJob } = require("../server/lib/scheduler.js");

// ── Helpers ──────────────────────────────────────────────────────────────────

const OUTPUT_DIR = "/fake/output";
const IMAGE_URL = "http://example.com/input.png";
const AUDIO_URL = "http://example.com/input.mp3";
const VIDEO_URL = "http://example.com/input.mp4";
const FAKE_FILENAME = "input_123_abc.png";
const FAKE_AUDIO_FILENAME = "audio_123_def.mp3";
const FAKE_VIDEO_FILENAME = "video_123_ghi.mp4";

function fakeSuccess() {
  return {
    ok: true,
    file_name: "out.png",
    seed: 1,
    family: "sdxl",
    model: "x",
    elapsed_ms: 100,
  };
}

// Minimal http request/response helpers for generate.js
function fakeReq(body) {
  const str = JSON.stringify(body);
  const req = {
    headers: { "content-type": "application/json" },
    _str: str,
    setEncoding() {},
    on(event, cb) {
      if (event === "data") cb(this._str);
      if (event === "end") cb();
      return this;
    },
  };
  return req;
}

function fakeRes() {
  const res = {
    statusCode: null,
    _headers: {},
    _body: null,
    setHeader(key, value) {
      this._headers[key] = value;
    },
    writeHead(code, headers) {
      this.statusCode = code;
      this._headers = headers;
    },
    end(data) {
      this._body = data;
    },
    write(data) {
      this._body = data;
    },
  };
  return res;
}

// ── Tests ────────────────────────────────────────────────────────────────────

describe("generation flow — correct args reach runComfyGeneration", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    runComfyGeneration.mockResolvedValue(fakeSuccess());
    downloadImagesToComfyInput.mockResolvedValue([FAKE_FILENAME]);
    downloadAudioToComfyInput.mockResolvedValue([FAKE_AUDIO_FILENAME]);
    downloadVideoToComfyInput.mockResolvedValue([FAKE_VIDEO_FILENAME]);
    ensureAudio2videoPlaceholderImage.mockResolvedValue(
      A2V_PLACEHOLDER_IMAGE_FILENAME,
    );
  });

  // ── buildComfyArgs unit ────────────────────────────────────────────────

  describe("buildComfyArgs", () => {
    it("text2image: uses model managedWorkflowId, no imageFilename", async () => {
      resolveModel.mockReturnValue(FAKE_SDXL_TEXT2IMAGE);
      const { payload, method } = await buildComfyArgs(
        { prompt: "a cat", model: "fake_sdxl", method: "text2image" },
        OUTPUT_DIR,
      );
      expect(method).toBe("text2image");
      expect(payload.managedWorkflowId).toBe("text2image-sdxl-checkpoint");
      expect(payload.prompt).toBe("a cat");
      expect(payload.inputImageFilename).toBeUndefined();
      expect(downloadImagesToComfyInput).not.toHaveBeenCalled();
    });

    it("text2image: maps aspect_ratio 16:9 to workflow dimensions", async () => {
      resolveModel.mockReturnValue(FAKE_SDXL_TEXT2IMAGE);
      const { payload } = await buildComfyArgs(
        {
          prompt: "a cat",
          model: "fake_sdxl",
          method: "text2image",
          aspect_ratio: "16:9",
        },
        OUTPUT_DIR,
      );
      expect(payload.width).toBe(1344);
      expect(payload.height).toBe(768);
    });

    it("image2image: SDXL checkpoint uses registry model and sdxl workflow", async () => {
      resolveModel.mockReturnValue(FAKE_SDXL_I2I);
      const { payload, method } = await buildComfyArgs(
        {
          prompt: "a dog",
          model: "checkpoints/xl/sd_xl_base_1.0.safetensors",
          method: "image2image",
          input_images: [IMAGE_URL],
          denoise: 0.7,
          aspect_ratio: "9:16",
        },
        OUTPUT_DIR,
      );
      expect(method).toBe("image2image");
      expect(payload.managedWorkflowId).toBe("image2image-sdxl-checkpoint");
      expect(payload.modelFile).toBe(FAKE_SDXL_I2I.file);
      expect(payload.inputImageFilename).toBe(FAKE_FILENAME);
      expect(payload.denoise).toBe(0.7);
      expect(payload.width).toBe(768);
      expect(payload.height).toBe(1344);
      expect(resolveModel).toHaveBeenCalled();
    });

    it("image2image: flux kontext preset maps to fixed workflow", async () => {
      const { payload } = await buildComfyArgs(
        {
          prompt: "edit",
          model: "flux_kontext_i2i",
          method: "image2image",
          input_images: [IMAGE_URL],
          aspect_ratio: "1:1",
        },
        OUTPUT_DIR,
      );
      expect(payload.managedWorkflowId).toBe("image2image-flux-kontext");
    });

    it("image2image: Qwen Image 2.1 forwards up to two uploaded images", async () => {
      const secondImageUrl = "http://example.com/second.png";
      downloadImagesToComfyInput.mockResolvedValue([
        FAKE_FILENAME,
        "input_456_second.png",
      ]);
      const { payload } = await buildComfyArgs(
        {
          prompt: "edit using both references",
          model: "qwen_image_2_1_i2i",
          method: "image2image",
          input_images: [IMAGE_URL, secondImageUrl],
        },
        OUTPUT_DIR,
      );
      expect(payload.managedWorkflowId).toBe("image2image-qwen-image-2_1");
      expect(payload.inputImageFilename).toBe(FAKE_FILENAME);
      expect(payload.secondaryImageFilename).toBe("input_456_second.png");
      expect(downloadImagesToComfyInput).toHaveBeenCalledWith([
        IMAGE_URL,
        secondImageUrl,
      ]);
    });

    it("image2image: throws if input_images is missing", async () => {
      await expect(
        buildComfyArgs(
          {
            prompt: "a dog",
            model: "checkpoints/xl/sd_xl_base_1.0.safetensors",
            method: "image2image",
          },
          OUTPUT_DIR,
        ),
      ).rejects.toThrow("image2image requires input_images");
    });

    it("image2video: ltx preset maps to ltx workflow", async () => {
      const { payload, entry } = await buildComfyArgs(
        {
          prompt: "camera pan",
          model: "ltx_i2v",
          method: "image2video",
          input_images: [IMAGE_URL],
          aspect_ratio: "1:1",
        },
        OUTPUT_DIR,
      );
      expect(entry.managedWorkflowId).toBe("image2video-ltx2_3");
      expect(payload.width).toBe(1024);
      expect(payload.height).toBe(1024);
    });

    it("text2video: forwards duration_seconds to the workflow payload", async () => {
      const { payload } = await buildComfyArgs(
        {
          prompt: "camera pan",
          model: "ltx_t2v",
          method: "text2video",
          duration_seconds: 6,
          aspect_ratio: "16:9",
        },
        OUTPUT_DIR,
      );
      expect(payload.durationSeconds).toBe(6);
      expect(payload.expectVideo).toBe(true);
    });

    it("image2video: forwards duration_seconds to the workflow payload", async () => {
      const { payload } = await buildComfyArgs(
        {
          prompt: "camera pan",
          model: "wan_i2v",
          method: "image2video",
          input_images: [IMAGE_URL],
          duration_seconds: 5,
        },
        OUTPUT_DIR,
      );
      expect(payload.durationSeconds).toBe(5);
      expect(payload.sourceAudioFilename).toBeUndefined();
    });

    it("wan video copies given audio and leaves other models alone", async () => {
      const wanI2v = await buildComfyArgs(
        {
          prompt: "camera pan",
          model: "wan_i2v",
          method: "image2video",
          input_images: [IMAGE_URL],
          input_audio_urls: [AUDIO_URL],
        },
        OUTPUT_DIR,
      );
      expect(wanI2v.payload.sourceAudioFilename).toBe(FAKE_AUDIO_FILENAME);

      const wanT2v = await buildComfyArgs(
        {
          prompt: "camera pan",
          model: "wan_t2v",
          method: "text2video",
          input_audio_urls: [AUDIO_URL],
        },
        OUTPUT_DIR,
      );
      expect(wanT2v.payload.sourceAudioFilename).toBe(FAKE_AUDIO_FILENAME);

      const ltx = await buildComfyArgs(
        {
          prompt: "camera pan",
          model: "ltx_t2v",
          method: "text2video",
          input_audio_urls: [AUDIO_URL],
        },
        OUTPUT_DIR,
      );
      expect(ltx.payload.sourceAudioFilename).toBeUndefined();
    });

    it("image2video: two images auto-route LTX to flf2v workflow", async () => {
      const END_URL = "http://example.com/end.png";
      downloadImagesToComfyInput.mockResolvedValue([
        FAKE_FILENAME,
        "input_456_end.png",
      ]);
      const { payload, entry } = await buildComfyArgs(
        {
          prompt: "morph between frames",
          model: "ltx_i2v",
          method: "image2video",
          input_images: [IMAGE_URL, END_URL],
        },
        OUTPUT_DIR,
      );
      expect(entry.managedWorkflowId).toBe("image2video-ltx2_3_flf2v");
      expect(payload.managedWorkflowId).toBe("image2video-ltx2_3_flf2v");
      expect(payload.inputImageFilename).toBe(FAKE_FILENAME);
      expect(payload.endImageFilename).toBe("input_456_end.png");
      expect(downloadImagesToComfyInput).toHaveBeenCalledWith([
        IMAGE_URL,
        END_URL,
      ]);
    });

    it("image2video: two images auto-route Wan to flf2v workflow", async () => {
      downloadImagesToComfyInput.mockResolvedValue([
        FAKE_FILENAME,
        "input_456_end.png",
      ]);
      const { payload } = await buildComfyArgs(
        {
          prompt: "morph between frames",
          model: "wan_i2v",
          method: "image2video",
          input_images: [IMAGE_URL, "http://example.com/end.png"],
        },
        OUTPUT_DIR,
      );
      expect(payload.managedWorkflowId).toBe("image2video-wan2_2_14B_flf2v");
      expect(payload.endImageFilename).toBe("input_456_end.png");
    });

    it("image2video: MiniMax flf stays on FL2VA i2v workflow with end frame", async () => {
      downloadImagesToComfyInput.mockResolvedValue([
        FAKE_FILENAME,
        "input_456_end.png",
      ]);
      const { payload } = await buildComfyArgs(
        {
          prompt: "start to end",
          model: "minimax_i2v",
          method: "image2video",
          input_images: [IMAGE_URL, "http://example.com/end.png"],
        },
        OUTPUT_DIR,
      );
      expect(payload.managedWorkflowId).toBe("image2video-minimax_h3_i2v");
      expect(payload.endImageFilename).toBe("input_456_end.png");
    });

    it("text2video: minimax_t2v maps to MiniMax FL2VA workflow", async () => {
      const { payload } = await buildComfyArgs(
        {
          prompt: "city night",
          model: "minimax_t2v",
          method: "text2video",
          duration_seconds: 6,
        },
        OUTPUT_DIR,
      );
      expect(payload.managedWorkflowId).toBe("text2video-minimax_h3_t2v");
      expect(payload.durationSeconds).toBe(6);
    });

    it("reference2video: MiniMax Ref2VA accepts images + video + audio", async () => {
      downloadImagesToComfyInput.mockResolvedValue([
        FAKE_FILENAME,
        "input_456_b.png",
      ]);
      const { payload, method } = await buildComfyArgs(
        {
          prompt: "Use <Picture 1> and <Video 1>",
          model: "minimax_r2v",
          method: "reference2video",
          input_images: [IMAGE_URL, "http://example.com/b.png"],
          input_video_urls: [VIDEO_URL],
          input_audio_urls: [AUDIO_URL],
        },
        OUTPUT_DIR,
      );
      expect(method).toBe("reference2video");
      expect(payload.managedWorkflowId).toBe(
        "reference2video-minimax_h3_r2v",
      );
      expect(payload.inputImageFilenames).toEqual([
        FAKE_FILENAME,
        "input_456_b.png",
      ]);
      expect(payload.inputVideoFilenames).toEqual([FAKE_VIDEO_FILENAME]);
      expect(payload.inputAudioFilenames).toEqual([FAKE_AUDIO_FILENAME]);
      expect(downloadVideoToComfyInput).toHaveBeenCalledWith([VIDEO_URL]);
    });

    it.each([
      ["minimax_r2v", "reference2video-minimax_h3_r2v"],
      ["minimax_r2v_turbo", "reference2video-minimax_h3_r2v_turbo"],
      ["minimax_r2v_pdd", "reference2video-minimax_h3_r2v_pdd"],
    ])("reference2video: %s maps to %s", async (model, workflowId) => {
      const { payload } = await buildComfyArgs(
        {
          prompt: "Use <Picture 1>",
          model,
          method: "reference2video",
          input_images: [IMAGE_URL],
        },
        OUTPUT_DIR,
      );
      expect(payload.managedWorkflowId).toBe(workflowId);
    });

    it("reference2video: rejects audio-only", async () => {
      await expect(
        buildComfyArgs(
          {
            prompt: "voice only",
            model: "minimax_r2v",
            method: "reference2video",
            input_audio_urls: [AUDIO_URL],
          },
          OUTPUT_DIR,
        ),
      ).rejects.toThrow(/at least one input image or input video/i);
    });

    it("audio2video: audio only sets useStartingImage true and uses placeholder image", async () => {
      const { payload, entry, method } = await buildComfyArgs(
        {
          prompt: "sing along",
          model: "ltx_a2v",
          method: "audio2video",
          input_audio_urls: [AUDIO_URL],
          input_images: [],
          aspect_ratio: "16:9",
        },
        OUTPUT_DIR,
      );
      expect(method).toBe("audio2video");
      expect(entry.managedWorkflowId).toBe("audio2video-ltx2_3_ia2v");
      expect(payload.inputAudioFilename).toBe(FAKE_AUDIO_FILENAME);
      expect(payload.useStartingImage).toBe(true);
      expect(payload.inputImageFilename).toBe(A2V_PLACEHOLDER_IMAGE_FILENAME);
      expect(payload.width).toBe(1344);
      expect(payload.height).toBe(768);
      expect(payload.durationSeconds).toBeUndefined();
      expect(downloadAudioToComfyInput).toHaveBeenCalledWith([AUDIO_URL]);
      expect(ensureAudio2videoPlaceholderImage).toHaveBeenCalled();
      expect(downloadImagesToComfyInput).not.toHaveBeenCalled();
    });

    it("audio2video: forwards duration_seconds to the workflow payload", async () => {
      const { payload } = await buildComfyArgs(
        {
          prompt: "sing along",
          model: "ltx_a2v",
          method: "audio2video",
          input_audio_urls: [AUDIO_URL],
          input_images: [],
          aspect_ratio: "16:9",
          duration_seconds: 4.5,
        },
        OUTPUT_DIR,
      );
      expect(payload.durationSeconds).toBe(4.5);
    });

    it("audio2video: clamps duration_seconds into 1–15", async () => {
      const tooShort = await buildComfyArgs(
        {
          prompt: "sing along",
          model: "ltx_a2v",
          method: "audio2video",
          input_audio_urls: [AUDIO_URL],
          duration_seconds: 0.5,
        },
        OUTPUT_DIR,
      );
      expect(tooShort.payload.durationSeconds).toBe(1);
      const tooLong = await buildComfyArgs(
        {
          prompt: "sing along",
          model: "ltx_a2v",
          method: "audio2video",
          input_audio_urls: [AUDIO_URL],
          duration_seconds: 40,
        },
        OUTPUT_DIR,
      );
      expect(tooLong.payload.durationSeconds).toBe(15);
    });

    it("audio2video: audio + image sets useStartingImage false and both filenames", async () => {
      const { payload } = await buildComfyArgs(
        {
          prompt: "lip sync scene",
          model: "ltx_a2v",
          method: "audio2video",
          input_audio_urls: [AUDIO_URL],
          input_images: [IMAGE_URL],
          aspect_ratio: "1:1",
        },
        OUTPUT_DIR,
      );
      expect(payload.inputAudioFilename).toBe(FAKE_AUDIO_FILENAME);
      expect(payload.inputImageFilename).toBe(FAKE_FILENAME);
      expect(payload.useStartingImage).toBe(false);
      expect(payload.width).toBe(1024);
      expect(payload.height).toBe(1024);
      expect(downloadAudioToComfyInput).toHaveBeenCalledWith([AUDIO_URL]);
      expect(downloadImagesToComfyInput).toHaveBeenCalledWith([IMAGE_URL]);
    });

    it("audio2video: throws if input_audio_urls is missing", async () => {
      await expect(
        buildComfyArgs(
          {
            prompt: "no audio",
            model: "ltx_a2v",
            method: "audio2video",
          },
          OUTPUT_DIR,
        ),
      ).rejects.toThrow("audio2video requires input_audio_urls");
    });

    it("audio2video: accepts a single audio URL string", async () => {
      const { payload } = await buildComfyArgs(
        {
          prompt: "sing along",
          model: "ltx_a2v",
          method: "audio2video",
          input_audio_urls: AUDIO_URL,
          aspect_ratio: "1:1",
        },
        OUTPUT_DIR,
      );
      expect(payload.inputAudioFilename).toBe(FAKE_AUDIO_FILENAME);
      expect(downloadAudioToComfyInput).toHaveBeenCalledWith([AUDIO_URL]);
    });

    it("audio2video: accepts single image and audio URL strings", async () => {
      const { payload } = await buildComfyArgs(
        {
          prompt: "lip sync",
          model: "ltx_a2v",
          method: "audio2video",
          input_audio_urls: AUDIO_URL,
          input_images: IMAGE_URL,
          aspect_ratio: "1:1",
        },
        OUTPUT_DIR,
      );
      expect(payload.inputImageFilename).toBe(FAKE_FILENAME);
      expect(payload.useStartingImage).toBe(false);
      expect(downloadImagesToComfyInput).toHaveBeenCalledWith([IMAGE_URL]);
    });

    it("audio2video workflow: audio-only routes prompt directly and patches placeholder LoadImage", () => {
      const LtxAudio2VideoWorkflow = require("../server/workflows/imageAudio2video/video_ltx2_3_ia2v.js");
      const wf = LtxAudio2VideoWorkflow({
        useStartingImage: true,
        prompt: "dance to the beat",
        inputAudioFilename: "track.mp3",
        inputImageFilename: "a2v_placeholder.png",
      });
      expect(wf["340:305"].inputs.value).toBe(true);
      expect(wf["340:349"].inputs.value).toBe(false);
      expect(wf["340:306"].inputs.text).toEqual(["340:319", 0]);
      expect(wf["269"].inputs.image).toBe("a2v_placeholder.png");
      expect(wf["276"].inputs.audio).toBe("track.mp3");
    });

    it("audio2video workflow: image mode uses TextGenerate prompt magic by default", () => {
      const LtxAudio2VideoWorkflow = require("../server/workflows/imageAudio2video/video_ltx2_3_ia2v.js");
      const wf = LtxAudio2VideoWorkflow({
        useStartingImage: false,
        prompt: "waves a hand",
        inputImageFilename: "start.png",
        inputAudioFilename: "track.mp3",
      });
      expect(wf["340:305"].inputs.value).toBe(false);
      expect(wf["340:349"].inputs.value).toBe(true);
      expect(wf["340:306"].inputs.text).toEqual(["340:342", 0]);
      expect(wf["340:342"].class_type).toBe("TextGenerate");
      expect(wf["340:342"].inputs.use_default_template).toBe(false);
      expect(String(wf["340:342"].inputs.prompt)).toContain(
        "User Raw Input Prompt: waves a hand.",
      );
      expect(String(wf["340:342"].inputs.prompt)).toMatch(/lip sync/i);
      expect(String(wf["340:342"].inputs.prompt)).toMatch(
        /Do NOT invent quoted dialogue/i,
      );
      expect(String(wf["340:342"].inputs.prompt)).not.toMatch(
        /glances at her watch|barista|cappuccino/i,
      );
      expect(wf["269"].inputs.image).toBe("start.png");
    });

    it("audio2video workflow: promptMagic false sends raw prompt to CLIP", () => {
      const LtxAudio2VideoWorkflow = require("../server/workflows/imageAudio2video/video_ltx2_3_ia2v.js");
      const wf = LtxAudio2VideoWorkflow({
        useStartingImage: false,
        promptMagic: false,
        prompt: "raw only",
        inputImageFilename: "start.png",
        inputAudioFilename: "track.mp3",
      });
      expect(wf["340:349"].inputs.value).toBe(false);
      expect(wf["340:306"].inputs.text).toEqual(["340:319", 0]);
    });

    it("image2video LTX: prompt magic on by default; can be disabled", () => {
      const LtxImage2VideoWorkflow = require("../server/workflows/image2video/ltx2_3.js");
      const on = LtxImage2VideoWorkflow({
        prompt: "nods once",
        inputImageFilename: "frame.png",
      });
      expect(on["267:277"].inputs.value).toBe(true);
      expect(on["267:240"].inputs.text).toEqual(["267:274", 0]);
      expect(on["267:274"].class_type).toBe("TextGenerate");
      expect(String(on["267:274"].inputs.prompt)).not.toMatch(
        /glances at her watch|barista|cappuccino/i,
      );

      const off = LtxImage2VideoWorkflow({
        prompt: "nods once",
        promptMagic: false,
        inputImageFilename: "frame.png",
      });
      expect(off["267:277"].inputs.value).toBe(false);
      expect(off["267:240"].inputs.text).toEqual(["267:266", 0]);
    });

    it("image2video: accepts a single image URL string", async () => {
      const { payload } = await buildComfyArgs(
        {
          prompt: "camera pan",
          model: "ltx_i2v",
          method: "image2video",
          input_images: IMAGE_URL,
          aspect_ratio: "1:1",
        },
        OUTPUT_DIR,
      );
      expect(payload.inputImageFilename).toBe(FAKE_FILENAME);
      expect(downloadImagesToComfyInput).toHaveBeenCalledWith([IMAGE_URL]);
    });
  });

  // ── generate.js (app.html sync path) ──────────────────────────────────

  describe("generate.js handleGenerate", () => {
    const { handleGenerate } = require("../server/handlers/generate.js");

    it("text2image: passes correct payload to runComfyGeneration", async () => {
      resolveModel.mockReturnValue(FAKE_SDXL_TEXT2IMAGE);
      const req = fakeReq({
        prompt: "a cat",
        model: "fake_sdxl",
        method: "text2image",
      });
      const res = fakeRes();
      await new Promise((resolve) => {
        res.end = resolve;
        handleGenerate(req, res, { outputDir: OUTPUT_DIR });
      });
      expect(runComfyGeneration).toHaveBeenCalledTimes(1);
      const [input] = runComfyGeneration.mock.calls[0];
      expect(input.managedWorkflowId).toBe("text2image-sdxl-checkpoint");
      expect(input.prompt).toBe("a cat");
      expect(input.inputImageFilename).toBeUndefined();
    });

    it("image2image: passes correct payload with inputImageFilename to runComfyGeneration", async () => {
      resolveModel.mockReturnValue(FAKE_SDXL_I2I);
      const req = fakeReq({
        prompt: "a dog",
        model: "checkpoints/xl/sd_xl_base_1.0.safetensors",
        method: "image2image",
        input_images: [IMAGE_URL],
        denoise: 0.6,
        aspect_ratio: "1:1",
      });
      const res = fakeRes();
      await new Promise((resolve) => {
        res.end = resolve;
        handleGenerate(req, res, { outputDir: OUTPUT_DIR });
      });
      expect(runComfyGeneration).toHaveBeenCalledTimes(1);
      const [input] = runComfyGeneration.mock.calls[0];
      expect(input.managedWorkflowId).toBe("image2image-sdxl-checkpoint");
      expect(input.inputImageFilename).toBe(FAKE_FILENAME);
      expect(input.denoise).toBe(0.6);
    });
  });

  // ── api.js + scheduler (app-new.html async path) ──────────────────────

  describe("api.js → enqueueGenerationJob → scheduler", () => {
    it("text2image: enqueued job payload has correct managedWorkflowId", async () => {
      resolveModel.mockReturnValue(FAKE_SDXL_TEXT2IMAGE);
      const comfyArgs = await buildComfyArgs(
        { prompt: "a cat", model: "fake_sdxl", method: "text2image" },
        OUTPUT_DIR,
      );
      const job = enqueueGenerationJob(comfyArgs, OUTPUT_DIR);
      expect(job.method).toBe("text2image");
      expect(job.payload.managedWorkflowId).toBe("text2image-sdxl-checkpoint");
      expect(job.payload.inputImageFilename).toBeUndefined();
    });

    it("image2image: enqueued job payload has inputImageFilename and correct workflow", async () => {
      resolveModel.mockReturnValue(FAKE_SDXL_I2I);
      const comfyArgs = await buildComfyArgs(
        {
          prompt: "a dog",
          model: "checkpoints/xl/sd_xl_base_1.0.safetensors",
          method: "image2image",
          input_images: [IMAGE_URL],
          denoise: 0.5,
          aspect_ratio: "1:1",
        },
        OUTPUT_DIR,
      );
      const job = enqueueGenerationJob(comfyArgs, OUTPUT_DIR);
      expect(job.method).toBe("image2image");
      expect(job.payload.managedWorkflowId).toBe("image2image-sdxl-checkpoint");
      expect(job.payload.inputImageFilename).toBe(FAKE_FILENAME);
      expect(job.payload.denoise).toBe(0.5);
      expect(job.payload.width).toBe(1024);
      expect(job.payload.height).toBe(1024);
    });
  });
});

describe("api.js field defaults", () => {
  const { applyMethodFieldDefaults } = require("../server/handlers/api.js");

  it("applies aspect_ratio default 1:1 for text2image jobs", async () => {
    resolveModel.mockReturnValue(FAKE_SDXL_TEXT2IMAGE);
    const args = applyMethodFieldDefaults("text2image", {
      model: "fake_sdxl",
      prompt: "hello",
    });
    expect(args.aspect_ratio).toBe("1:1");
    const { payload } = await buildComfyArgs(
      { ...args, method: "text2image" },
      OUTPUT_DIR,
    );
    expect(payload.width).toBe(1024);
    expect(payload.height).toBe(1024);
  });
});
