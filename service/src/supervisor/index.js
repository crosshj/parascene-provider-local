"use strict";

const http = require("http");
const path = require("path");
const fs = require("fs");
const os = require("os");
const { spawn } = require("child_process");

const { getServiceRoot, loadConfig } = require("../config");
const { createLogger } = require("../utils/logger");
const { healthzHandler } = require("../api/healthz");
const { createStatusHandler } = require("../api/status");
const { createLogsHandler } = require("../api/logs");
const { createGitHubWebhookHandler } = require("../api/githubWebhook");
const { UpdateQueue } = require("../updater/updateQueue");
const { proxyRequest, isServiceRoute } = require("./proxy");
const {
  resolveReleaseRoot,
  startNodeApp,
  waitForHealth,
  getHealthJson,
  cleanupWorkerPid,
  assertPortServesReleaseOrFree,
  writeSchedulerHold,
  clearSchedulerHold,
  waitForComfyIdle,
} = require("./nodeAppManager");
const { readDeployState, writeDeployState } = require("./deployState");
const {
  readNodeRollout,
  writeNodeRollout,
} = require("./nodeRolloutState");

const serviceRoot = getServiceRoot(__dirname);
const config = loadConfig(serviceRoot);
const log = createLogger(config.dataRoot || serviceRoot);

const startTime = Date.now();
const GPU_POLL_INTERVAL_MS = Number.parseInt(
  process.env.GPU_PROBE_INTERVAL_MS || "30000",
  10,
);
// One failed nvidia-smi is common under heavy GPU load; a rollout with no
// drain kills every in-flight request, so only act on a sustained failure.
const GPU_DEGRADED_RESTART_THRESHOLD = Math.max(
  1,
  Number.parseInt(process.env.GPU_DEGRADED_RESTART_THRESHOLD || "3", 10) || 3,
);
let gpuDegradedStreak = 0;
let updateQueue;
let restartRequested = false;
let activeNodeTarget = null;
let nodeAppProcess = null;
let gpuPollTimer = null;
let lastNodeRollout = readNodeRollout(config.dataRoot || serviceRoot);

function noteNodeRollout(record) {
  const dataRoot = config.dataRoot || serviceRoot;
  try {
    lastNodeRollout = writeNodeRollout(dataRoot, record);
  } catch (err) {
    log.warn("orchestrator.rollout.state_write_failed", { error: err.message });
    lastNodeRollout = {
      ok: Boolean(record.ok),
      at: record.at || new Date().toISOString(),
      source: record.source || "rollout",
      releaseDir: record.releaseDir || null,
      port: record.port ?? null,
      error: record.ok ? null : String(record.error || "cutover failed"),
    };
  }
}

// Shared shutdown function accessible to requestServiceRestart
let shutdownFn;

function ensureDirs() {
  const root = config.dataRoot || serviceRoot;
  const runtimeDir = path.join(root, "runtime");
  const logsDir = path.join(root, "logs");
  const outputsDir = path.join(root, "outputs");
  for (const dir of [runtimeDir, logsDir, outputsDir]) {
    try {
      fs.mkdirSync(dir, { recursive: true });
    } catch (err) {
      log.error("service.start", { error: err.message, dir });
    }
  }
}

function getStatusState() {
  let gpu = {};
  const gpuStatePath = path.join(config.dataRoot || serviceRoot, "runtime", "gpu-state.json");
  try {
    if (fs.existsSync(gpuStatePath)) {
      const raw = fs.readFileSync(gpuStatePath, "utf8");
      gpu = JSON.parse(raw);
    }
  } catch (_) {
    // use empty gpu if file missing or invalid
  }
  return {
    serviceRoot,
    version: config.version,
    uptimeMs: Date.now() - startTime,
    gpu,
    updater: updateQueue ? updateQueue.getStatus() : {},
    nodeRollout: lastNodeRollout,
  };
}

function fetchGpuFromNodeApp(target) {
  return new Promise((resolve) => {
    const req = http.request(
      {
        host: target.host,
        port: target.port,
        path: "/api/gpu",
        method: "GET",
        timeout: 10000,
      },
      (res) => {
        let raw = "";
        res.on("data", (chunk) => {
          raw += chunk;
        });
        res.on("end", () => {
          try {
            resolve(raw ? JSON.parse(raw) : null);
          } catch {
            resolve(null);
          }
        });
      },
    );
    req.on("error", () => resolve(null));
    req.on("timeout", () => {
      req.destroy();
      resolve(null);
    });
    req.end();
  });
}

