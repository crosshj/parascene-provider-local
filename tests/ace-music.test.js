/* eslint-env jest */
"use strict";

const fs = require("fs");
const os = require("os");
const path = require("path");

process.env.DATA_ROOT = fs.mkdtempSync(path.join(os.tmpdir(), "ace-music-"));

jest.mock("../server/generator/audio-input.js", () => ({
  downloadAudioToComfyInput: jest.fn(async () => ["song.mp3"]),
}));
const mockProbe = jest.fn();
jest.mock("../server/lib/video-prepare.js", () => ({
  ...jest.requireActual("../server/lib/video-prepare.js"),
  probeVideo: (...args) => mockProbe(...args),
}));

const { buildComfyArgs } = require("../server/lib/comfy-args.js");
const { buildWorkflowByFamily } = require("../server/workflows/_index.js");
const { extractYueScore, SCORE_NODES } = require("../server/lib/yue-score.js");
const { abcSeconds, captionForScore, lyricsSeconds } = require("../server/workflows/_ace-music.js");
const { BASE_PROVIDER_CAPABILITIES } = require("../server/configs/provider-api-config.js");

// Two voices, 8 bars of 4/4 at 120 BPM = 16 seconds.
const BARS = '"C"C4E4G4E4|C4E4G4E4|C4E4G4E4|C4E4G4E4|';
const ABC = `X:1\nM:4/4\nL:1/16\nQ:1/4=120\nK:Dm\n% verse\nV: Vocal\n${BARS}\nV: Ins\n${BARS}\n% chorus\nV: Vocal\n${BARS}\nV: Ins\n${BARS}`;
const SONGS = ["ace_music_flash", "ace_music_flash_yue2"];
const COVERS = ["ace_music_flash_cover", "ace_music_flash_yue2_cover"];

const build = async (model, args = {}) => {
  const cover = COVERS.includes(model);
  const { payload } = await buildComfyArgs(
    {
      method: cover ? "audio2audio" : "text2audio",
      model,
      prompt: "indie folk",
      seed: 5,
      ...(cover ? { input_audio_urls: ["https://cdn.example/a.mp3"] } : {}),
      ...args,
    },
    os.tmpdir(),
  );
  return { payload, graph: buildWorkflowByFamily(payload) };
};
const byClass = (graph, name) => Object.values(graph).filter((node) => node.class_type === name);

beforeEach(() => mockProbe.mockReset().mockResolvedValue({ durationSeconds: 184.2 }));

