"use client";

import { useEffect, useRef } from "react";

interface WaveformProps {
  peaks: number[];
  progress?: number; // 0..1
  onSeek?: (fraction: number) => void;
  height?: number;
  label?: string;
}

/** Canvas waveform: mirrored bars, played part in the accent colour, click/tap to seek. */
export function Waveform({ peaks, progress = 0, onSeek, height = 72, label = "Waveform" }: WaveformProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const draw = () => {
      const dpr = window.devicePixelRatio || 1;
      const width = canvas.clientWidth;
      canvas.width = Math.max(1, Math.floor(width * dpr));
      canvas.height = Math.floor(height * dpr);
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, width, height);
      if (!peaks.length) return;
      const bar = 2;
      const gap = 1;
      const bars = Math.max(1, Math.floor(width / (bar + gap)));
      const mid = height / 2;
      for (let i = 0; i < bars; i++) {
        const idx = Math.floor((i / bars) * peaks.length);
        const v = Math.max(0.04, peaks[idx] ?? 0);
        const h = v * (height - 4);
        ctx.fillStyle = i / bars <= progress ? "#8B5CF6" : "#3A4459";
        ctx.fillRect(i * (bar + gap), mid - h / 2, bar, h);
      }
    };
    draw();
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(draw) : null;
    ro?.observe(canvas);
    return () => ro?.disconnect();
  }, [peaks, progress, height]);

  return (
    <canvas
      ref={canvasRef}
      role={onSeek ? "slider" : "img"}
      aria-label={label}
      aria-valuemin={onSeek ? 0 : undefined}
      aria-valuemax={onSeek ? 100 : undefined}
      aria-valuenow={onSeek ? Math.round(progress * 100) : undefined}
      tabIndex={onSeek ? 0 : undefined}
      style={{ height }}
      className={onSeek ? "w-full cursor-pointer touch-none" : "w-full"}
      onPointerDown={(e) => {
        if (!onSeek) return;
        const rect = e.currentTarget.getBoundingClientRect();
        onSeek(Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width)));
      }}
      onKeyDown={(e) => {
        if (!onSeek) return;
        if (e.key === "ArrowRight") onSeek(Math.min(1, progress + 0.05));
        if (e.key === "ArrowLeft") onSeek(Math.max(0, progress - 0.05));
      }}
    />
  );
}