function pollGpuAndEscalate() {
  const target = activeNodeTarget;
  if (!target) {
    return;
  }
  fetchGpuFromNodeApp(target).then((gpu) => {
    if (!gpu) {
      return;
    }
    const dataRoot = config.dataRoot || serviceRoot;
    const gpuStatePath = path.join(dataRoot, "runtime", "gpu-state.json");
    try {
      fs.mkdirSync(path.join(dataRoot, "runtime"), { recursive: true });
      fs.writeFileSync(gpuStatePath, JSON.stringify(gpu, null, 2));
    } catch (err) {
      log.warn("gpu.state.write_failed", { error: err.message });
    }
    if (gpu.status !== "degraded") {
      if (gpuDegradedStreak > 0) {
        log.info("gpu.probe.recovered", { previousStreak: gpuDegradedStreak });
      }
      gpuDegradedStreak = 0;
      return;
    }
    gpuDegradedStreak += 1;
    if (gpuDegradedStreak < GPU_DEGRADED_RESTART_THRESHOLD) {
      log.warn("gpu.probe.degraded", {
        streak: gpuDegradedStreak,
        threshold: GPU_DEGRADED_RESTART_THRESHOLD,
        gpuLastError: gpu.lastError,
      });
      return;
    }
    gpuDegradedStreak = 0;
    log.warn("gpu.probe.escalate.nodeapp.restart", {
      gpuStatus: gpu.status,
      gpuLastError: gpu.lastError,
      threshold: GPU_DEGRADED_RESTART_THRESHOLD,
    });
    // Recovery from a degraded GPU must not wait on the engine it is
    // recovering — a hung prompt would block the drain for its full timeout.
    performNodeRollout(resolveReleaseRoot(config.dataRoot), {
      drainTimeoutMs: 0,
      reason: "gpu_degraded",
    }).catch((err) => {
      log.error("gpu.probe.escalate.nodeapp.failed", { error: err.message });
    });
  });
}

function startGpuPollLoop() {
  if (gpuPollTimer) {
    return;
  }
  gpuPollTimer = setInterval(pollGpuAndEscalate, GPU_POLL_INTERVAL_MS);
}

function stopGpuPollLoop() {
  if (gpuPollTimer) {
    clearInterval(gpuPollTimer);
    gpuPollTimer = null;
  }
}

function requestServiceRestart(details = {}) {
  if (restartRequested) {
    log.warn("service.restart.already_requested", details);
    return;
  }

  restartRequested = true;
  log.warn("service.restart.requested", {
    strategy: "process_exit_with_graceful_shutdown",
    ...details,
  });

  setTimeout(() => {
    if (shutdownFn) {
      shutdownFn("restart_from_updater");
    } else {
      log.error("service.restart.shutdown_unavailable", details);
      process.exit(1);
    }
  }, 250);
}

