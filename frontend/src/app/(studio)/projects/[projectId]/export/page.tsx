import { PhasePanel } from "@/components/project/PhasePanel";

export default function ExportPage() {
  return (
    <PhasePanel
      title="Export Centre"
      phase={6}
      features={["PDF score, lead sheet and chord chart", "MIDI and MusicXML", "MP3 and WAV rendering", "A4 / Letter, portrait / landscape", "Staff size, margins and page numbers", "Exports from the latest saved version"]}
    />
  );
}
