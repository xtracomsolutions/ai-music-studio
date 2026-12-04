"use client";

import { useQuery } from "@tanstack/react-query";
import { ShieldCheck } from "lucide-react";
import { SelectField, TextField } from "@/components/shared/Field";
import { cn } from "@/components/shared/cn";
import { projectsApi } from "@/services/api/projects";

export interface Destination {
  mode: "new" | "existing";
  title: string;
  projectId: string;
}

export function DestinationPicker({
  value,
  onChange,
  titlePlaceholder,
  titleHint = "Leave blank to use the file name.",
}: {
  value: Destination;
  onChange: (d: Destination) => void;
  titlePlaceholder?: string;
  titleHint?: string;
}) {
  const { data } = useQuery({
    queryKey: ["projects", { sort: "title", page_size: 100, picker: true }],
    queryFn: () => projectsApi.list({ sort: "title", page_size: 100 }),
  });
  const projects = data?.items ?? [];

  return (
    <fieldset className="flex flex-col gap-3">
      <legend className="mb-2 text-xs font-medium tracking-wide text-muted uppercase">Save to</legend>
      <div className="grid grid-cols-2 gap-2" role="radiogroup">
        {(["new", "existing"] as const).map((mode) => (
          <label
            key={mode}
            className={cn(
              "flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 text-sm transition-colors",
              value.mode === mode ? "border-accent bg-accent-soft" : "border-border hover:border-muted/40",
              mode === "existing" && !projects.length && "cursor-not-allowed opacity-50",
            )}
          >
            <input
              type="radio"
              name="destination"
              className="accent-[#8B5CF6]"
              checked={value.mode === mode}
              disabled={mode === "existing" && !projects.length}
              onChange={() => onChange({ ...value, mode, projectId: value.projectId || projects[0]?.id || "" })}
            />
            {mode === "new" ? "New project" : "Existing project"}
          </label>
        ))}
      </div>
      {value.mode === "new" ? (
        <TextField
          label="Project title"
          value={value.title}
          placeholder={titlePlaceholder}
          maxLength={200}
          onChange={(e) => onChange({ ...value, title: e.target.value })}
          hint={titleHint}
        />
      ) : (
        <SelectField label="Project" value={value.projectId} onChange={(e) => onChange({ ...value, projectId: e.target.value })}>
          {projects.map((p) => (
            <option key={p.id} value={p.id}>{p.title}</option>
          ))}
        </SelectField>
      )}
    </fieldset>
  );
}

export function RightsCheckbox({ checked, onChange, children }: { checked: boolean; onChange: (v: boolean) => void; children?: React.ReactNode }) {
  return (
    <label className="flex cursor-pointer items-start gap-3 rounded-lg border border-border bg-bg-2 p-3 text-sm">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} className="mt-0.5 h-4 w-4 accent-[#8B5CF6]" />
      <span>
        <span className="flex items-center gap-1.5 font-medium">
          <ShieldCheck size={15} className="text-success" /> I own this audio or am authorised to use it
        </span>
        <span className="mt-0.5 block text-xs text-muted">
          {children ?? "Only upload recordings you made, own, or have permission to transcribe. Audio is stored privately and you can delete it at any time."}
        </span>
      </span>
    </label>
  );
}

export function UploadProgress({ fraction, processing, onCancel }: { fraction: number; processing: boolean; onCancel?: () => void }) {
  const pct = Math.round(fraction * 100);
  return (
    <div className="flex flex-col gap-1.5" aria-live="polite">
      <div className="flex justify-between text-xs text-muted">
        <span>{processing ? "Checking audio and drawing waveform…" : `Uploading… ${pct}%`}</span>
        {onCancel && !processing && (
          <button type="button" onClick={onCancel} className="text-danger hover:underline">Cancel</button>
        )}
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-bg-2" role="progressbar" aria-label="Upload progress" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
        <div className={cn("h-full rounded-full bg-gradient-to-r from-accent to-success transition-[width]", processing && "animate-pulse")} style={{ width: `${processing ? 100 : pct}%` }} />
      </div>
    </div>
  );
}
