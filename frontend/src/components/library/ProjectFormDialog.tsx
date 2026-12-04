"use client";

import { useState, type FormEvent } from "react";
import { Button } from "@/components/shared/Button";
import { SelectField, TextField } from "@/components/shared/Field";
import { Modal } from "@/components/shared/Modal";
import { useLibrary } from "@/hooks/useProjects";
import { ApiError } from "@/services/api/client";
import type { Project, ProjectInput } from "@/types/api";
import { MUSICAL_KEYS, TIME_SIGNATURES } from "@/utils/format";

interface Props {
  open: boolean;
  onClose: () => void;
  onSubmit: (values: ProjectInput & { title: string }) => void;
  loading?: boolean;
  error?: unknown;
  initial?: Partial<Project>;
  mode: "create" | "edit";
}

export function projectFormToInput(v: Record<string, string>): ProjectInput & { title: string } {
  const opt = (s: string) => (s.trim() ? s.trim() : null);
  const tempo = v.tempo_bpm.trim() ? Number(v.tempo_bpm) : null;
  return {
    title: v.title.trim(),
    artist: opt(v.artist),
    musical_key: opt(v.musical_key),
    time_signature: opt(v.time_signature),
    tempo_bpm: tempo,
    primary_instrument: opt(v.primary_instrument),
    folder_id: opt(v.folder_id),
  };
}

export function ProjectFormDialog({ open, onClose, onSubmit, loading, error, initial, mode }: Props) {
  const { data: library } = useLibrary();
  const [values, setValues] = useState(() => ({
    title: initial?.title ?? "",
    artist: initial?.artist ?? "",
    musical_key: initial?.musical_key ?? "",
    time_signature: initial?.time_signature ?? "",
    tempo_bpm: initial?.tempo_bpm != null ? String(initial.tempo_bpm) : "",
    primary_instrument: initial?.primary_instrument ?? "",
    folder_id: initial?.folder_id ?? "",
  }));
  const [localError, setLocalError] = useState<Record<string, string>>({});
  const apiErrors = error instanceof ApiError ? error.fieldErrors : {};
  const errors = { ...apiErrors, ...localError };

  const set = (k: keyof typeof values) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setValues((v) => ({ ...v, [k]: e.target.value }));

  function submit(e: FormEvent) {
    e.preventDefault();
    const errs: Record<string, string> = {};
    if (!values.title.trim()) errs.title = "Give the project a title";
    const t = values.tempo_bpm.trim();
    if (t && (!Number.isFinite(Number(t)) || Number(t) <= 0 || Number(t) > 400)) errs.tempo_bpm = "Tempo must be between 1 and 400 BPM";
    setLocalError(errs);
    if (!Object.keys(errs).length) onSubmit(projectFormToInput(values));
  }

  const formError = error instanceof ApiError && !Object.keys(error.fieldErrors).length ? error.message : null;

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={mode === "create" ? "New project" : "Edit project details"}
      description={mode === "create" ? "Start an empty project. You can import audio into it once the Import Studio is live." : undefined}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" form="project-form" loading={loading}>
            {mode === "create" ? "Create project" : "Save changes"}
          </Button>
        </>
      }
    >
      <form id="project-form" onSubmit={submit} className="grid grid-cols-2 gap-4" noValidate>
        <div className="col-span-2">
          <TextField label="Title" value={values.title} onChange={set("title")} error={errors.title} maxLength={200} required />
        </div>
        <div className="col-span-2">
          <TextField label="Artist" value={values.artist} onChange={set("artist")} error={errors.artist} maxLength={200} />
        </div>
        <SelectField label="Key" value={values.musical_key} onChange={set("musical_key")} error={errors.musical_key}>
          <option value="">Unknown</option>
          {MUSICAL_KEYS.map((k) => (
            <option key={k} value={k}>
              {k.endsWith("m") ? `${k.slice(0, -1)} minor` : `${k} major`}
            </option>
          ))}
        </SelectField>
        <SelectField label="Time signature" value={values.time_signature} onChange={set("time_signature")} error={errors.time_signature}>
          <option value="">Unknown</option>
          {TIME_SIGNATURES.map((t) => (
            <option key={t}>{t}</option>
          ))}
        </SelectField>
        <TextField
          label="Tempo (BPM)"
          inputMode="decimal"
          value={values.tempo_bpm}
          onChange={set("tempo_bpm")}
          error={errors.tempo_bpm}
          placeholder="e.g. 72"
        />
        <TextField
          label="Instrument"
          value={values.primary_instrument}
          onChange={set("primary_instrument")}
          error={errors.primary_instrument}
          placeholder="e.g. Piano"
          maxLength={60}
        />
        {!!library?.folders.length && (
          <div className="col-span-2">
            <SelectField label="Folder" value={values.folder_id} onChange={set("folder_id")}>
              <option value="">No folder</option>
              {library.folders.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.name}
                </option>
              ))}
            </SelectField>
          </div>
        )}
        {formError && (
          <p role="alert" className="col-span-2 text-sm text-danger">
            {formError}
          </p>
        )}
      </form>
    </Modal>
  );
}
