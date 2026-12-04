import { PhasePanel } from "@/components/project/PhasePanel";

export default function ChordsPage() {
  return (
    <PhasePanel
      title="Chords, Lead Sheets & Transposition"
      phase={5}
      features={["Editable chord progression", "Lead sheet with sections", "Letter, solfège and Nashville notation", "Transpose to any of 12 keys", "Enharmonic spelling preferences", "Undo and redo"]}
    />
  );
}
