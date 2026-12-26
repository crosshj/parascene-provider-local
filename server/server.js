"use strict";

const PORT = process.env.PORT;
const HOST = process.env.HOST;
if (!PORT || !HOST) {
  console.error("PORT and HOST env are required");
  process.exit(1);
}

const path = require("path");

const { createApp } = require("./lib/http.js");
const { getCacheVersion } = require("./lib/cache-version.js");
const { ensureManagedComfyReady } = require("./generator/index.js");

//handlers
const { handleHealth } = require("./handlers/health.js");
const { handleModels } = require("./handlers/models.js");
const { handleGpu } = require("./handlers/gpu.js");
const { handleOutputImage } = require("./handlers/outputs.js");
const { handlePublic } = require("./handlers/public.js");
const { handleGenerate } = require("./handlers/generate.js");
const {
  handleApiGet,
  handleApiPost,
  ensureAuthorized,
} = require("./handlers/api.js");
const { handleFilesPost, handleFilesGet } = require("./handlers/files.js");
const { handleLorasGet, handleLorasSync } = require("./handlers/loras.js");
const { registerCdnRoutes } = require("./handlers/cdn.js");
const { handleComfyInterrupt } = require("./handlers/comfy-control.js");
const { startRetentionSweeper } = require("./lib/retention.js");
const { startCdnSweeper } = require("./lib/cdn-store.js");
const { getComfyInputDir } = require("./lib/comfy-paths.js");
const {
  registerComfyReadyListener,
} = require("./generator/managed-instance.js");
const {
  getAllJobs,
  markDataRemoved,
  removeExpiredJobs,
  rehydratePersistedQueue,
  ensureQueueDraining,
} = require("./lib/scheduler.js");

registerComfyReadyListener(() => {
  rehydratePersistedQueue();
});

const ctx = {
  outputDir: process.env.OUTPUT_DIR || null,
  publicDir: path.join(__dirname, "public"),
  cacheVersion: getCacheVersion(__dirname),
};

const app = createApp(ctx);

// Provider API surface that follows the `/api` pattern.
app.get("/api", handleApiGet);
app.post("/api", handleApiPost);

app.get("/api/health", handleHealth);
app.get("/api/gpu", handleGpu);
app.get("/api/models", handleModels);
app.post("/api/generate", handleGenerate);
app.post("/api/files", (req, res, c) => {
  if (!ensureAuthorized(req, res)) return;
  return handleFilesPost(req, res, c);
});
app.get("/api/files/*", (req, res, c) => {
  if (!ensureAuthorized(req, res)) return;
  return handleFilesGet(req, res, c);
});
app.get("/api/loras", handleLorasGet);
app.post("/api/loras/sync", handleLorasSync);
app.post("/api/comfy/interrupt", (req, res, c) => {
  if (!ensureAuthorized(req, res)) return;
  return handleComfyInterrupt(req, res, c);
});
registerCdnRoutes(app);
app.get("/outputs/*", handleOutputImage);
app.get("*", handlePublic);

app.listen(Number(PORT), HOST, () => {
  console.log(`Server running at http://${HOST}:${PORT}/`);
  startRetentionSweeper({
    getComfyInputDir,
    getJobs: getAllJobs,
    markDataRemoved,
    removeExpiredJobs,
  });
  startCdnSweeper();
  // Watchdog: a waiting line with an idle scheduler must always get kicked,
  // even if every event-driven trigger somehow dropped the ball.
  const queueWatchdog = setInterval(() => {
    ensureQueueDraining();
  }, 30_000);
  if (typeof queueWatchdog.unref === "function") queueWatchdog.unref();
  if (!ctx.outputDir) {
    console.warn("[comfy] warm start skipped: OUTPUT_DIR not configured");
    rehydratePersistedQueue().catch((err) => {
      console.warn(`[jobs] rehydrate skipped: ${err.message}`);
    });
    return;
  }
  ensureManagedComfyReady()
    .then((status) => {
      console.log(
        `[comfy] warm start ready managed=${status.managed} pid=${status.pid ?? "n/a"}`,
      );
      return rehydratePersistedQueue();
    })
    .catch((err) => {
      console.warn(`[comfy] warm start skipped: ${err.message}`);
      return rehydratePersistedQueue();
    })
    .catch((err) => {
      console.warn(`[jobs] rehydrate skipped: ${err.message}`);
    });
});
