"use strict";

jest.mock("../server/lib/model-registry.js", () => ({
  resolveModel: jest.fn(),
}));

const { resolveModel } = require("../server/lib/model-registry.js");
const { buildComfyArgs } = require("../server/lib/comfy-args.js");
const { buildWorkflowByFamily } = require("../server/workflows/_index.js");
const { MODEL_DIRS } = require("../server/configs/model-dirs-config.js");

const CASES = [
  {
    name: "Krea 2",
    family: "krea2",
    managedWorkflowId: "text2image-krea2_turbo",
    lora: "ultrareal_krea2",
    file: "_community\\krea2\\ultra_real_krea2_v3.safetensors",
    node: "30:lora",
    loader: "30:10",
    target: "30:22",
    input: "on_false",
  },
  {
    name: "Z-Image",
    family: "z-image",
    managedWorkflowId: "text2image-zimage-diffusion",
    lora: "realistic_snapshot_zit",
    file: "_community\\z-image\\RealisticSnapshot-Zimage-Turbov5.safetensors",
    node: "lora",
    loader: "38",
    target: "41",
    input: "model",
  },
  {
    name: "Qwen Image 2.1",
    family: "qwen-image",
    managedWorkflowId: "text2image-qwen-image-2_1",
    lora: "film_texture_qwen21",
    file: "_community\\qwen-image\\krea2_film_texture_qwen21_r64_000002500.safetensors",
    node: "459:lora",
    loader: "459:451",
    target: "459:480",
    input: "model",
  },
  {
    name: "Qwen Image 2.1 Turbo",
    family: "qwen-image-turbo",
    managedWorkflowId: "text2image-qwen-image-2_1_turbo",
    lora: "film_texture_qwen21",
    file: "_community\\qwen-image\\krea2_film_texture_qwen21_r64_000002500.safetensors",
    node: "459:lora",
    loader: "459:451",
    target: "459:490",
    input: "model",
  },
];

/** Follow model links back from every sampler or guider, through switches that are off. */
function modelChain(workflow) {
  const start = Object.values(workflow).find((node) =>
    ["KSampler", "CFGGuider"].includes(node.class_type),
  );
  const chain = [];
  let link = start.inputs.model;
  while (Array.isArray(link)) {
    const node = workflow[link[0]];
    chain.push(node.class_type);
    link = node.inputs.model || node.inputs.on_false;
  }
  return chain;
}

describe.each(CASES)("$name text-to-image LoRA stack", (item) => {
  it("uses the family and workflow the registry assigns", () => {
    expect(
      MODEL_DIRS.some(
        (dir) =>
          dir.family === item.family &&
          dir.managedWorkflowId === item.managedWorkflowId,
      ),
    ).toBe(true);
  });

  it("leaves the graph alone without a stack", () => {
    const workflow = buildWorkflowByFamily({
      managedWorkflowId: item.managedWorkflowId,
      prompt: "a cat",
    });
    expect(workflow[item.node]).toBeUndefined();
    expect(workflow[item.target].inputs[item.input]).toEqual([item.loader, 0]);
  });

  it("carries a request from buildComfyArgs into the sampler's model path", async () => {
    resolveModel.mockReturnValue({
      modelId: "fake",
      file: "fake.safetensors",
      family: item.family,
      managedWorkflowId: item.managedWorkflowId,
    });
    const { payload } = await buildComfyArgs(
      {
        prompt: "a cat",
        model: "fake",
        method: "text2image",
        loras: [
          { id: "detail_tweaker_xl", strength: 1 },
          { id: item.lora, strength: 0.5 },
        ],
      },
      "/tmp",
    );
    expect(payload.loras).toEqual([
      { id: item.lora, file: item.file, strength: 0.5 },
    ]);

    const workflow = buildWorkflowByFamily(payload);
    expect(workflow[item.node].class_type).toBe("LoadLoraModel");
    expect(workflow[item.node].inputs).toEqual({
      model: [item.loader, 0],
      "loras.0.lora_name": item.file,
      "loras.0.strength": 0.5,
      "loras.0.enabled": true,
    });
    const chain = modelChain(workflow);
    expect(chain.slice(-2)).toEqual(["LoadLoraModel", "UNETLoader"]);
  });
});
