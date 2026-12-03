"use strict";

const { parseOutputVideo } = require("../server/generator/client.js");

describe("Comfy video output parsing", () => {
  it("skips the LoadVideo input preview and the first segment", () => {
    const history = {
      pid: {
        outputs: {
          "155": {
            images: [
              {
                filename: "prep_drive.mp4",
                subfolder: "",
                type: "input",
              },
            ],
            animated: [true],
          },
          "202": {
            images: [
              {
                filename: "ComfyUI_00641_.mp4",
                subfolder: "video",
                type: "output",
              },
            ],
            animated: [true],
          },
          "271": {
            images: [
              {
                filename: "SCAIL2_00002_.mp4",
                subfolder: "video",
                type: "output",
              },
            ],
            animated: [true],
          },
        },
      },
    };

    expect(parseOutputVideo(history, "pid")).toEqual({
      kind: "video",
      filename: "SCAIL2_00002_.mp4",
      subfolder: "video",
      type: "output",
    });
  });
});
