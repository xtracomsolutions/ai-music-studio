/**
 * Reduce audio samples to `points` peak values (0..1, normalised to the loudest point),
 * matching what the server stores in `waveform_peaks`.
 */
export function computePeaks(channels: Float32Array[], points: number): number[] {
  const length = channels[0]?.length ?? 0;
  if (!length || points <= 0) return [];
  const n = Math.min(points, length);
  const bucket = length / n;
  const peaks = new Array<number>(n);
  for (let i = 0; i < n; i++) {
    const start = Math.floor(i * bucket);
    const end = Math.max(Math.floor((i + 1) * bucket), start + 1);
    let max = 0;
    for (const data of channels) {
      for (let j = start; j < end; j++) {
        const v = Math.abs(data[j]);
        if (v > max) max = v;
      }
    }
    peaks[i] = max;
  }
  const top = Math.max(...peaks) || 1;
  return peaks.map((p) => Math.round((p / top) * 1000) / 1000);
}

export interface DecodedAudio {
  duration: number;
  peaks: number[];
}

/** Decode a file in the browser for an instant preview. Returns null if the browser can't decode it. */
export async function decodeForPreview(blob: Blob, points = 800): Promise<DecodedAudio | null> {
  const Ctx = typeof window !== "undefined" ? (window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext) : undefined;
  if (!Ctx) return null;
  const ctx = new Ctx();
  try {
    const buffer = await ctx.decodeAudioData(await blob.arrayBuffer());
    const channels = Array.from({ length: buffer.numberOfChannels }, (_, i) => buffer.getChannelData(i));
    return { duration: buffer.duration, peaks: computePeaks(channels, points) };
  } catch {
    return null;
  } finally {
    void ctx.close();
  }
}
