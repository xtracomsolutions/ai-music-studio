"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { pickRecorderMimeType, recordingSupported } from "@/services/audio/recorder";

export type RecorderState = "idle" | "requesting" | "recording" | "paused" | "stopped" | "error";

export interface Recording {
  blob: Blob;
  url: string;
  mimeType: string;
  duration: number;
}

/** Microphone recording with pause/resume, elapsed time and a live input level (0..1). */
export function useRecorder() {
  const [state, setState] = useState<RecorderState>("idle");
  const [error, setError] = useState<string | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const [level, setLevel] = useState(0);
  const [recording, setRecording] = useState<Recording | null>(null);

  const recorder = useRef<MediaRecorder | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const chunks = useRef<Blob[]>([]);
  const audioCtx = useRef<AudioContext | null>(null);
  const raf = useRef<number | null>(null);
  const clock = useRef({ startedAt: 0, accumulated: 0 });
  const tick = useRef<ReturnType<typeof setInterval> | null>(null);

  const teardown = useCallback(() => {
    if (tick.current) clearInterval(tick.current);
    if (raf.current) cancelAnimationFrame(raf.current);
    stream.current?.getTracks().forEach((t) => t.stop());
    void audioCtx.current?.close().catch(() => undefined);
    stream.current = null;
    audioCtx.current = null;
    setLevel(0);
  }, []);

  const now = () => clock.current.accumulated + (clock.current.startedAt ? (performance.now() - clock.current.startedAt) / 1000 : 0);

  const start = useCallback(async () => {
    if (!recordingSupported()) {
      setState("error");
      setError("Recording isn't supported in this browser.");
      return;
    }
    const mimeType = pickRecorderMimeType();
    setError(null);
    setState("requesting");
    try {
      const s = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
      });
      stream.current = s;
      const rec = new MediaRecorder(s, mimeType ? { mimeType } : undefined);
      recorder.current = rec;
      chunks.current = [];
      rec.ondataavailable = (e) => e.data.size && chunks.current.push(e.data);
      rec.onstop = () => {
        const type = rec.mimeType || mimeType || "audio/webm";
        const blob = new Blob(chunks.current, { type });
        setRecording({ blob, url: URL.createObjectURL(blob), mimeType: type, duration: now() });
        clock.current.startedAt = 0;
        teardown();
        setState("stopped");
      };

      // Input level meter
      const ctx = new AudioContext();
      audioCtx.current = ctx;
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 1024;
      ctx.createMediaStreamSource(s).connect(analyser);
      const data = new Uint8Array(analyser.fftSize);
      const loop = () => {
        analyser.getByteTimeDomainData(data);
        let peak = 0;
        for (const v of data) peak = Math.max(peak, Math.abs(v - 128) / 128);
        setLevel(peak);
        raf.current = requestAnimationFrame(loop);
      };
      loop();

      rec.start(250);
      clock.current = { startedAt: performance.now(), accumulated: 0 };
      tick.current = setInterval(() => setElapsed(now()), 200);
      setElapsed(0);
      setRecording(null);
      setState("recording");
    } catch (e) {
      teardown();
      setState("error");
      const name = (e as DOMException)?.name;
      setError(
        name === "NotAllowedError"
          ? "Microphone access was blocked. Allow it in your browser's site settings and try again."
          : name === "NotFoundError"
            ? "No microphone was found."
            : "Could not start recording.",
      );
    }
  }, [teardown]);

  const pause = useCallback(() => {
    if (recorder.current?.state !== "recording") return;
    recorder.current.pause();
    clock.current = { startedAt: 0, accumulated: now() };
    setState("paused");
  }, []);

  const resume = useCallback(() => {
    if (recorder.current?.state !== "paused") return;
    recorder.current.resume();
    clock.current.startedAt = performance.now();
    setState("recording");
  }, []);

  const stop = useCallback(() => {
    if (recorder.current && recorder.current.state !== "inactive") recorder.current.stop();
  }, []);

  const reset = useCallback(() => {
    setRecording((r) => {
      if (r) URL.revokeObjectURL(r.url);
      return null;
    });
    setElapsed(0);
    setError(null);
    setState("idle");
  }, []);

  // Release the microphone if the component goes away mid-recording.
  useEffect(
    () => () => {
      if (recorder.current && recorder.current.state !== "inactive") {
        recorder.current.onstop = null;
        recorder.current.stop();
      }
      teardown();
    },
    [teardown],
  );

  return { state, error, elapsed, level, recording, start, pause, resume, stop, reset };
}
