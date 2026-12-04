"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/shared/Button";
import { Card, CardHeader } from "@/components/shared/Card";
import { SelectField, TextField } from "@/components/shared/Field";
import { PageLoader } from "@/components/shared/Spinner";
import { useToast } from "@/components/shared/Toast";
import { useCurrentUser } from "@/hooks/useAuth";
import { useInstruments } from "@/hooks/useProjects";
import { queryKeys } from "@/hooks/queryKeys";
import { usersApi } from "@/services/api/auth";
import type { Preferences, User } from "@/types/api";

function ProfileForm({ user }: { user: User }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [name, setName] = useState(user.profile.display_name);
  const [instrument, setInstrument] = useState(user.profile.primary_instrument ?? "");
  const save = useMutation({
    mutationFn: usersApi.updateProfile,
    onSuccess: (u) => {
      qc.setQueryData(queryKeys.me, u);
      toast.success("Profile saved");
    },
    onError: (e) => toast.error(e.message),
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    save.mutate({ display_name: name.trim(), primary_instrument: instrument.trim() || null });
  };
  return (
    <Card>
      <CardHeader title="Profile" />
      <form onSubmit={submit} className="grid gap-4 px-5 pb-5 sm:grid-cols-2">
        <TextField label="Display name" value={name} onChange={(e) => setName(e.target.value)} maxLength={120} error={!name.trim() ? "Required" : undefined} />
        <TextField label="Main instrument" value={instrument} onChange={(e) => setInstrument(e.target.value)} maxLength={60} placeholder="e.g. Piano" />
        <TextField label="Email" value={user.email} disabled readOnly />
        <TextField label="Plan" value={user.plan[0].toUpperCase() + user.plan.slice(1)} disabled readOnly />
        <div className="sm:col-span-2">
          <Button type="submit" loading={save.isPending} disabled={!name.trim()}>Save profile</Button>
        </div>
      </form>
    </Card>
  );
}

function PreferencesForm({ prefs }: { prefs: Preferences }) {
  const qc = useQueryClient();
  const toast = useToast();
  const { data: instruments } = useInstruments();
  const [values, setValues] = useState(prefs);
  const save = useMutation({
    mutationFn: usersApi.updatePreferences,
    onSuccess: (p) => {
      qc.setQueryData(queryKeys.preferences, p);
      toast.success("Preferences saved");
    },
    onError: (e) => toast.error(e.message),
  });
  const set = <K extends keyof Preferences>(k: K, v: Preferences[K]) => setValues((s) => ({ ...s, [k]: v }));

  return (
    <Card>
      <CardHeader title="Studio preferences" />
      <form
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate(values);
        }}
        className="grid gap-4 px-5 pb-5 sm:grid-cols-2"
      >
        <SelectField label="Chord notation" value={values.chord_notation} onChange={(e) => set("chord_notation", e.target.value as Preferences["chord_notation"])}>
          <option value="letter">Letters (C D E F G A B)</option>
          <option value="solfege">Solfège (Do Re Mi Fa Sol La Si)</option>
          <option value="nashville">Nashville numbers (1 4 5)</option>
        </SelectField>
        <SelectField label="Enharmonic spelling" value={values.enharmonic_preference} onChange={(e) => set("enharmonic_preference", e.target.value as Preferences["enharmonic_preference"])}>
          <option value="auto">Automatic (follow the key)</option>
          <option value="sharps">Prefer sharps (C#, F#)</option>
          <option value="flats">Prefer flats (Db, Gb)</option>
        </SelectField>
        <SelectField label="Default instrument" value={values.default_instrument_id ?? ""} onChange={(e) => set("default_instrument_id", e.target.value || null)}>
          <option value="">Grand Piano (default)</option>
          {instruments?.map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}
        </SelectField>
        <SelectField label="Paper size" value={values.paper_size} onChange={(e) => set("paper_size", e.target.value as Preferences["paper_size"])}>
          <option value="a4">A4</option>
          <option value="letter">US Letter</option>
        </SelectField>
        <SelectField
          label="Keep source audio"
          value={values.source_audio_retention_days ?? ""}
          onChange={(e) => set("source_audio_retention_days", e.target.value ? Number(e.target.value) : null)}
          hint="Uploaded audio is deleted automatically after this period."
        >
          <option value="">Until I delete it</option>
          <option value="7">7 days</option>
          <option value="30">30 days</option>
          <option value="90">90 days</option>
        </SelectField>
        <SelectField label="Theme" value={values.theme} onChange={(e) => set("theme", e.target.value as Preferences["theme"])} hint="Light theme is planned for a later phase.">
          <option value="dark">Dark</option>
          <option value="system">Match system</option>
          <option value="light">Light</option>
        </SelectField>
        <div className="sm:col-span-2">
          <Button type="submit" loading={save.isPending}>Save preferences</Button>
        </div>
      </form>
    </Card>
  );
}

export function Settings() {
  const { data: user } = useCurrentUser();
  const { data: prefs, isLoading } = useQuery({ queryKey: queryKeys.preferences, queryFn: usersApi.preferences });
  if (!user || isLoading || !prefs) return <PageLoader label="Loading settings" />;
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <h1 className="text-2xl font-semibold tracking-tight">Settings</h1>
      <ProfileForm user={user} />
      <PreferencesForm prefs={prefs} />
    </div>
  );
}
