/* eslint-env jest */
"use strict";

const fs = require("fs");
const os = require("os");
const path = require("path");

const dir = fs.mkdtempSync(path.join(os.tmpdir(), "release-nodes-"));
process.env.DATA_ROOT = dir;
const { releaseNodesArgs } = require("../server/generator/managed-instance.js");

describe("custom nodes for the managed ComfyUI", () => {
  beforeAll(() => jest.spyOn(console, "log").mockImplementation(() => {}));
  afterAll(() => {
    jest.restoreAllMocks();
    fs.rmSync(dir, { recursive: true, force: true });
  });

  it("come from the release the server runs from", () => {
    const [flag, file] = releaseNodesArgs();
    expect(flag).toBe("--extra-model-paths-config");
    expect(file).toBe(path.join(dir, "runtime", "comfy-release-nodes.yaml"));
    const nodes = JSON.parse(fs.readFileSync(file, "utf8")).parascene_release.custom_nodes;
    expect(nodes).toBe(path.join(__dirname, "..", "custom_nodes"));
    expect(fs.existsSync(path.join(nodes, "score_synth", "__init__.py"))).toBe(true);
  });

  it("add nothing when the release has none", () => {
    expect(releaseNodesArgs(dir)).toEqual([]);
  });
});
