import { describe, expect, it } from "vitest";
import type { ProcessingLog, Transcription } from "@/types/api";
import { applyProgressEvent, confidenceLevel, formatPercent, fromDetail, isActive, stageLabel } from "./transcription";

const job: Transcription = {
  id: "j1",
  project_id: "p1",
  source_media_id: "s1",
  status: "running",
  current_stage: "notes",
  progress: 40,
  attempt: 1,
  max_attempts: 3,
  cancel_requested: false,
  error_message: null,
  stages: null,
  result: null,
  confidence: null,
  created_at: "2026-12-04T10:00:00Z",
  started_at: "2026-12-04T10:00:01Z",
  finished_at: null,
};

const log = (id: string): ProcessingLog => ({
  id,
  stage: "notes",
  level: "info",
  message: `line ${id}`,
  details: null,
  created_at: "2026-12-04T10:00:02Z",
});

describe("transcription helpers", () => {
  it("labels stages and statuses", () => {
    expect(stageLabel("notes", "running")).toBe("Transcribing notes");
    expect(stageLabel(null, "queued")).toBe("Waiting for a worker");
    expect(stageLabel(null, "failed")).toBe("Failed");
    expect(isActive("queued") && isActive("running")).toBe(true);
    expect(isActive("succeeded")).toBe(false);
  });

  it("bands confidence", () => {
    expect(confidenceLevel(0.9)).toBe("high");
    expect(confidenceLevel(0.6)).toBe("medium");
    expect(confidenceLevel(0.2)).toBe("low");
    expect(confidenceLevel(null)).toBe("low");
    expect(formatPercent(0.876)).toBe("88%");
    expect(formatPercent(undefined)).toBe("n/a");
  });

  it("applies stream events without duplicating log lines", () => {
    let state = fromDetail({ ...job, logs: [log("a")] });
    state = applyProgressEvent(state, { type: "log", data: log("b") });
    state = applyProgressEvent(state, { type: "log", data: log("b") });
    expect(state.logs.map((l) => l.id)).toEqual(["a", "b"]);
    state = applyProgressEvent(state, { type: "progress", data: { ...job, progress: 75, current_stage: "chords" } });
    expect(state.job.progress).toBe(75);
    state = applyProgressEvent(state, { type: "done", data: { status: "succeeded" } });
    expect(state.job.status).toBe("succeeded");
  });
});
