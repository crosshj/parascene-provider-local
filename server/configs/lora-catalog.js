"use strict";

/**
 * API LoRAs. To add one: put the file in D:\comfy_models\loras\_community\sdxl
 * and append an entry here. `file` is the Comfy lora_name (relative to the
 * loras folder). The public capabilities list does not include `file`.
 *
 * `supports` is the methods and model families that may apply the LoRA.
 * A request for anything else drops the LoRA and still runs.
 * `defaultStrength` is model strength. CLIP is left untouched.
 * Pony is included because those checkpoints are SDXL.
 */
const TEXT2IMAGE_SUPPORTS = [
  { method: "text2image", family: "sdxl" },
  { method: "text2image", family: "pony" },
];

const LORA_CATALOG = [
  {
    id: "detail_tweaker_xl",
    label: "Detail Tweaker XL",
    file: "_community\\sdxl\\detail_tweaker_xl.safetensors",
    defaultStrength: 1.5,
    triggerWords: [],
    supports: TEXT2IMAGE_SUPPORTS,
  },
  {
    id: "xl_more_art_full",
    label: "xl_more_art-full",
    file: "_community\\sdxl\\xl_more_art_full_v1.safetensors",
    defaultStrength: 0.8,
    triggerWords: ["Aerial"],
    supports: TEXT2IMAGE_SUPPORTS,
  },
  {
    id: "super_eye_detailer_xl",
    label: "Super Eye Detailer XL",
    file: "_community\\sdxl\\super_eye_detailer_xl.safetensors",
    defaultStrength: 0.7,
    triggerWords: [
      "detailed eyes",
      "perfect eyes",
      "photorealistic eyes",
      "perfect skin texture",
      "freckles",
    ],
    supports: TEXT2IMAGE_SUPPORTS,
  },
  {
    id: "realistic_skin_texture_xl",
    label: "Realistic Skin Texture XL",
    file: "_community\\sdxl\\realistic_skin_texture_xl.safetensors",
    defaultStrength: 0.6,
    triggerWords: [
      "skin texture style",
      "detailed skin pore",
      "detailed skin",
      "realistic skin",
    ],
    supports: TEXT2IMAGE_SUPPORTS,
  },
  {
    id: "hand_detail_xl",
    label: "Hand Detail XL",
    file: "_community\\sdxl\\hand_detail_xl.safetensors",
    defaultStrength: 0.8,
    triggerWords: ["hand"],
    supports: TEXT2IMAGE_SUPPORTS,
  },
];

const MAX_LORA_STACK = 20;

const byId = new Map(LORA_CATALOG.map((entry) => [entry.id, entry]));

function loraSupports(entry, method, family) {
  return (entry.supports || []).some(
    (item) => item.method === method && item.family === family,
  );
}

function listPublicLoras() {
  return LORA_CATALOG.map((entry) => ({
    id: entry.id,
    label: entry.label,
    default_strength: entry.defaultStrength,
    trigger_words: entry.triggerWords.slice(),
    supports: entry.supports.map((item) => ({ ...item })),
  }));
}

/**
 * Turn a request `loras` array into the stack the workflow should apply.
 * Unknown ids, unsupported method/family pairs, and strength 0 are dropped.
 */
function resolveLoraStack(raw, { method, family } = {}) {
  if (!Array.isArray(raw) || !raw.length) return [];
  const stack = [];
  for (const item of raw) {
    if (stack.length >= MAX_LORA_STACK) break;
    if (!item || typeof item !== "object") continue;
    const id = String(item.id || "").trim();
    const entry = byId.get(id);
    if (!entry || !loraSupports(entry, method, family)) continue;
    const requested = Number(item.strength);
    const strength = Number.isFinite(requested)
      ? requested
      : entry.defaultStrength;
    if (strength === 0) continue;
    stack.push({
      id: entry.id,
      file: entry.file,
      strength,
    });
  }
  return stack;
}

module.exports = {
  LORA_CATALOG,
  MAX_LORA_STACK,
  listPublicLoras,
  resolveLoraStack,
};
