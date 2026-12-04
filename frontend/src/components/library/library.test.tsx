import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { StorageMeter } from "@/components/dashboard/Dashboard";
import { renderWithProviders } from "@/test/render";
import type { Project } from "@/types/api";
import { buildFilters } from "./Library";
import { ProjectCard } from "./ProjectCard";
import { projectFormToInput } from "./ProjectFormDialog";

const project: Project = {
  id: "p1",
  title: "Amazing Grace",
  artist: null,
  description: null,
  status: "draft",
  folder_id: null,
  duplicated_from_id: null,
  musical_key: "G",
  tempo_bpm: 72.4,
  time_signature: "3/4",
  primary_instrument: null,
  is_favourite: true,
  last_opened_at: null,
  created_at: new Date().toISOString(),
  updated_at: new Date().toISOString(),
};

describe("ProjectCard", () => {
  it("shows title, metadata, status and links to the overview", () => {
    renderWithProviders(<ProjectCard project={project} />);
    const link = screen.getByRole("link", { name: "Amazing Grace" });
    expect(link).toHaveAttribute("href", "/projects/p1/overview");
    expect(screen.getByText("Unknown artist")).toBeInTheDocument();
    expect(screen.getByText("G · 72 BPM · 3/4")).toBeInTheDocument();
    expect(screen.getByText("Draft")).toBeInTheDocument();
    expect(screen.getByLabelText("Favourite")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Actions for Amazing Grace" })).toBeInTheDocument();
  });
});

describe("buildFilters", () => {
  const base = { q: "", key: "", instrument: "", range: "any" as const, sort: "updated" as const, page: 1 };

  it("maps scopes", () => {
    expect(buildFilters({ ...base, scope: { kind: "all" } })).toEqual({ sort: "updated", page: 1, page_size: 24 });
    expect(buildFilters({ ...base, scope: { kind: "favourites" } }).favourite).toBe(true);
    expect(buildFilters({ ...base, scope: { kind: "unfiled" } }).unfiled).toBe(true);
    expect(buildFilters({ ...base, scope: { kind: "folder", id: "f1" } }).folder_id).toBe("f1");
  });

  it("maps search, key, instrument and date range", () => {
    const now = new Date("2026-12-04T00:00:00Z");
    const f = buildFilters({ ...base, scope: { kind: "all" }, q: "  grace ", key: "G", instrument: "Piano", range: "7", now });
    expect(f.q).toBe("grace");
    expect(f.key).toBe("G");
    expect(f.instrument).toBe("Piano");
    expect(f.created_from).toBe("2026-11-27T00:00:00.000Z");
  });
});

describe("projectFormToInput", () => {
  it("trims, nulls blanks and parses tempo", () => {
    expect(
      projectFormToInput({
        title: " Song ",
        artist: " ",
        musical_key: "D",
        time_signature: "",
        tempo_bpm: "96",
        primary_instrument: "Guitar",
        folder_id: "",
      }),
    ).toEqual({
      title: "Song",
      artist: null,
      musical_key: "D",
      time_signature: null,
      tempo_bpm: 96,
      primary_instrument: "Guitar",
      folder_id: null,
    });
  });
});

describe("StorageMeter", () => {
  it("shows usage against quota", () => {
    renderWithProviders(
      <StorageMeter storage={{ used_bytes: 512 * 1024 ** 2, quota_bytes: 2 * 1024 ** 3, source_bytes: 512 * 1024 ** 2, export_bytes: 0 }} />,
    );
    expect(screen.getAllByText("512 MB")).toHaveLength(2); // used + source audio
    expect(screen.getByText("of 2.0 GB")).toBeInTheDocument();
    expect(screen.getByRole("meter", { name: "Storage used" })).toHaveAttribute("aria-valuenow", "25");
  });
});