function main() {
  ensureDirs();

  // A rollout that died mid-drain leaves runtime/scheduler.hold behind, which
  // would freeze job starts. Any hold predating this process is stale.
  clearSchedulerHold(config.dataRoot || serviceRoot, log);

  const serviceAccount = process.env.USERNAME || process.env.USER || "unknown";
  const workingDir = process.cwd();
  const hostname = os.hostname();

  log.info("service.start", {
    timestamp: new Date().toISOString(),
    hostname,
    version: config.version,
    serviceAccount,
    workingDirectory: workingDir,
    processPid: process.pid,
  });

  const nodeAppActivePort = config.ports?.nodeAppActive ?? 3091;
  const nodeAppStagingPort = config.ports?.nodeAppStaging ?? 3092;

  async function performNodeRollout(releaseDir, rolloutOpts = {}) {
    const stagingPort =
      (activeNodeTarget?.port === nodeAppActivePort
        ? nodeAppStagingPort
        : nodeAppActivePort);
    const releaseRoot = releaseDir || resolveReleaseRoot(config.dataRoot);
    const dataRoot = config.dataRoot || serviceRoot;

    const reason = rolloutOpts.reason || "deploy";
    let inFlight = null;
    if (activeNodeTarget) {
      try {
        const health = await getHealthJson(
          activeNodeTarget.host,
          activeNodeTarget.port,
          3000,
        );
        inFlight = {
          runningJobs: health?.jobs?.runningCount ?? null,
          comfyRunning: health?.comfy?.queue?.queue_running?.length ?? null,
          comfyPending: health?.comfy?.queue?.queue_pending?.length ?? null,
        };
      } catch (err) {
        inFlight = { healthError: err.message };
      }
    }
    log.warn("orchestrator.rollout.start", {
      reason,
      drainTimeoutMs: rolloutOpts.drainTimeoutMs,
      fromPort: activeNodeTarget?.port,
      toPort: stagingPort,
      releaseDir: releaseRoot,
      inFlight,
    });

    // Stop taking the next GPU job, then wait for the one already in Comfy.
    writeSchedulerHold(dataRoot, log);
    try {
      if (activeNodeTarget) {
        try {
          const drain = await waitForComfyIdle(
            activeNodeTarget.host,
            activeNodeTarget.port,
            { log, timeoutMs: rolloutOpts.drainTimeoutMs },
          );
          log.info("orchestrator.rollout.drain", drain);
        } catch (err) {
          log.warn("orchestrator.rollout.drain_failed", { error: err.message });
        }
      }

      // Get previous server's generation engine PID (Comfy) so we can clean it up after we tear down the old process.
      let previousWorkerPid = null;
      if (activeNodeTarget) {
        try {
          const health = await getHealthJson(
            activeNodeTarget.host,
            activeNodeTarget.port,
            3000,
          );
          const pid = health?.worker?.pid;
          if (pid != null && Number.isInteger(pid)) {
            previousWorkerPid = pid;
          }
        } catch (err) {
          log.warn("orchestrator.rollout.health_fetch", {
            error: err.message,
            port: activeNodeTarget.port,
          });
        }
      }

      // Fail closed if staging already has a different release (avoids silent cutover to a stale listener).
      await assertPortServesReleaseOrFree(
        "127.0.0.1",
        stagingPort,
        releaseRoot,
      );

      const child = startNodeApp({
        releaseRoot,
        port: stagingPort,
        dataRoot,
        log,
        skipOrphanCleanup: true,
      });
      try {
        await waitForHealth("127.0.0.1", stagingPort, undefined, {
          expectedReleaseRoot: releaseRoot,
          child,
        });
      } catch (err) {
        try {
          child.kill("SIGTERM");
        } catch (_) {}
        throw err;
      }

      const oldProcess = nodeAppProcess;
      activeNodeTarget = { host: "127.0.0.1", port: stagingPort };
      nodeAppProcess = child;
      if (oldProcess && oldProcess !== child) {
        try {
          oldProcess.kill("SIGTERM");
        } catch (_) {}
      }

      if (previousWorkerPid != null) {
        cleanupWorkerPid(previousWorkerPid, log);
      }

      writeDeployState(dataRoot, {
        currentReleaseDir: releaseRoot,
        activeNodePort: stagingPort,
      });
      log.info("orchestrator.nodeapp.rolled", {
        reason,
        port: stagingPort,
        releaseDir: releaseRoot,
        previousWorkerPid: previousWorkerPid ?? undefined,
      });
      noteNodeRollout({
        ok: true,
        source: "rollout",
        releaseDir: releaseRoot,
        port: stagingPort,
      });
    } catch (err) {
      noteNodeRollout({
        ok: false,
        source: "rollout",
        releaseDir: releaseRoot,
        port: stagingPort,
        error: err.message,
      });
      throw err;
    } finally {
      // New Node waits on this file. Drop it after cutover (or on failure so
      // the live scheduler is not left paused).
      clearSchedulerHold(dataRoot, log);
    }
  }

  function performEngineRecycle() {
    log.info("orchestrator.engine.recycle.requested", {});
    // Node rollout drains the current Comfy prompt, then SIGTERM of Node
    // stops Comfy. The new process warms Comfy and replays persisted jobs.
  }

  updateQueue = new UpdateQueue({
    serviceRoot,
    dataRoot: config.dataRoot,
    log,
    onRestartRequired: requestServiceRestart,
    onRollingNodeRollout: performNodeRollout,
    onRollingEngineRecycle: performEngineRecycle,
  });
  updateQueue.start();

  startGpuPollLoop();

  const statusHandler = createStatusHandler(getStatusState);
  const logsHandler = createLogsHandler({ servicePath: log.path });
  const githubWebhookHandler = createGitHubWebhookHandler({
    config,
    log,
    updateQueue,
  });

  const server = http.createServer((req, res) => {
    const urlPath = req.url?.split("?")[0] || "/";

    if (isServiceRoute(urlPath)) {
      if (req.method === "GET" && urlPath === "/healthz") {
        return healthzHandler(req, res);
      }
      if (req.method === "GET" && urlPath === "/status") {
        return statusHandler(req, res);
      }
      if (req.method === "GET" && urlPath === "/logs") {
        return logsHandler(req, res);
      }
      if (req.method === "POST" && urlPath === "/webhooks/github") {
        githubWebhookHandler(req, res).catch((err) => {
          log.error("webhook.github.unhandled", { error: err.message });
          if (!res.headersSent) {
            res.statusCode = 500;
            res.setHeader("Content-Type", "application/json");
            res.end(JSON.stringify({ error: "Internal error" }));
          }
        });
        return;
      }
    }

    if (!activeNodeTarget) {
      res.statusCode = 503;
      res.setHeader("Content-Type", "application/json");
      res.end(
        JSON.stringify({
          error: "Service Unavailable",
          message: "Node app backend not ready",
        }),
      );
      return;
    }

    proxyRequest(req, res, activeNodeTarget, log);
  });

  server.listen(config.port, () => {
    log.info("service.listen", { port: config.port });

    const releaseRoot = resolveReleaseRoot(config.dataRoot);

    (async () => {
      try {
        const child = startNodeApp({
          releaseRoot,
          port: nodeAppActivePort,
          dataRoot: config.dataRoot || serviceRoot,
          log,
        });
        nodeAppProcess = child;
        await waitForHealth("127.0.0.1", nodeAppActivePort, undefined, {
          expectedReleaseRoot: releaseRoot,
          child,
        });
        activeNodeTarget = { host: "127.0.0.1", port: nodeAppActivePort };
        log.info("orchestrator.nodeapp.ready", {
          port: nodeAppActivePort,
          releaseRoot,
        });
        noteNodeRollout({
          ok: true,
          source: "start",
          releaseDir: releaseRoot,
          port: nodeAppActivePort,
        });
        writeDeployState(config.dataRoot, {
          currentReleaseDir: releaseRoot,
          activeNodePort: nodeAppActivePort,
        });
      } catch (err) {
        noteNodeRollout({
          ok: false,
          source: "start",
          releaseDir: releaseRoot,
          port: nodeAppActivePort,
          error: err.message,
        });
        log.error("orchestrator.nodeapp.start_failed", {
          error: err.message,
          port: nodeAppActivePort,
          releaseRoot,
        });
        if (nodeAppProcess) {
          try {
            nodeAppProcess.kill("SIGTERM");
          } catch (_) {}
          nodeAppProcess = null;
        }
      }
    })();
  });

  server.on("error", (err) => {
    log.error("service.listen.error", { error: err.message });
    process.exitCode = 1;
    shutdown("listen_error");
  });

  let shuttingDown = false;
  async function shutdown(reason) {
    if (shuttingDown) {
      return;
    }
    shuttingDown = true;
    const isDeploymentRestart = reason === "restart_from_updater";
    log.info("service.stop", {
      reason,
      type: isDeploymentRestart ? "deployment_restart" : "shutdown",
      timestamp: new Date().toISOString(),
    });
    if (isDeploymentRestart && activeNodeTarget) {
      // A service-code deploy restarts the whole supervisor, which tears down
      // Node and Comfy. Same rule as a rolling deploy: never kill a prompt on
      // the GPU. Hold the scheduler and let the in-flight generation finish.
      // The hold file is intentionally left behind; the next boot clears it.
      writeSchedulerHold(config.dataRoot || serviceRoot, log);
      try {
        const drain = await waitForComfyIdle(
          activeNodeTarget.host,
          activeNodeTarget.port,
          { log },
        );
        log.info("service.stop.drain", drain);
      } catch (err) {
        log.warn("service.stop.drain_failed", { error: err.message });
      }
    }
    if (nodeAppProcess) {
      try {
        nodeAppProcess.kill("SIGTERM");
      } catch (err) {
        log.error("service.stop.nodeapp.error", { error: err.message });
      }
      nodeAppProcess = null;
    }
    activeNodeTarget = null;

    try {
      if (updateQueue) {
        await updateQueue.stop();
      }
    } catch (err) {
      log.error("service.stop.updater.error", { error: err.message });
    }
    stopGpuPollLoop();
    const exitCode = isDeploymentRestart ? 1 : 0;
    const forcedExitTimer = setTimeout(
      () => {
        log.warn("service.stop.force_exit", {
          reason,
          exitCode,
        });
        process.exit(exitCode);
      },
      Number.parseInt(process.env.SERVICE_STOP_FORCE_EXIT_MS || "10000", 10),
    );
    forcedExitTimer.unref();

    server.close(() => {
      clearTimeout(forcedExitTimer);
      // Use exit code 1 for deployment restarts so WinSW will auto-restart.
      // Use exit code 0 for normal shutdowns.
      process.exit(exitCode);
    });
  }

  // Make shutdown available to requestServiceRestart
  shutdownFn = shutdown;

  process.on("SIGTERM", () => {
    shutdown("SIGTERM");
  });

  process.on("SIGINT", () => {
    shutdown("SIGINT");
  });
}

main();
