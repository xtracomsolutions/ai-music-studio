import { PhasePanel } from "@/components/project/PhasePanel";

export default function PianoRollPage() {
  return (
    <PhasePanel
      title="Interactive Piano Roll"
      phase={4}
      features={["Vertical keyboard and bar/beat grid", "Move, resize, insert and delete notes", "Velocity editing", "Multiple tracks with mute and solo", "Looping and slow-down playback", "Synced with sheet music"]}
    />
  );
}
