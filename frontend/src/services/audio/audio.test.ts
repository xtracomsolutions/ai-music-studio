import { describe, expect, it } from "vitest";
import { computePeaks } from "./peaks";
import { extensionForMime, pickRecorderMimeType } from "./recorder";
import { acceptAttribute, validateAudioFile } from "./validation";
import { embedUrl, parseYouTubeId } from "./youtube";

const file = (name: string, type: string, size = 1000) => {
  const f = new File(["x"], name, { type });
  Object.defineProperty(f, "size", { value: size });
  return f;
};

describe("computePeaks", () => {
  it("returns normalised per-bucket peaks", () => {
    const data = new Float32Array([0.1, -0.5, 0.2, 0.25, -0.1, 0.05, 0.4, -0.2]);
    expect(computePeaks([data], 4)).toEqual([1, 0.5, 0.2, 0.8]);
  });

  it("takes the loudest channel and caps points at the sample count", () => {
    const left = new Float32Array([0.1, 0.1]);
    const right = new Float32Array([-0.4, 0.2]);
    expect(computePeaks([left, right], 10)).toEqual([1, 0.5]);
  });

  it("handles silence and empty input", () => {
    expect(computePeaks([new Float32Array(4)], 2)).toEqual([0, 0]);
    expect(computePeaks([], 10)).toEqual([]);
  });
});

describe("validateAudioFile", () => {
  const limits = { max_upload_bytes: 5000, max_audio_duration_seconds: 1200, accepted_extensions: [".mp3", ".wav", ".flac"], youtube_metadata_source: "oembed" as const };

  it("accepts supported audio", () => {
    expect(validateAudioFile(file("song.MP3", "audio/mpeg"), limits)).toBeNull();
    expect(validateAudioFile(file("take.flac", ""), limits)).toBeNull();
  });

  it("rejects non-audio, unsupported, empty and oversized files", () => {
    expect(validateAudioFile(file("notes.pdf", "application/pdf"), limits)).toMatch(/doesn't look like an audio file/);
    expect(validateAudioFile(file("song.wma", "audio/x-ms-wma"), limits)).toMatch(/WMA files aren't supported/);
    expect(validateAudioFile(file("song.mp3", "audio/mpeg", 0), limits)).toBe("This file is empty.");
    expect(validateAudioFile(file("song.mp3", "audio/mpeg", 6000), limits)).toMatch(/larger than/);
  });

  it("builds an accept attribute that includes audio/* for mobile pickers", () => {
    expect(acceptAttribute(limits)).toBe("audio/*,.mp3,.wav,.flac");
  });
});

describe("parseYouTubeId", () => {
  const id = "dQw4w9WgXcQ";
  it.each([
    `https://www.youtube.com/watch?v=${id}`,
    `https://youtube.com/watch?v=${id}&t=42s`,
    `https://m.youtube.com/watch?v=${id}`,
    `https://youtu.be/${id}?si=x`,
    `https://www.youtube.com/shorts/${id}`,
    `https://www.youtube-nocookie.com/embed/${id}`,
    `youtube.com/watch?v=${id}`,
  ])("parses %s", (url) => expect(parseYouTubeId(url)).toBe(id));

  it.each(["", "hello", "https://vimeo.com/1", `https://evil.example/watch?v=${id}`, "https://youtube.com/watch?v=short", `ftp://youtu.be/${id}`])(
    "rejects %s",
    (url) => expect(parseYouTubeId(url)).toBeNull(),
  );

  it("uses the privacy-enhanced embed domain", () => {
    expect(embedUrl(id)).toBe(`https://www.youtube-nocookie.com/embed/${id}?rel=0`);
  });
});

describe("recorder helpers", () => {
  it("prefers WebM/Opus, falls back to MP4 (Safari)", () => {
    expect(pickRecorderMimeType(() => true)).toBe("audio/webm;codecs=opus");
    expect(pickRecorderMimeType((t) => t.startsWith("audio/mp4"))).toBe("audio/mp4;codecs=mp4a.40.2");
    expect(pickRecorderMimeType(() => false)).toBeNull();
    expect(extensionForMime("audio/mp4;codecs=mp4a.40.2")).toBe("m4a");
    expect(extensionForMime("audio/webm;codecs=opus")).toBe("webm");
    expect(extensionForMime("audio/ogg")).toBe("ogg");
  });
});
