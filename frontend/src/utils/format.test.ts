import { describe, expect, it } from "vitest";
import { formatBytes, formatDuration, formatRelative, greeting, MUSICAL_KEYS } from "./format";
import { safeFilename } from "./download";

describe("format utils", () => {
  it("formats bytes", () => {
    expect(formatBytes(0)).toBe("0 B");
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(1536)).toBe("1.5 KB");
    expect(formatBytes(2 * 1024 ** 3)).toBe("2.0 GB");
    expect(formatBytes(15 * 1024 ** 2)).toBe("15 MB");
  });

  it("formats durations", () => {
    expect(formatDuration(null)).toBe("--:--");
    expect(formatDuration(5)).toBe("0:05");
    expect(formatDuration(185.4)).toBe("3:05");
  });

  it("formats relative times", () => {
    const now = new Date("2026-12-04T12:00:00Z");
    expect(formatRelative(null, now)).toBe("Never");
    expect(formatRelative("2026-12-04T11:59:50Z", now)).toBe("Just now");
    expect(formatRelative("2026-12-04T11:55:00Z", now)).toBe("5 minutes ago");
    expect(formatRelative("2026-12-03T12:00:00Z", now)).toBe("yesterday");
  });

  it("greets by time of day", () => {
    expect(greeting(new Date(2026, 0, 1, 8))).toBe("Good morning");
    expect(greeting(new Date(2026, 0, 1, 14))).toBe("Good afternoon");
    expect(greeting(new Date(2026, 0, 1, 21))).toBe("Good evening");
  });

  it("offers all 24 major and minor keys", () => {
    expect(MUSICAL_KEYS).toHaveLength(24);
    expect(new Set(MUSICAL_KEYS).size).toBe(24);
  });

  it("makes safe filenames", () => {
    expect(safeFilename("How Great Thou Art / Live!")).toBe("How-Great-Thou-Art-Live");
    expect(safeFilename("///")).toBe("project");
  });
});
