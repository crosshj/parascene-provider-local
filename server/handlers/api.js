"use strict";

const fs = require("fs");
const path = require("path");

const { sendJson, readJson } = require("../lib/http.js");
const {
  enqueueGenerationJob,
  getJob,
  linePlace,
  occupancyPeek,
} = require("../lib/scheduler.js");

function inFlightPollBody(job) {
  const body = {
    async: true,
    status: job.status,
    job_id: job.id,
  };
  if (job.status === "pending") {
    const line = linePlace(job.id);
    if (line) Object.assign(body, line);
  }
  return body;
}
const { buildComfyArgs } = require("../lib/comfy-args.js");
const { listUsablePublicLoras } = require("../lib/lora-files.js");
const { startOrJoin } = require("../lib/generation-uniqueness.js");
const {
  BASE_PROVIDER_CAPABILITIES,
} = require("../configs/provider-api-config.js");
const { buildCapabilityMatrix } = require("../configs/api-model-aliases.js");
const { OUTPUT_TTL_SECONDS, expiresAtFromNow } = require("../lib/retention.js");

function resolveMethodCredits(method) {
  const value = BASE_PROVIDER_CAPABILITIES?.methods?.[method]?.credits;
  return typeof value === "number" ? value : 0;
}

function contentTypeForArtifactFilename(fileName) {
  const ext = path.extname(String(fileName || "")).toLowerCase();
  if (ext === ".mp4") return "video/mp4";
  if (ext === ".webm") return "video/webm";
  if (ext === ".mov") return "video/quicktime";
  if (ext === ".gif") return "image/gif";
  if (ext === ".mp3") return "audio/mpeg";
  if (ext === ".wav") return "audio/wav";
  if (ext === ".flac") return "audio/flac";
  if (ext === ".m4a") return "audio/mp4";
  return "application/octet-stream";
}

function isVideoArtifactJob(job) {
  if (job.result?.media_kind === "video") return true;
  const ct = contentTypeForArtifactFilename(job.result?.file_name || "");
  return ct.startsWith("video/");
}

function isAudioArtifactJob(job) {
  if (job.result?.media_kind === "audio") return true;
  const ct = contentTypeForArtifactFilename(job.result?.file_name || "");
  return ct.startsWith("audio/");
}

// Shared API key for simple bearer auth.
// For now we allow a hardcoded default; in production this should be set via env.
const PARASCENE_API_KEY =
  process.env.PARASCENE_API_KEY || "parascene-local-dev-token";

// In-memory job store for stub (non-text2image) jobs only.
const stubJobs = new Map();

// const DEFAULT_ALLOWED_SD15 = [
//   "cyberrealistic_v20",
//   "deliberate_v11",
//   "realisticVisionV60B1_v60B1VAE",
//   "dreamShaper_8_pruned",
//   "revAnimated_v122",
//   "rpg_v5",
//   "toonAme_version20",
//   "lofi_V2pre",
//   "qgo10b_qgo10b",
//   "liberty_main",
// ];

// // Kept as reference for future provider filtering tweaks.
// const DEFAULT_ALLOWED_SDXL = [
//   "cyberrealisticPony_v130",
//   "dreamshaperXL_turboDpmppSDE",
//   "illustriousXL20_v20",
//   "juggernautXL_v7Rundiffusion",
//   "juggernautXL_v9Rdphoto2Lightning",
//   "ponyRealism_V23",
//   "protovisionXLHighFidelity3D_releaseV660Bakedvae",
//   "realcartoonXL_v6",
//   "realDream_sdxlLightning1",
//   "sd_xl_base_1.0",
//   "sd_xl_turbo_1.0_fp16",
//   "zavychromaxl_v40",
// ];

// function getAllowedSdxlSet() {
//   const raw = process.env.API_ALLOWED_SDXL_MODELS;
//   const names =
//     typeof raw === "string" && raw.trim()
//       ? raw
//           .split(",")
//           .map((s) => s.trim())
//           .filter(Boolean)
//       : DEFAULT_ALLOWED_SDXL;
//   return new Set(names);
// }

// function getAllowedSd15Set() {
//   const raw = process.env.API_ALLOWED_SD15_MODELS;
//   const names =
//     typeof raw === "string" && raw.trim()
//       ? raw
//           .split(",")
//           .map((s) => s.trim())
//           .filter(Boolean)
//       : DEFAULT_ALLOWED_SD15;
//   return new Set(names);
// }

function getBearerToken(req) {
  const header = req.headers["authorization"] || req.headers["Authorization"];
  if (!header || typeof header !== "string") return null;
  const parts = header.split(" ");
  if (parts.length !== 2) return null;
  if (parts[0] !== "Bearer") return null;
  return parts[1] || null;
}

