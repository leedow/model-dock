import { describe, expect, it } from "vitest";
import { pcmWav } from "./audioCapture";

describe("recorded PCM WAV", () => {
  it("encodes mono PCM16 with a valid header and clipped, ordered samples", async () => {
    const file = pcmWav(
      [new Float32Array([-2, -0.5, 0]), new Float32Array([0.5, 2])],
      16000,
    );
    const bytes = await file.arrayBuffer();
    const view = new DataView(bytes);
    const text = (start: number, length: number) =>
      new TextDecoder().decode(bytes.slice(start, start + length));
    expect(file.type).toBe("audio/wav");
    expect(text(0, 4)).toBe("RIFF");
    expect(text(8, 8)).toBe("WAVEfmt ");
    expect(view.getUint32(4, true)).toBe(file.size - 8);
    expect(view.getUint16(20, true)).toBe(1);
    expect(view.getUint16(22, true)).toBe(1);
    expect(view.getUint32(24, true)).toBe(16000);
    expect(view.getUint32(28, true)).toBe(32000);
    expect(view.getUint16(32, true)).toBe(2);
    expect(view.getUint16(34, true)).toBe(16);
    expect(text(36, 4)).toBe("data");
    expect(view.getUint32(40, true)).toBe(10);
    expect(
      Array.from({ length: 5 }, (_, i) => view.getInt16(44 + i * 2, true)),
    ).toEqual([-32768, -16384, 0, 16383, 32767]);
  });

  it("preserves the actual capture sample rate and duration", async () => {
    const file = pcmWav([new Float32Array(48000)], 48000);
    const view = new DataView(await file.arrayBuffer());
    expect(view.getUint32(24, true)).toBe(48000);
    expect(view.getUint32(40, true) / view.getUint32(28, true)).toBe(1);
  });
});
