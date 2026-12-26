"use strict";

/**
 * API LoRAs. To add one: append an entry here, deploy, then call
 * POST /api/loras/sync to download it (see server/lib/lora-sync.js).
 * `source` is the Civitai version id and the SHA-256 of its file. `file` is the Comfy lora_name (relative to the
 * loras folder). The public capabilities list does not include `file` or `source`.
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
    source: {
      civitaiVersionId: 135867,
      sha256:
        "0d9bd1b873a7863e128b4672e3e245838858f71469a3cec58123c16c06f83bd7",
    },
    defaultStrength: 1.5,
    triggerWords: [],
    supports: SDXL_SUPPORTS,
  },
  {
    id: "xl_more_art_full",
    label: "xl_more_art-full",
    file: "_community\\sdxl\\xl_more_art_full_v1.safetensors",
    source: {
      civitaiVersionId: 152309,
      sha256:
        "15e31fe2b6ae2e77ee47a3ccdf27bd14f7b54ce27c6a58502875fdad26f34460",
    },
    defaultStrength: 0.8,
    triggerWords: ["Aerial"],
    supports: SDXL_SUPPORTS,
  },
  {
    id: "super_eye_detailer_xl",
    label: "Super Eye Detailer XL",
    file: "_community\\sdxl\\super_eye_detailer_xl.safetensors",
    source: {
      civitaiVersionId: 1071060,
      sha256:
        "a1342cb2bd91ddf8921e07702ec2d64288134ba0c4e5ce8985e659c5fe15753d",
    },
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
    source: {
      civitaiVersionId: 707763,
      sha256:
        "88c93dffe46e9fae0d69e0db3da131101230451a76dd55ea3a637584f4a08df5",
    },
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
    source: {
      civitaiVersionId: 294259,
      sha256:
        "74bf04cb1e0e76556694be03bc0dca928eedc4d53923fbc5d4a7fd07fcb63226",
    },
    defaultStrength: 0.8,
    triggerWords: ["hand"],
    supports: SDXL_SUPPORTS,
  },
  {
    id: "ultrareal_krea2",
    label: "UltraReal Krea 2",
    file: "_community\\krea2\\ultra_real_krea2_v3.safetensors",
    source: {
      civitaiVersionId: 3490007,
      sha256:
        "55b6d330e66be9f8a358f002a1d891f75777b6e37282ac13628b3b55ffe03fb6",
    },
    defaultStrength: 0.7,
    triggerWords: [],
    supports: KREA2_SUPPORTS,
  },
  {
    id: "vividly_surreal_krea2",
    label: "Vividly Surreal Krea 2",
    file: "_community\\krea2\\vividly_surreal_krea2.safetensors",
    source: {
      civitaiVersionId: 3147918,
      sha256:
        "7106916770584f0480bdebccc371ff00ec6c5a2434f6c128e1465e35ca4fa709",
    },
    defaultStrength: 0.5,
    triggerWords: [],
    supports: KREA2_SUPPORTS,
  },
  {
    id: "elegance_niji_krea2",
    label: "Elegance Niji Krea 2",
    file: "_community\\krea2\\elegance_niji_krea2_v1.safetensors",
    source: {
      civitaiVersionId: 3209626,
      sha256:
        "1a71faadb8a68220eb28883ee7ef7d0317a63b0995ce45a76fe927cd99675ceb",
    },
    defaultStrength: 0.9,
    triggerWords: [],
    supports: KREA2_SUPPORTS,
  },
  {
    id: "enhancer_krea2",
    label: "Krea 2 Enhancer",
    file: "_community\\krea2\\krea2_enhancer_v1.safetensors",
    source: {
      civitaiVersionId: 3070143,
      sha256:
        "ba9e60c6d23626f3a008dfb18b2298265acd0e9549f893b29a731dde48c6dbc3",
    },
    defaultStrength: 1,
    triggerWords: [],
    supports: KREA2_SUPPORTS,
  },
  {
    id: "realistic_snapshot_zit",
    label: "Realistic Snapshot Z-Image",
    file: "_community\\z-image\\RealisticSnapshot-Zimage-Turbov5.safetensors",
    source: {
      civitaiVersionId: 2617751,
      sha256:
        "182d7f92475b8d7f792203127738d31270403e86e007fdc7792d324a3406e556",
    },
    defaultStrength: 0.6,
    triggerWords: [],
    supports: Z_IMAGE_SUPPORTS,
  },
  {
    id: "film_texture_qwen21",
    label: "35mm Film Texture Qwen 2.1",
    file: "_community\\qwen-image\\krea2_film_texture_qwen21_r64_000002500.safetensors",
    source: {
      civitaiVersionId: 3416647,
      sha256:
        "b94be18fa55f8389bd65236690fe03f8609b006e2cc428bfda7235836b94ded8",
    },
    defaultStrength: 0.6,
    triggerWords: [],
    supports: QWEN_IMAGE_SUPPORTS,
  },
  // NSFW. The app only offers these to people who have NSFW turned on.
  {
    id: "verite_nsfw_krea2",
    label: "Krea 2 NSFW V4.3",
    file: "_community\\krea2\\krea2_nsfw_v4_3_exp.safetensors",
    source: {
      civitaiVersionId: 3147117,
      sha256:
        "6ec564e04eed317ae24093b4907004ac59a7c528d19d025bb41b4d719c4d16ec",
    },
    defaultStrength: 0.8,
    triggerWords: [],
    supports: KREA2_SUPPORTS,
  },
  {
    id: "mystic_xxx_zit",
    label: "Mystic XXX Z-Image",
    file: "_community\\z-image\\mystic_xxx_zit_v7.safetensors",
    source: {
      civitaiVersionId: 2855359,
      sha256:
        "f764a428f0f6331eb70dd10ae6927d5366040eb0ceeeb10b1acf236ed11d27b3",
    },
    defaultStrength: 0.8,
    triggerWords: [],
    supports: Z_IMAGE_SUPPORTS,
  },
  {
    id: "thesealpacas_nsfw_qwen21",
    label: "TheseAlpacas NSFW Qwen 2.1",
    file: "_community\\qwen-image\\thesealpacas_nsfw_qwen21_v2.safetensors",
    source: {
      civitaiVersionId: 3357315,
      sha256:
        "83aba822ad8ee10a1e836828f5088259d93bce7b5f3419b46dbc0258c2be46a9",
    },
    defaultStrength: 0.9,
    triggerWords: [],
    supports: QWEN_IMAGE_SUPPORTS,
  },
  // Characters. Ids and files are name_creator, matching the @tag, then the model family.
  {
    id: "phoebe_gwg_krea2",
    label: "Phoebe by GWGeek (Krea 2)",
    file: "_community\\krea2\\phoebe_gwg_v1.safetensors",
    source: {
      civitaiVersionId: 3532058,
      sha256:
        "a2b4c2ef287f63dbac6e4359d2a58137abea02297812f6a4a208e1ef2c5dc7c9",
    },
    defaultStrength: 1,
    triggerWords: [],
    supports: KREA2_SUPPORTS,
  },
  {
    id: "phoebe_gwg_zit",
    label: "Phoebe by GWGeek (Z-Image)",
    file: "_community\\z-image\\phoebe_gwg_v1.safetensors",
    source: {
      civitaiVersionId: 3531926,
      sha256:
        "ce061201aeae734e8c243ecff7bd37c102203590886c4d7ece5588ad4586335a",
    },
    defaultStrength: 1,
    triggerWords: [],
    supports: Z_IMAGE_SUPPORTS,
  },
];

const MAX_LORA_STACK = 20;

const byId = new Map(LORA_CATALOG.map((entry) => [entry.id, entry]));

function loraSupports(entry, method, family) {
  return (entry.supports || []).some(
    (item) => item.method === method && item.family === family,
  );
}

function listPublicLoras(filter = () => true) {
  return LORA_CATALOG.filter(filter).map((entry) => ({
    id: entry.id,
    label: entry.label,
    default_strength: entry.defaultStrength,
    trigger_words: entry.triggerWords.slice(),
    supports: entry.supports.map((item) => ({ ...item })),
  }));
}

/**
 * Turn a request `loras` array into the stack the workflow should apply.
 * Strength 0 means off and is left out. Anything else that cannot be applied throws,
 * because the picture would quietly come out without the person or look asked for:
 * an unknown id, a method or family it does not support, or a file `isUsable` rejects.
 */
function resolveLoraStack(raw, { method, family, isUsable = () => true } = {}) {
  if (!Array.isArray(raw) || !raw.length) return [];
  const stack = [];
  if (raw.length > MAX_LORA_STACK) {
    throw new Error(`Too many LoRAs. The most is ${MAX_LORA_STACK}.`);
  }
  for (const item of raw) {
    const id = String(item?.id || "").trim();
    const requested = Number(item?.strength);
    if (id && requested === 0 && item.strength != null) continue;
    const entry = byId.get(id);
    if (!entry) throw new Error(`Unknown LoRA: "${id}".`);
    if (!loraSupports(entry, method, family)) {
      throw new Error(`The LoRA "${entry.label}" does not work with this model.`);
    }
    if (!isUsable(entry)) {
      throw new Error(`The LoRA "${entry.label}" is not installed yet.`);
    }
    const strength = Number.isFinite(requested)
      ? requested
      : entry.defaultStrength;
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