function applyMethodFieldDefaults(method, args) {
  const methodDef = BASE_PROVIDER_CAPABILITIES?.methods?.[method];
  if (!methodDef?.fields) return args;
  const out = { ...args };
  for (const [fieldName, fieldDef] of Object.entries(methodDef.fields)) {
    if (!(fieldName in out) && fieldDef.default !== undefined) {
      out[fieldName] = fieldDef.default;
    }
  }
  return out;
}

function occupancyQueryBody(queryMethod, args) {
  const targetMethod =
    typeof args?.method === "string" ? args.method.trim() : "";
  const methodDef = targetMethod
    ? BASE_PROVIDER_CAPABILITIES?.methods?.[targetMethod]
    : null;
  const supported =
    queryMethod === "advanced_query" ? true : targetMethod ? Boolean(methodDef) : true;
  let cost = 0;
  if (typeof methodDef?.credits === "number") cost = methodDef.credits;
  else if (queryMethod === "advanced_query") cost = 0.1;
  return {
    supported,
    cost,
    ...occupancyPeek(),
  };
}

function ensureAuthorized(req, res) {
  const token = getBearerToken(req);
  if (!token || token !== PARASCENE_API_KEY) {
    sendJson(res, 401, {
      error: "Unauthorized",
      message: "Missing or invalid bearer token.",
    });
    return false;
  }
  return true;
}

function handleApiGet(req, res) {
  if (!ensureAuthorized(req, res)) return;

  const payload = JSON.parse(JSON.stringify(BASE_PROVIDER_CAPABILITIES));
  payload.loras = listUsablePublicLoras();
  payload.status = "operational";
  payload.last_check_at = new Date().toISOString();
  payload.capability_matrix = buildCapabilityMatrix();
  payload.retention = {
    input_ttl_seconds: Number(process.env.INPUT_TTL_SECONDS) || 86400,
    output_ttl_seconds: OUTPUT_TTL_SECONDS,
    note: "Uploaded inputs expire in ~24h; API outputs expire ~1h after completion. Copy outputs you need.",
  };
  sendJson(res, 200, payload);
}

/**
 * Create a stub job (e.g. echo) for non–text2image methods. Used for testing the poll flow.
 */
function createStubJob({ method, args }) {
  const jobId = `job_${Date.now().toString(36)}_${Math.random()
    .toString(36)
    .slice(2, 8)}`;
  const job = {
    id: jobId,
    method,
    args,
    status: "pending",
    created_at: new Date().toISOString(),
    result: null,
    error: null,
  };
  stubJobs.set(jobId, job);
  setTimeout(() => {
    const current = stubJobs.get(jobId);
    if (!current || current.status !== "pending") return;
    if (current.method === "echo") {
      current.result = { echoed: current.args || {} };
    } else {
      current.result = { message: "Completed", method: current.method };
    }
    current.status = "succeeded";
    current.completed_at = new Date().toISOString();
    stubJobs.set(jobId, current);
  }, 150);
  return job;
}

