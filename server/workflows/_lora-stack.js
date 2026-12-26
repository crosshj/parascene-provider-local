"use strict";

const CHECKPOINT_GRAPH = { nodeId: "40", loader: "30", target: "31" };

/**
 * Insert a model-only LoRA stack between a model loader and the node input
 * that reads it. CLIP is left untouched. Strength is model strength.
 *
 * The default is the SDXL checkpoint graph (loader 30, KSampler 31). Other
 * graphs pass their own ids. `nodeId` must be unused in the graph.
 */
function applyModelLoraStack(
  workflow,
  loras,
  { nodeId, loader, target, input = "model" } = CHECKPOINT_GRAPH,
) {
  if (!Array.isArray(loras) || loras.length === 0) return;
  const rows = {};
  loras.forEach((lora, index) => {
    rows[`loras.${index}.lora_name`] = lora.file;
    rows[`loras.${index}.strength`] = lora.strength;
    rows[`loras.${index}.enabled`] = true;
  });
  if (workflow[nodeId]) {
    throw new Error(`LoRA node id "${nodeId}" is already used in this workflow.`);
  }
  workflow[nodeId] = {
    class_type: "LoadLoraModel",
    inputs: { model: [loader, 0], ...rows },
    _meta: { title: "Load LoRA (Model)" },
  };
  workflow[target].inputs[input] = [nodeId, 0];
}

module.exports = { applyModelLoraStack };
