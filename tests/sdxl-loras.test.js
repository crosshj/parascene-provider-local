"use strict";

jest.mock("../server/lib/model-registry.js", () => ({
  resolveModel: jest.fn(),
}));

const { resolveModel } = require("../server/lib/model-registry.js");
const { buildComfyArgs } = require("../server/lib/comfy-args.js");
const { buildWorkflowByFamily } = require("../server/workflows/_index.js");
const {
  listPublicLoras,
  resolveLoraStack,
} = require("../server/configs/lora-catalog.js");
const {
  BASE_PROVIDER_CAPABILITIES,
} = require("../server/configs/provider-api-config.js");

const SDXL = {
  modelId: "checkpoints/xl/sd_xl_base_1.0.safetensors",
  file: "sd_xl_base_1.0.safetensors",
  family: "sdxl",
  managedWorkflowId: "text2image-sdxl-checkpoint",
  comfyCheckpointGroup: "xl",
};

const FLUX = {
  ...SDXL,
  modelId: "checkpoints/flux/fake.safetensors",
  file: "fake.safetensors",
  family: "flux",
  managedWorkflowId: "text2image-flux-checkpoint",
  comfyCheckpointGroup: "flux",
};

describe("SDXL LoRA catalog", () => {
  it("publishes trigger words and support without file paths", () => {
    const loras = listPublicLoras();
    expect(loras.map((lora) => lora.id)).toEqual([
      "detail_tweaker_xl",
      "xl_more_art_full",
      "super_eye_detailer_xl",
      "realistic_skin_texture_xl",
      "hand_detail_xl",
      "ultrareal_krea2",
      "vividly_surreal_krea2",
      "elegance_niji_krea2",
      "enhancer_krea2",
      "realistic_snapshot_zit",
      "film_texture_qwen21",
      "verite_nsfw_krea2",
      "mystic_xxx_zit",
      "thesealpacas_nsfw_qwen21",
      "phoebe_gwg_krea2",
      "phoebe_gwg_zit",
    ]);
    for (const lora of loras.slice(0, 5)) {
      expect(lora.supports).toEqual([
        { method: "text2image", family: "sdxl" },
        { method: "text2image", family: "pony" },
      ]);
    }
    for (const lora of loras) {
      expect(lora.file).toBeUndefined();
      expect(Array.isArray(lora.trigger_words)).toBe(true);
      expect(typeof lora.default_strength).toBe("number");
    }
    expect(BASE_PROVIDER_CAPABILITIES.loras).toEqual(loras);
  });

  it("keeps rows in order and leaves out strength 0", () => {
    const stack = resolveLoraStack(
      [
        { id: "hand_detail_xl", strength: 0.4 },
        { id: "detail_tweaker_xl", strength: 0 },
        { id: "super_eye_detailer_xl" },
      ],
      { method: "text2image", family: "sdxl" },
    );
    expect(stack).toEqual([
      {
        id: "hand_detail_xl",
        file: "_community\\sdxl\\hand_detail_xl.safetensors",
        strength: 0.4,
      },
      {
        id: "super_eye_detailer_xl",
        file: "_community\\sdxl\\super_eye_detailer_xl.safetensors",
        strength: 0.7,
      },
    ]);
  });

  it("refuses a LoRA it does not know or cannot use with the model", () => {
    const request = [{ id: "detail_tweaker_xl", strength: 1.5 }];
    for (const bad of [{ id: "nope", strength: 1 }, "detail_tweaker_xl", null]) {
      expect(() =>
        resolveLoraStack([bad], { method: "text2image", family: "sdxl" }),
      ).toThrow(/Unknown LoRA/);
    }
    expect(() =>
      resolveLoraStack(request, { method: "image2image", family: "sdxl" }),
    ).toThrow(/does not work with this model/);
    expect(() =>
      resolveLoraStack(request, { method: "text2image", family: "flux" }),
    ).toThrow(/does not work with this model/);
    expect(() =>
      resolveLoraStack(request, { method: "image2image", family: "pony" }),
    ).toThrow(/does not work with this model/);
    expect(
      resolveLoraStack(request, { method: "text2image", family: "pony" }),
    ).toEqual([
      {
        id: "detail_tweaker_xl",
        file: "_community\\sdxl\\detail_tweaker_xl.safetensors",
        strength: 1.5,
      },
    ]);
  });
});

