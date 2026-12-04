"use client";

import { Folder as FolderIcon, FolderPlus, Library as LibraryIcon, Pencil, Search, Star, Trash2 } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Button } from "@/components/shared/Button";
import { Card, EmptyState } from "@/components/shared/Card";
import { cn } from "@/components/shared/cn";
import { ConfirmDialog } from "@/components/shared/ConfirmDialog";
import { SelectField, TextField } from "@/components/shared/Field";
import { Modal } from "@/components/shared/Modal";
import { PageLoader } from "@/components/shared/Spinner";
import { useToast } from "@/components/shared/Toast";
import { useFolderMutations, useLibrary, useProjectList } from "@/hooks/useProjects";
import { ApiError } from "@/services/api/client";
import type { Folder, ProjectFilters, ProjectSort } from "@/types/api";
import { NewProjectButton } from "./NewProjectButton";
import { ProjectCard } from "./ProjectCard";

type Scope = { kind: "all" } | { kind: "favourites" } | { kind: "unfiled" } | { kind: "folder"; id: string };
const PAGE_SIZE = 24;
const DATE_RANGES = { any: 0, "7": 7, "30": 30, "365": 365 } as const;

/** Debounce a value so search requests are not sent on every keystroke. */
export function useDebounced<T>(value: T, delay = 300): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), delay);
    return () => clearTimeout(t);
  }, [value, delay]);
  return v;
}

export function buildFilters(opts: {
  scope: Scope;
  q: string;
  key: string;
  instrument: string;
  range: keyof typeof DATE_RANGES;
  sort: ProjectSort;
  page: number;
  now?: Date;
}): ProjectFilters {
  const f: ProjectFilters = { sort: opts.sort, page: opts.page, page_size: PAGE_SIZE };
  if (opts.q.trim()) f.q = opts.q.trim();
  if (opts.key) f.key = opts.key;
  if (opts.instrument) f.instrument = opts.instrument;
  const days = DATE_RANGES[opts.range];
  if (days) f.created_from = new Date((opts.now ?? new Date()).getTime() - days * 86400_000).toISOString();
  if (opts.scope.kind === "favourites") f.favourite = true;
  if (opts.scope.kind === "unfiled") f.unfiled = true;
  if (opts.scope.kind === "folder") f.folder_id = opts.scope.id;
  return f;
}

function FolderDialog({ open, onClose, folder }: { open: boolean; onClose: () => void; folder?: Folder }) {
  const [name, setName] = useState(folder?.name ?? "");
  const { create, rename } = useFolderMutations();
  const toast = useToast();
  const m = folder ? rename : create;
  const err = m.error instanceof ApiError ? (m.error.fieldErrors.name ?? m.error.message) : undefined;

  function submit(e: FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    const done = { onSuccess: () => { toast.success(folder ? "Folder renamed" : "Folder created"); onClose(); } };
    if (folder) rename.mutate({ id: folder.id, name: name.trim() }, done);
    else create.mutate({ name: name.trim() }, done);
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={folder ? "Rename folder" : "New folder"}
      size="sm"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" form="folder-form" loading={m.isPending} disabled={!name.trim()}>
            {folder ? "Save" : "Create"}
          </Button>
        </>
      }
    >
      <form id="folder-form" onSubmit={submit}>
        <TextField label="Folder name" value={name} onChange={(e) => setName(e.target.value)} maxLength={120} error={err} placeholder="e.g. Sunday Service" />
      </form>
    </Modal>
  );
}

