"use strict";

/**
 * Insert a model-only LoRA stack in front of KSampler node 31.
 * Checkpoint node 30 stays the CLIP source. Strength is model strength.
 */
function applyModelLoraStack(workflow, loras) {
  if (!Array.isArray(loras) || loras.length === 0) return;
  const rows = {};
  loras.forEach((lora, index) => {
    rows[`loras.${index}.lora_name`] = lora.file;
    rows[`loras.${index}.strength`] = lora.strength;
    rows[`loras.${index}.enabled`] = true;
  });
  workflow["40"] = {
    class_type: "LoadLoraModel",
    inputs: { model: ["30", 0], ...rows },
    _meta: { title: "Load LoRA (Model)" },
  };
  workflow["31"].inputs.model = ["40", 0];
}

module.exports = { applyModelLoraStack };
