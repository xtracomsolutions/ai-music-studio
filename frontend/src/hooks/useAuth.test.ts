import { describe, expect, it } from "vitest";
import { safeNext } from "./useAuth";

describe("safeNext", () => {
  it("only allows same-site relative paths", () => {
    expect(safeNext("/library")).toBe("/library");
    expect(safeNext("/projects/1/overview?x=1")).toBe("/projects/1/overview?x=1");
    expect(safeNext(null)).toBe("/dashboard");
    expect(safeNext("https://evil.example")).toBe("/dashboard");
    expect(safeNext("//evil.example")).toBe("/dashboard");
    expect(safeNext("/\\evil.example")).toBe("/dashboard");
  });
});