export function Library() {
  const [selectedScope, setScope] = useState<Scope>({ kind: "all" });
  const [q, setQ] = useState("");
  const [key, setKey] = useState("");
  const [instrument, setInstrument] = useState("");
  const [range, setRange] = useState<keyof typeof DATE_RANGES>("any");
  const [sort, setSort] = useState<ProjectSort>("updated");
  const [folderDialog, setFolderDialog] = useState<{ open: boolean; folder?: Folder }>({ open: false });
  const [deleting, setDeleting] = useState<Folder | null>(null);
  const debouncedQ = useDebounced(q);
  const toast = useToast();
  const { remove } = useFolderMutations();

  const { data: library, isLoading: libLoading } = useLibrary();
  // If the selected folder disappears (e.g. deleted elsewhere), fall back to all projects.
  const scope: Scope =
    selectedScope.kind === "folder" && library && !library.folders.some((f) => f.id === selectedScope.id)
      ? { kind: "all" }
      : selectedScope;
  // Any filter change goes back to the first page.
  const filterSig = JSON.stringify([scope, debouncedQ, key, instrument, range, sort]);
  const [pageState, setPageState] = useState({ sig: filterSig, page: 1 });
  const page = pageState.sig === filterSig ? pageState.page : 1;
  const setPage = (update: (p: number) => number) => setPageState({ sig: filterSig, page: update(page) });
  const filters = buildFilters({ scope, q: debouncedQ, key, instrument, range, sort, page });
  const { data: projects, isLoading, isFetching, error } = useProjectList(filters);

  if (libLoading) return <PageLoader label="Loading library" />;

  const totalPages = projects ? Math.max(1, Math.ceil(projects.total / PAGE_SIZE)) : 1;
  const currentFolder = scope.kind === "folder" ? library?.folders.find((f) => f.id === scope.id) : undefined;
  const scopeTitle =
    scope.kind === "all" ? "All projects" : scope.kind === "favourites" ? "Favourites" : scope.kind === "unfiled" ? "Not in a folder" : currentFolder?.name ?? "Folder";

  const scopeButton = (s: Scope, label: string, icon: React.ReactNode, count?: number) => {
    const active = JSON.stringify(s) === JSON.stringify(scope);
    return (
      <button
        onClick={() => setScope(s)}
        aria-pressed={active}
        className={cn(
          "flex w-auto shrink-0 items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm whitespace-nowrap transition-colors md:w-full",
          active ? "bg-accent-soft text-text" : "text-muted hover:bg-panel hover:text-text",
        )}
      >
        <span className={active ? "text-accent" : undefined}>{icon}</span>
        <span className="flex-1 truncate">{label}</span>
        {count !== undefined && <span className="text-xs tabular-nums text-muted">{count}</span>}
      </button>
    );
  };

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">My Music Library</h1>
          <p className="text-sm text-muted">{library?.total_projects ?? 0} projects</p>
        </div>
        <NewProjectButton folderId={currentFolder?.id} />
      </div>

      <div className="flex flex-col gap-6 md:flex-row">
        {/* Folders */}
        <aside aria-label="Folders" className="md:w-56 md:shrink-0">
          <div className="flex gap-1 overflow-x-auto pb-1 md:flex-col md:overflow-visible">
            {scopeButton({ kind: "all" }, "All projects", <LibraryIcon size={16} />, library?.total_projects)}
            {scopeButton({ kind: "favourites" }, "Favourites", <Star size={16} />, library?.favourite_count)}
            {scopeButton({ kind: "unfiled" }, "Not in a folder", <FolderIcon size={16} />)}
          </div>
          <div className="mt-4 flex items-center justify-between px-3">
            <span className="text-xs font-medium tracking-wide text-muted uppercase">Folders</span>
            <button onClick={() => setFolderDialog({ open: true })} aria-label="New folder" className="rounded p-1 text-muted hover:text-text">
              <FolderPlus size={16} />
            </button>
          </div>
          <div className="mt-1 flex gap-1 overflow-x-auto pb-1 md:flex-col md:overflow-visible">
            {library?.folders.map((f) => (
              <div key={f.id} className="shrink-0 md:w-full">
                {scopeButton({ kind: "folder", id: f.id }, f.name, <FolderIcon size={16} />, f.project_count)}
              </div>
            ))}
            {!library?.folders.length && <p className="px-3 py-1 text-xs text-muted/70">No folders yet</p>}
          </div>
        </aside>

        {/* Projects */}
        <section className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="mr-auto text-base font-semibold">{scopeTitle}</h2>
            {currentFolder && (
              <>
                <Button variant="ghost" size="sm" onClick={() => setFolderDialog({ open: true, folder: currentFolder })}>
                  <Pencil size={14} /> Rename
                </Button>
                <Button variant="ghost" size="sm" onClick={() => setDeleting(currentFolder)}>
                  <Trash2 size={14} /> Delete folder
                </Button>
              </>
            )}
          </div>

          <Card className="mt-3 grid grid-cols-2 gap-3 p-3 sm:grid-cols-4">
            <div className="relative col-span-2">
              <Search size={16} className="pointer-events-none absolute top-[34px] left-3 text-muted" />
              <TextField label="Search" placeholder="Title or artist" value={q} onChange={(e) => setQ(e.target.value)} className="pl-9" type="search" />
            </div>
            <SelectField label="Key" value={key} onChange={(e) => setKey(e.target.value)}>
              <option value="">Any key</option>
              {library?.facets.keys.map((k) => <option key={k}>{k}</option>)}
            </SelectField>
            <SelectField label="Instrument" value={instrument} onChange={(e) => setInstrument(e.target.value)}>
              <option value="">Any instrument</option>
              {library?.facets.instruments.map((i) => <option key={i}>{i}</option>)}
            </SelectField>
            <SelectField label="Created" value={range} onChange={(e) => setRange(e.target.value as keyof typeof DATE_RANGES)}>
              <option value="any">Any time</option>
              <option value="7">Last 7 days</option>
              <option value="30">Last 30 days</option>
              <option value="365">Last year</option>
            </SelectField>
            <SelectField label="Sort by" value={sort} onChange={(e) => setSort(e.target.value as ProjectSort)}>
              <option value="updated">Last edited</option>
              <option value="opened">Last opened</option>
              <option value="created">Date created</option>
              <option value="title">Title A–Z</option>
            </SelectField>
          </Card>

          <div className={cn("mt-4 transition-opacity", isFetching && !isLoading && "opacity-60")} aria-busy={isFetching}>
            {isLoading ? (
              <PageLoader label="Loading projects" />
            ) : error ? (
              <p role="alert" className="text-sm text-danger">{error.message}</p>
            ) : projects && projects.items.length ? (
              <>
                <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
                  {projects.items.map((p) => <ProjectCard key={p.id} project={p} />)}
                </div>
                {totalPages > 1 && (
                  <nav aria-label="Pagination" className="mt-5 flex items-center justify-center gap-3 text-sm">
                    <Button variant="secondary" size="sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Previous</Button>
                    <span className="text-muted">Page {page} of {totalPages}</span>
                    <Button variant="secondary" size="sm" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>Next</Button>
                  </nav>
                )}
              </>
            ) : (
              <Card>
                <EmptyState
                  icon={<Search size={20} />}
                  title={library?.total_projects ? "No matching projects" : "Your library is empty"}
                  message={library?.total_projects ? "Try a different search or clear some filters." : "Create a project to get started."}
                  action={!library?.total_projects ? <NewProjectButton /> : undefined}
                />
              </Card>
            )}
          </div>
        </section>
      </div>

      {folderDialog.open && (
        <FolderDialog key={folderDialog.folder?.id ?? "new"} open onClose={() => setFolderDialog({ open: false })} folder={folderDialog.folder} />
      )}
      <ConfirmDialog
        open={!!deleting}
        onClose={() => setDeleting(null)}
        title="Delete folder?"
        message={`"${deleting?.name}" will be deleted. Its projects stay in your library.`}
        confirmLabel="Delete folder"
        danger
        loading={remove.isPending}
        onConfirm={() =>
          deleting &&
          remove.mutate(deleting.id, {
            onSuccess: () => { toast.success("Folder deleted"); setDeleting(null); setScope({ kind: "all" }); },
            onError: (e) => toast.error(e.message),
          })
        }
      />
    </div>
  );
}
