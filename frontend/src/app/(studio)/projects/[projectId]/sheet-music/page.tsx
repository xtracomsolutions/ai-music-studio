import { PhasePanel } from "@/components/project/PhasePanel";

export default function SheetMusicPage() {
  return (
    <PhasePanel
      title="Sheet Music Studio"
      phase={4}
      features={["OpenSheetMusicDisplay rendering", "Treble, bass and grand staff", "Note, rest and duration editing", "Key and time signature changes", "Lyrics and chord symbols", "Playback preview"]}
    />
  );
}