describe("SDXL text-to-image LoRA stack", () => {
  it("leaves the checkpoint graph alone when the stack is empty", () => {
    const workflow = buildWorkflowByFamily({
      managedWorkflowId: "text2image-sdxl-checkpoint",
      prompt: "a cat",
      modelFile: "sd_xl_base_1.0.safetensors",
      comfyCheckpointGroup: "xl",
    });
    expect(workflow["40"]).toBeUndefined();
    expect(workflow["41"]).toBeUndefined();
    expect(workflow["31"].inputs.model).toEqual(["30", 0]);
    expect(workflow["6"].inputs.clip).toEqual(["30", 1]);
    expect(workflow["33"].inputs.clip).toEqual(["30", 1]);
  });

  it("applies the stack to the model and leaves CLIP on the checkpoint", () => {
    const workflow = buildWorkflowByFamily({
      managedWorkflowId: "text2image-sdxl-checkpoint",
      prompt: "a cat",
      modelFile: "sd_xl_base_1.0.safetensors",
      comfyCheckpointGroup: "xl",
      loras: [
        {
          id: "detail_tweaker_xl",
          file: "_community\\sdxl\\detail_tweaker_xl.safetensors",
          strength: -1.5,
        },
        {
          id: "hand_detail_xl",
          file: "_community\\sdxl\\hand_detail_xl.safetensors",
          strength: 0.8,
        },
      ],
    });
    expect(workflow["40"].class_type).toBe("LoadLoraModel");
    expect(workflow["41"]).toBeUndefined();
    expect(workflow["40"].inputs.model).toEqual(["30", 0]);
    expect(workflow["31"].inputs.model).toEqual(["40", 0]);
    expect(workflow["6"].inputs.clip).toEqual(["30", 1]);
    expect(workflow["33"].inputs.clip).toEqual(["30", 1]);
    expect(workflow["40"].inputs["loras.0.lora_name"]).toBe(
      "_community\\sdxl\\detail_tweaker_xl.safetensors",
    );
    expect(workflow["40"].inputs["loras.0.strength"]).toBe(-1.5);
    expect(workflow["40"].inputs["loras.1.strength"]).toBe(0.8);
    expect(workflow["0"].inputs.text).toMatch(
      /loras: detail_tweaker_xl@-1.5, hand_detail_xl@0.8/,
    );
  });

  it("passes a supported stack through buildComfyArgs and refuses it otherwise", async () => {
    resolveModel.mockReturnValue(SDXL);
    const supported = await buildComfyArgs(
      {
        prompt: "a cat",
        model: SDXL.modelId,
        method: "text2image",
        loras: [
          { id: "detail_tweaker_xl", strength: 1.2 },
        ],
      },
      "/tmp",
    );
    expect(supported.payload.loras).toEqual([
      {
        id: "detail_tweaker_xl",
        file: "_community\\sdxl\\detail_tweaker_xl.safetensors",
        strength: 1.2,
      },
    ]);

    resolveModel.mockReturnValue(FLUX);
    const refused = buildComfyArgs(
      {
        prompt: "a cat",
        model: FLUX.modelId,
        method: "text2image",
        loras: [{ id: "detail_tweaker_xl", strength: 1.2 }],
      },
      "/tmp",
    );
    await expect(refused).rejects.toThrow(/does not work with this model/);
  });
});

describe("Pony text-to-image LoRA stack", () => {
  const PONY = {
    modelId: "checkpoints/pony/cyberrealisticPony_v130.safetensors",
    file: "cyberrealisticPony_v130.safetensors",
    family: "pony",
    managedWorkflowId: "text2image-pony-checkpoint",
    comfyCheckpointGroup: "pony",
  };

  it("applies the stack to the model and leaves clip skip in place", () => {
    const workflow = buildWorkflowByFamily({
      managedWorkflowId: "text2image-pony-checkpoint",
      prompt: "a cat",
      modelFile: PONY.file,
      comfyCheckpointGroup: "pony",
      loras: [
        {
          id: "detail_tweaker_xl",
          file: "_community\\sdxl\\detail_tweaker_xl.safetensors",
          strength: 1.5,
        },
      ],
    });
    expect(workflow["40"].class_type).toBe("LoadLoraModel");
    expect(workflow["41"]).toBeUndefined();
    expect(workflow["31"].inputs.model).toEqual(["40", 0]);
    expect(workflow["47"].inputs.clip).toEqual(["30", 1]);
    expect(workflow["6"].inputs.clip).toEqual(["47", 0]);
    expect(workflow["33"].inputs.clip).toEqual(["47", 0]);
    expect(workflow["40"].inputs["loras.0.strength"]).toBe(1.5);
  });

  it("passes a pony stack through buildComfyArgs", async () => {
    resolveModel.mockReturnValue(PONY);
    const result = await buildComfyArgs(
      {
        prompt: "a cat",
        model: PONY.modelId,
        method: "text2image",
        loras: [{ id: "hand_detail_xl", strength: 0.8 }],
      },
      "/tmp",
    );
    expect(result.payload.loras).toEqual([
      {
        id: "hand_detail_xl",
        file: "_community\\sdxl\\hand_detail_xl.safetensors",
        strength: 0.8,
      },
    ]);
  });
});
