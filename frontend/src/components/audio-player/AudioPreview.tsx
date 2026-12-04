"use client";

import { Pause, Play } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/shared/Button";
import { formatDuration } from "@/utils/format";
import { Waveform } from "./Waveform";

interface AudioPreviewProps {
  /** A playable URL, or a function that fetches one on first play (e.g. a signed URL). */
  src: string | (() => Promise<string>);
  peaks?: number[] | null;
  duration?: number | null;
  onDuration?: (seconds: number) => void;
  label?: string;
}

/** Play/pause, time and a seekable waveform around a hidden <audio> element. */
export function AudioPreview({ src, peaks, duration, onDuration, label = "audio" }: AudioPreviewProps) {
  const audio = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const [length, setLength] = useState(duration ?? 0);
  const [url, setUrl] = useState<string | null>(typeof src === "string" ? src : null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (typeof src === "string") setUrl(src); // eslint-disable-line react-hooks/set-state-in-effect
  }, [src]);

  async function ensureUrl(): Promise<string | null> {
    if (url) return url;
    if (typeof src === "string") return src;
    setLoading(true);
    try {
      const u = await src();
      setUrl(u);
      return u;
    } catch {
      setError("Couldn't load the audio.");
      return null;
    } finally {
      setLoading(false);
    }
  }

  async function toggle() {
    const el = audio.current;
    if (!el) return;
    if (playing) {
      el.pause();
      return;
    }
    const u = await ensureUrl();
    if (!u) return;
    if (el.src !== new URL(u, window.location.href).href) el.src = u;
    try {
      await el.play();
    } catch {
      setError("This browser can't play this format. It will still be transcribed.");
    }
  }

  async function seek(fraction: number) {
    const el = audio.current;
    if (!el || !length) return;
    if (!el.src) {
      const u = await ensureUrl();
      if (!u) return;
      el.src = u;
    }
    el.currentTime = fraction * length;
    setTime(el.currentTime);
  }

  const progress = length ? time / length : 0;

  return (
    <div className="flex items-center gap-3">
      <Button
        variant="secondary"
        size="icon"
        aria-label={playing ? `Pause ${label}` : `Play ${label}`}
        onClick={toggle}
        loading={loading}
        className="shrink-0 rounded-full"
      >
        {!loading && (playing ? <Pause size={16} /> : <Play size={16} className="ml-0.5" />)}
      </Button>
      <div className="min-w-0 flex-1">
        {peaks?.length ? (
          <Waveform peaks={peaks} progress={progress} onSeek={seek} height={48} label={`Waveform of ${label}`} />
        ) : (
          <div className="h-1.5 overflow-hidden rounded-full bg-bg-2">
            <div className="h-full bg-accent" style={{ width: `${progress * 100}%` }} />
          </div>
        )}
        {error && <p className="mt-1 text-xs text-warning">{error}</p>}
      </div>
      <span className="shrink-0 text-xs text-muted tabular-nums">
        {formatDuration(time)} / {formatDuration(length || null)}
      </span>
      <audio
        ref={audio}
        preload="metadata"
        src={typeof src === "string" ? src : undefined}
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => setPlaying(false)}
        onTimeUpdate={(e) => setTime(e.currentTarget.currentTime)}
        onLoadedMetadata={(e) => {
          const d = e.currentTarget.duration;
          if (Number.isFinite(d) && d > 0) {
            setLength(d);
            onDuration?.(d);
          }
        }}
        className="hidden"
      />
    </div>
  );
}
