/* eslint-env jest */
"use strict";

const fs = require("fs");
const os = require("os");
const path = require("path");

process.env.DATA_ROOT = fs.mkdtempSync(path.join(os.tmpdir(), "score-synth-"));

jest.mock("../server/generator/audio-input.js", () => ({
  downloadAudioToComfyInput: jest.fn(async () => ["song.mp3"]),
}));

const { buildComfyArgs } = require("../server/lib/comfy-args.js");
const { buildWorkflowByFamily } = require("../server/workflows/_index.js");
const { extractYueScore } = require("../server/lib/yue-score.js");
const { BASE_PROVIDER_CAPABILITIES } = require("../server/configs/provider-api-config.js");

const ABC = "X:1\nM:4/4\nK:Dm\nD4 F4|";
const build = async (args) => {
  const { payload } = await buildComfyArgs(
    { method: "text2audio", model: "score_synth", prompt: "metal anime opening", seed: 5, ...args },
    os.tmpdir(),
  );
  return { payload, graph: buildWorkflowByFamily(payload) };
};

describe("Score Synth", () => {
  it("passes every option to the plan node", async () => {
    const { payload, graph } = await build({
      duration_seconds: 120, bpm: "176", key: "Em", lead_sound: "square", lyrics: "ignored",
    });
    expect(payload.expectAudio).toBe(true);
    expect(graph["5"].inputs).toMatchObject({
      style: "metal anime opening", seconds: 120, bpm: 176, key: "Em", lead_sound: "square", abc: "", seed: 5,
    });
    expect(graph["3"].inputs.value).toContain("TEMPO: exactly 176 BPM");
    expect(graph["3"].inputs.value).toContain("KEY: exactly Em");
    expect(graph["3"].inputs.value).toContain("88 bars");
    expect(graph["4"].inputs["sampling_mode.seed"]).toBe(5);
    expect(graph["0"].inputs.text).toContain("music: 176 BPM, Em, square lead");
  });

  it("works from a prompt alone", async () => {
    const { graph } = await build({ key: "auto", lead_sound: "auto", bpm: "", duration_seconds: null });
    expect(graph["5"].inputs).toMatchObject({ seconds: 0, bpm: 0, key: "", lead_sound: "auto" });
    expect(graph["3"].inputs.value).not.toMatch(/KEY|TEMPO/);
    expect(graph["3"].inputs.value).toContain("LENGTH: a full song");
  });

  it("ABC replaces the melody pass", async () => {
    const { graph } = await build({ abc: `  ${ABC}\n` });
    expect(graph["5"].inputs.abc).toBe(ABC);
    expect(graph["3"].inputs.value).toContain(ABC);
    expect(graph["7"]).toBeUndefined();
    expect(graph["8"].inputs.melodies).toBeUndefined();
    for (const node of Object.values(graph)) {
      for (const input of Object.values(node.inputs)) {
        if (Array.isArray(input)) expect(graph[input[0]]).toBeDefined();
      }
    }
  });

  it("a cover plays the score of its input audio", async () => {
    const cover = {
      method: "audio2audio", model: "score_synth_cover", input_audio_urls: ["https://cdn.example/a.mp3"],
    };
    const { payload, graph } = await build({ ...cover, bpm: 90, key: "Em", lead_sound: "bell", duration_seconds: 60, abc: ABC });
    expect(payload).toMatchObject({ managedWorkflowId: "audio2audio-score_synth_cover", expectAudio: true });
    expect(payload.abc).toBeUndefined();
    expect(graph["45"].inputs.audio).toBe("song.mp3");
    expect(graph["41"].inputs).toMatchObject({ mode: "full", audio: ["40", 0] });
    expect(graph["40"].inputs).toMatchObject({ audio: ["45", 0], duration: 290 });
    expect(graph["5"].inputs).toMatchObject({ abc: ["41", 0], seconds: 0, bpm: 90, key: "Em", lead_sound: "bell", seed: 5 });
    // The planner reads the request and the transcription together.
    expect(graph["4"].inputs.prompt).toEqual(["10", 0]);
    expect(graph["10"].inputs).toMatchObject({ string_a: ["3", 0], string_b: ["41", 0] });
    expect(graph["3"].inputs.value).toMatch(/Do not change them[^]*\n$/);
    expect(graph["3"].inputs.value).not.toContain("LENGTH");
    expect(graph["7"]).toBeUndefined();
    expect(Object.keys(graph)[0]).toBe("0");
    for (const node of Object.values(graph)) {
      for (const input of Object.values(node.inputs)) {
        if (Array.isArray(input)) expect(graph[input[0]]).toBeDefined();
      }
    }
    expect(extractYueScore({ 8: { text: [ABC] } }, payload, graph)).toEqual({ abc: ABC, mode: "melody", source: "transcribed" });
    await expect(build({ ...cover, input_audio_urls: [] })).rejects.toThrow(/input_audio_urls/);
    await expect(build({ ...cover, bpm: 20 })).rejects.toThrow(/Tempo must be/);
    const option = BASE_PROVIDER_CAPABILITIES.methods.audio2audio.fields.model.options.find((o) => o.value === "score_synth_cover");
    expect(Object.keys(option.fields)).toEqual(["bpm", "key", "lead_sound"]);
  });

  it.each([
    [{ duration_seconds: 900 }, /Length must be between 15 and 300/],
    [{ bpm: 20 }, /Tempo must be between 50 and 220/],
    [{ key: "H" }, /Unknown key "H"/],
    [{ lead_sound: "kazoo" }, /Unknown lead sound/],
    [{ abc: "just words" }, /needs a key line/],
  ])("refuses %j before queueing", async (args, message) => {
    await expect(build(args)).rejects.toThrow(message);
  });

  it("offers its own fields on the model option only", () => {
    const { fields } = BASE_PROVIDER_CAPABILITIES.methods.text2audio;
    const option = fields.model.options.find((o) => o.value === "score_synth");
    expect(Object.keys(option.fields)).toEqual(["duration_seconds", "bpm", "key", "lead_sound"]);
    expect(fields.duration_seconds).toBeUndefined();
  });

  it("returns ABC, like every other song model", () => {
    const input = { managedWorkflowId: "text2audio-score_synth" };
    const outputs = { 8: { text: [`${ABC}\n`] } };
    expect(extractYueScore(outputs, input)).toEqual({ abc: ABC, mode: "melody", source: "planned" });
    expect(extractYueScore(outputs, { ...input, abc: ABC }).source).toBe("supplied");
    expect(extractYueScore({ 8: { text: [""] } }, input)).toBeNull();
  });
});
