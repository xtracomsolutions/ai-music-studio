import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "./client";
import { uploadAudio } from "./imports";

class FakeXHR {
  static last: FakeXHR;
  upload: { onprogress?: (e: { lengthComputable: boolean; loaded: number; total: number }) => void } = {};
  onload?: () => void;
  onerror?: () => void;
  onabort?: () => void;
  status = 0;
  statusText = "";
  responseText = "";
  responseType = "";
  withCredentials = false;
  method = "";
  url = "";
  body: FormData | null = null;
  open(method: string, url: string) {
    this.method = method;
    this.url = url;
  }
  send(body: FormData) {
    this.body = body;
    FakeXHR.last = this;
  }
  abort() {
    this.onabort?.();
  }
  respond(status: number, body: unknown) {
    this.status = status;
    this.responseText = JSON.stringify(body);
    this.onload?.();
  }
}

afterEach(() => vi.unstubAllGlobals());

describe("uploadAudio", () => {
  it("posts multipart form data and reports progress", async () => {
    vi.stubGlobal("XMLHttpRequest", FakeXHR);
    const progress: number[] = [];
    const file = new File(["abc"], "song.mp3", { type: "audio/mpeg" });
    const promise = uploadAudio(file, { kind: "upload", rightsConfirmed: true, projectId: "p1", title: " Ignored ", onProgress: (f) => progress.push(f) });
    const xhr = FakeXHR.last;
    expect(xhr.method).toBe("POST");
    expect(xhr.url).toBe("/api/import/upload");
    expect(xhr.withCredentials).toBe(true);
    expect(xhr.body?.get("rights_confirmed")).toBe("true");
    expect(xhr.body?.get("project_id")).toBe("p1");
    expect(xhr.body?.get("title")).toBe("Ignored");
    expect((xhr.body?.get("file") as File).name).toBe("song.mp3");
    xhr.upload.onprogress?.({ lengthComputable: true, loaded: 50, total: 100 });
    xhr.respond(201, { project: { id: "p1" }, source: { id: "s1" } });
    await expect(promise).resolves.toMatchObject({ source: { id: "s1" } });
    expect(progress).toEqual([0.5]);
  });

  it("maps server errors to ApiError", async () => {
    vi.stubGlobal("XMLHttpRequest", FakeXHR);
    const promise = uploadAudio(new Blob(["x"], { type: "audio/webm" }), { kind: "recording", rightsConfirmed: true });
    expect(FakeXHR.last.url).toBe("/api/import/recording");
    expect((FakeXHR.last.body?.get("file") as File).name).toBe("recording.webm");
    FakeXHR.last.respond(415, { error: { code: "unsupported_media", message: "Unsupported or non-audio file.", details: null } });
    const err = (await promise.catch((e) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(415);
    expect(err.message).toBe("Unsupported or non-audio file.");
  });

  it("can be cancelled", async () => {
    vi.stubGlobal("XMLHttpRequest", FakeXHR);
    const ctrl = new AbortController();
    const promise = uploadAudio(new Blob(["x"]), { kind: "upload", rightsConfirmed: true, signal: ctrl.signal });
    ctrl.abort();
    await expect(promise).rejects.toMatchObject({ code: "aborted" });
  });
});