async function handleApiPost(req, res, ctx = {}) {
  if (!ensureAuthorized(req, res)) return;

  let body;
  try {
    body = await readJson(req);
  } catch (err) {
    return sendJson(res, 400, { error: err.message || "Invalid JSON body." });
  }

  const method = typeof body.method === "string" ? body.method.trim() : "";
  const args = body && typeof body.args === "object" ? body.args : {};

  if (!method) {
    return sendJson(res, 400, { error: "Missing required field: method" });
  }

  // Occupancy peek: no job, no charge. `query` (Direct) and `advanced_query` (Parascene).
  if (method === "query" || method === "advanced_query") {
    return sendJson(res, 200, occupancyQueryBody(method, args));
  }

  // Poll: args.job_id present — return current status or final result.
  const jobId = typeof args.job_id === "string" ? args.job_id.trim() : "";
  if (jobId) {
    const job = getJob(jobId) || stubJobs.get(jobId);
    if (!job) {
      return sendJson(res, 404, {
        async: true,
        error: "Job not found",
        job_id: jobId,
      });
    }
    if (job.status === "pending" || job.status === "running") {
      return sendJson(res, 202, inFlightPollBody(job));
    }
    if (job.status === "failed") {
      return sendJson(res, 200, {
        async: true,
        status: job.status,
        job_id: job.id,
        result: job.result,
      });
    }
    // The score is kept in the job record, so it outlives the audio file.
    if (args.artifact === "score") {
      const score = job.result?.score;
      return score
        ? sendJson(res, 200, { job_id: job.id, score })
        : sendJson(res, 404, { error: "No score for this job", job_id: job.id });
    }
    if (job.data_removed || job.result?.data_removed) {
      return sendJson(res, 410, {
        async: true,
        status: job.status,
        job_id: job.id,
        error: "Output data removed (retention TTL expired).",
        data_removed: true,
      });
    }
    // Succeeded: stream artifact (infer video vs image so method/registry stays consistent).
    if (job.result?.file_name && ctx.outputDir) {
      const filePath = path.join(ctx.outputDir, job.result.file_name);
      if (isVideoArtifactJob(job) || isAudioArtifactJob(job)) {
        return fs.readFile(filePath, (err, data) => {
          if (err) {
            return sendJson(res, 500, {
              async: true,
              error: isAudioArtifactJob(job)
                ? "Audio file missing"
                : "Video file missing",
              job_id: job.id,
            });
          }
          const ct = contentTypeForArtifactFilename(job.result.file_name);
          const headers = {
            "Content-Type": ct,
            "Content-Length": String(data.length),
            "Cache-Control": "no-cache",
            "X-Credits": String(job.credits ?? resolveMethodCredits(job.method)),
          };
          if (job.result.score) headers["X-Score"] = "1";
          res.writeHead(200, headers);
          res.end(data);
        });
      }
      if (job.method === "text2image" || job.method === "image2image") {
        return fs.readFile(filePath, (err, data) => {
          if (err) {
            return sendJson(res, 500, {
              async: true,
              error: "Image file missing",
              job_id: job.id,
            });
          }
          const headers = {
            "Content-Type": "image/png",
            "Content-Length": String(data.length),
            "Cache-Control": "no-cache",
            "X-Image-Color": "#000000",
            "X-Image-Width": String(job.imageWidth ?? job.result.width ?? ""),
            "X-Image-Height": String(job.imageHeight ?? job.result.height ?? ""),
            "X-Credits": String(job.credits ?? resolveMethodCredits(job.method)),
          };
          if (job.result.seed != null)
            headers["X-Seed"] = String(job.result.seed);
          if (job.result.elapsed_ms != null)
            headers["X-Elapsed-Ms"] = String(job.result.elapsed_ms);
          if (job.result.family != null)
            headers["X-Family"] = String(job.result.family);
          if (job.result.model != null)
            headers["X-Model"] = String(path.basename(job.result.model));
          res.writeHead(200, headers);
          res.end(data);
        });
      }
      // Other succeeded files (video methods without media_kind, etc.): still stream bytes.
      return fs.readFile(filePath, (err, data) => {
        if (err) {
          return sendJson(res, 500, {
            async: true,
            error: "Output file missing",
            job_id: job.id,
            status: job.status,
          });
        }
        const ct = contentTypeForArtifactFilename(job.result.file_name);
        const headers = {
          "Content-Type":
            ct.startsWith("video/") ||
            ct.startsWith("image/") ||
            ct.startsWith("audio/")
              ? ct
              : "application/octet-stream",
          "Content-Length": String(data.length),
          "Cache-Control": "no-cache",
          "X-Credits": String(job.credits ?? resolveMethodCredits(job.method)),
        };
        res.writeHead(200, headers);
        res.end(data);
      });
    }
    // Fallback: succeeded but no file on disk — return JSON.
    return sendJson(res, 200, {
      async: true,
      status: job.status,
      job_id: job.id,
      result: job.result,
    });
  }

  // Start: no args.job_id — create job and return 202 with job_id.
  if (
    method === "text2image" ||
    method === "image2image" ||
    method === "text2video" ||
    method === "image2video" ||
    method === "audio2video" ||
    method === "video2video" ||
    method === "reference2video" ||
    method === "text2audio" ||
    method === "audio2audio"
  ) {
    if (!ctx.outputDir) {
      return sendJson(res, 503, { error: "OUTPUT_DIR not configured" });
    }
    const resolvedArgs = applyMethodFieldDefaults(method, args);
    let started;
    try {
      started = await startOrJoin({
        method,
        args: resolvedArgs,
        getJob,
        create: async ({ fingerprint }) => {
          const comfyArgs = await buildComfyArgs(
            { ...resolvedArgs, method },
            ctx.outputDir,
          );
          const alwaysNext = resolvedArgs.always_next === true;
          const maxBid = Number(resolvedArgs.max_bid);
          return enqueueGenerationJob(
            {
              ...comfyArgs,
              ...(fingerprint ? { fingerprint } : {}),
              always_next: alwaysNext,
              max_bid: alwaysNext
                ? 51
                : Number.isFinite(maxBid)
                  ? maxBid
                  : 0,
            },
            ctx.outputDir,
          );
        },
      });
    } catch (err) {
      return sendJson(res, 400, { error: err.message });
    }
    if (started.error) {
      return sendJson(res, 400, { error: started.error });
    }
    return sendJson(res, 202, {
      ...inFlightPollBody(started.job),
      expires_at:
        started.job.result?.expires_at ||
        expiresAtFromNow(OUTPUT_TTL_SECONDS),
      ...started.fields,
    });
  }

  const job = createStubJob({ method, args });
  return sendJson(res, 202, inFlightPollBody(job));
}

module.exports = {
  handleApiGet,
  handleApiPost,
  applyMethodFieldDefaults,
  ensureAuthorized,
  contentTypeForArtifactFilename,
};
