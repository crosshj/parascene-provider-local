"use strict";

/**
 * API LoRAs. To add one: put the file in the base model's folder under
 * D:\comfy_models\loras\_community (sdxl, krea2, z-image, qwen-image)
 * and append an entry here. `file` is the Comfy lora_name (relative to the
 * loras folder). The public capabilities list does not include `file`.
 *
 * `supports` is the methods and model families that may apply the LoRA.
 * A request for anything else drops the LoRA and still runs.
 * `defaultStrength` is model strength. CLIP is left untouched.
 * Pony is included because those checkpoints are SDXL.
 */
const SDXL_SUPPORTS = [
  { method: "text2image", family: "sdxl" },
  { method: "text2image", family: "pony" },
];
const KREA2_SUPPORTS = [{ method: "text2image", family: "krea2" }];
const Z_IMAGE_SUPPORTS = [{ method: "text2image", family: "z-image" }];
/** Qwen Image 2.1 and its turbo distill are separate registry families. */
const QWEN_IMAGE_SUPPORTS = [
  { method: "text2image", family: "qwen-image" },
  { method: "text2image", family: "qwen-image-turbo" },
];

const LORA_CATALOG = [
  {
    id: "detail_tweaker_xl",
    label: "Detail Tweaker XL",
    file: "_community\\sdxl\\detail_tweaker_xl.safetensors",
    defaultStrength: 1.5,
    triggerWords: [],
    supports: SDXL_SUPPORTS,
  },
  {
    id: "xl_more_art_full",
    label: "xl_more_art-full",
    file: "_community\\sdxl\\xl_more_art_full_v1.safetensors",
    defaultStrength: 0.8,
    triggerWords: ["Aerial"],
    supports: SDXL_SUPPORTS,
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
    supports: SDXL_SUPPORTS,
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
    supports: SDXL_SUPPORTS,
  },
  {
    id: "hand_detail_xl",
    label: "Hand Detail XL",
    file: "_community\\sdxl\\hand_detail_xl.safetensors",
    defaultStrength: 0.8,
    triggerWords: ["hand"],
    supports: SDXL_SUPPORTS,
  },
  {
    id: "ultrareal_krea2",
    label: "UltraReal Krea 2",
    file: "_community\\krea2\\ultra_real_krea2_v3.safetensors",
    defaultStrength: 0.7,
    triggerWords: [],
    supports: KREA2_SUPPORTS,
  },
  {
    id: "realistic_snapshot_zit",
    label: "Realistic Snapshot Z-Image",
    file: "_community\\z-image\\RealisticSnapshot-Zimage-Turbov5.safetensors",
    defaultStrength: 0.6,
    triggerWords: [],
    supports: Z_IMAGE_SUPPORTS,
  },
  {
    id: "film_texture_qwen21",
    label: "35mm Film Texture Qwen 2.1",
    file: "_community\\qwen-image\\krea2_film_texture_qwen21_r64_000002500.safetensors",
    defaultStrength: 0.6,
    triggerWords: [],
    supports: QWEN_IMAGE_SUPPORTS,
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