describe("ACE Music V1 Flash", () => {
  it.each([...SONGS, ...COVERS])("%s is a complete graph that follows the house rules", async (model) => {
    const { payload, graph } = await build(model, { lyrics: "[Verse]\nla la" });
    expect(Object.keys(graph)[0]).toBe("0");
    expect(graph["0"].inputs.text).toContain(`workflow: ${payload.managedWorkflowId}`);
    for (const node of Object.values(graph)) {
      for (const input of Object.values(node.inputs)) {
        if (Array.isArray(input)) expect(graph[input[0]]).toBeDefined();
      }
    }
    const [save] = byClass(graph, "SaveAudioAdvanced");
    expect(save.inputs).toMatchObject({ format: "mp3", "format.quality": "V0" });
    expect(byClass(graph, "SeedNode")[0].inputs.seed).toBe(5);
    expect(byClass(graph, "KSampler")[0].inputs.seed).toEqual(["5", 0]);
    expect(graph["2"].inputs.value).toBe("indie folk");
    expect(graph["3"].inputs.value).toBe("[Verse]\nla la");
    // The sound comes from ACE or from YuE2, never both.
    const yue2 = model.includes("yue2");
    expect(byClass(graph, "EmptyYuE2LatentAudio")).toHaveLength(yue2 ? 1 : 0);
    expect(byClass(graph, "EmptyAceMusicFlashLatentAudio")).toHaveLength(yue2 ? 0 : 1);
  });

  it.each(SONGS)("%s performs a supplied score in place of writing one", async (model) => {
    const planned = await build(model);
    expect(byClass(planned.graph, "AceMusicFlashGenerateABC")).toHaveLength(1);
    const { payload, graph } = await build(model, { abc: `  ${ABC}\n` });
    expect(byClass(graph, "AceMusicFlashGenerateABC")).toHaveLength(0);
    expect(graph["6"].inputs.value).toBe(ABC);
    expect(graph["7"].inputs.abc).toEqual(["6", 0]);
    expect(graph["7"].inputs.plan_mode).toBe("generate");
    expect(graph["7"].inputs["plan_mode.plan"]).toBeUndefined();
    expect(graph["2"].inputs.value).toBe("indie folk\n120 BPM, 4/4, D minor.");
    const read = (input, wf) => extractYueScore({ 12: { text: [ABC] } }, input, wf);
    expect(read(payload, graph)).toEqual({ abc: ABC, mode: "full", source: "supplied" });
    expect(read(planned.payload, planned.graph).source).toBe("planned");
  });

  it.each(COVERS)("%s follows the melody of the input audio", async (model) => {
    const { payload, graph } = await build(model, { abc: ABC });
    expect(graph["45"].inputs.audio).toBe("song.mp3");
    expect(graph["7"].inputs.abc).toEqual(["41", 0]);
    expect(payload.abc).toBeUndefined();
    expect(extractYueScore({ 12: { text: [ABC] } }, payload, graph)).toEqual({ abc: ABC, mode: "melody", source: "transcribed" });
    await expect(build(model, { input_audio_urls: [] })).rejects.toThrow(/input_audio_urls/);
  });

  it("previews the score that the music follows", async () => {
    for (const model of [...SONGS, ...COVERS]) {
      const { payload, graph } = await build(model);
      const { preview } = SCORE_NODES[payload.managedWorkflowId];
      expect(graph[preview].class_type).toBe("PreviewAny");
      expect(graph[preview].inputs.source).toEqual(graph["7"].inputs.abc);
    }
  });

  it("matches the length to what it has to work with", async () => {
    const seconds = async (...args) => (await build(...args)).graph["4"].inputs.value;
    expect(await seconds(SONGS[0], { abc: ABC, duration_seconds: "90" })).toBe(90);
    expect(await seconds(SONGS[0], { abc: ABC })).toBe(16);
    expect(await seconds(SONGS[0], { lyrics: Array(40).fill("a line").join("\n") })).toBe(200);
    expect(await seconds(COVERS[0])).toBe(185);
    expect(await seconds(COVERS[0], { duration_seconds: 60 })).toBe(60);
    mockProbe.mockResolvedValue({ durationSeconds: 900 });
    expect(await seconds(COVERS[1])).toBe(300);
    mockProbe.mockRejectedValue(new Error("no ffprobe"));
    expect(await seconds(COVERS[1], { lyrics: "one line" })).toBe(30);
  });

  it("estimates lengths", () => {
    expect(abcSeconds(ABC)).toBe(16);
    expect(abcSeconds("M:6/8\nQ:3/8=60\nK:C\nCDEFGA|CDEFGA|")).toBe(4);
    expect(abcSeconds("K:C\nCDEF|")).toBeUndefined();
    expect(lyricsSeconds("")).toBe(120);
    expect(lyricsSeconds("[Intro]\n\n[Outro]")).toBe(120);
    expect(lyricsSeconds(`[Intro]\n[Verse]\n${"x\n".repeat(8)}`)).toBe(50);
  });

  it("keeps a tempo that the style names", () => {
    expect(captionForScore("jazz, 84 BPM", ABC)).toBe("jazz, 84 BPM");
    expect(captionForScore("jazz", "K:Bb")).toBe("jazz\nBb major.");
    expect(captionForScore("jazz", "")).toBe("jazz");
  });

  it("makes blank lyrics an instrumental", async () => {
    expect((await build(SONGS[1], { lyrics: " " })).graph["3"].inputs.value).toBe("[Instrumental]");
  });

  it("refuses bad values before the job queues", async () => {
    await expect(build(SONGS[0], { duration_seconds: 5 })).rejects.toThrow(/between 15 and 300/);
    await expect(build(COVERS[0], { duration_seconds: "long" })).rejects.toThrow(/between 15 and 300/);
    await expect(build(SONGS[0], { lyrics: "x".repeat(4100) })).rejects.toThrow(/up to 4060 characters/);
  });

  it("is offered with its credit and length", () => {
    const { text2audio, audio2audio } = BASE_PROVIDER_CAPABILITIES.methods;
    for (const [method, models] of [[text2audio, SONGS], [audio2audio, COVERS]]) {
      for (const model of models) {
        const option = method.fields.model.options.find((item) => item.value === model);
        expect(option.hint).toContain("https://acemusic.ai");
        expect(option.fields.duration_seconds).toMatchObject({ min: 15, max: 300 });
      }
    }
  });
});
