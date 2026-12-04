import { Sparkles } from "lucide-react";
import { Badge, Card } from "@/components/shared/Card";

/** Honest placeholder for a studio module that is scheduled for a later build phase. */
export function PhasePanel({ title, phase, features }: { title: string; phase: number; features: string[] }) {
  return (
    <Card className="p-6 md:p-8">
      <div className="flex items-center gap-2">
        <Sparkles size={18} className="text-accent" />
        <h2 className="text-lg font-semibold">{title}</h2>
        <Badge tone="accent">Phase {phase}</Badge>
      </div>
      <p className="mt-2 max-w-2xl text-sm text-muted">
        This module is not built yet. It is scheduled for Phase {phase} of the AI Music Studio roadmap and will include:
      </p>
      <ul className="mt-4 grid gap-2 text-sm sm:grid-cols-2">
        {features.map((f) => (
          <li key={f} className="flex items-center gap-2 text-text/90">
            <span className="h-1.5 w-1.5 rounded-full bg-accent" />
            {f}
          </li>
        ))}
      </ul>
    </Card>
  );
}
