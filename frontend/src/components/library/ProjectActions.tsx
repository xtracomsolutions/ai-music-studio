"use client";

import { Copy, Download, FolderInput, MoreHorizontal, Pencil, Star, Trash2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useLayoutEffect, useRef, useState, type FormEvent } from "react";
import { Button } from "@/components/shared/Button";
import { cn } from "@/components/shared/cn";
import { ConfirmDialog } from "@/components/shared/ConfirmDialog";
import { SelectField, TextField } from "@/components/shared/Field";
import { Modal } from "@/components/shared/Modal";
import { useToast } from "@/components/shared/Toast";
import { useDeleteProject, useDuplicateProject, useLibrary, useUpdateProject } from "@/hooks/useProjects";
import { ApiError } from "@/services/api/client";
import { projectsApi } from "@/services/api/projects";
import type { Project } from "@/types/api";
import { downloadJson, safeFilename } from "@/utils/download";

type Dialog = null | "rename" | "move" | "delete";

function errorMessage(err: unknown, fallback: string) {
  return err instanceof ApiError ? err.message : fallback;
}

/** Overflow menu with every project action: rename, favourite, duplicate, move, export, delete. */
export function ProjectActions({ project, afterDelete, className }: { project: Project; afterDelete?: () => void; className?: string }) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [dialog, setDialog] = useState<Dialog>(null);
  const [title, setTitle] = useState(project.title);
  const [folderId, setFolderId] = useState(project.folder_id ?? "");
  const [exporting, setExporting] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const toast = useToast();
  const router = useRouter();
  const update = useUpdateProject();
  const duplicate = useDuplicateProject();
  const remove = useDeleteProject();
  const { data: library } = useLibrary();

  // Close transient UI when the page is hidden by client navigation.
  useLayoutEffect(() => () => {
    setMenuOpen(false);
    setDialog(null);
  }, []);

  useLayoutEffect(() => {
    if (!menuOpen) return;
    const onDoc = (e: MouseEvent) => {
      if (!menuRef.current?.contains(e.target as Node)) setMenuOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setMenuOpen(false);
    document.addEventListener("mousedown", onDoc);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDoc);
      document.removeEventListener("keydown", onKey);
    };
  }, [menuOpen]);

  const open = (d: Dialog) => {
    setMenuOpen(false);
    setTitle(project.title);
    setFolderId(project.folder_id ?? "");
    update.reset();
    setDialog(d);
  };

  const toggleFavourite = () => {
    setMenuOpen(false);
    update.mutate(
      { id: project.id, body: { is_favourite: !project.is_favourite } },
      {
        onSuccess: (p) => toast.success(p.is_favourite ? "Added to favourites" : "Removed from favourites"),
        onError: (e) => toast.error(errorMessage(e, "Could not update favourite")),
      },
    );
  };

  const doDuplicate = () => {
    setMenuOpen(false);
    duplicate.mutate(
      { id: project.id },
      {
        onSuccess: (copy) => toast.success(`Created "${copy.title}"`),
        onError: (e) => toast.error(errorMessage(e, "Could not duplicate project")),
      },
    );
  };

  const doExport = async () => {
    setMenuOpen(false);
    setExporting(true);
    try {
      const bundle = await projectsApi.bundle(project.id);
      downloadJson(bundle, `${safeFilename(project.title)}.ams.json`);
      toast.success("Project bundle downloaded");
    } catch (e) {
      toast.error(errorMessage(e, "Export failed"));
    } finally {
      setExporting(false);
    }
  };

  const submitRename = (e: FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    update.mutate(
      { id: project.id, body: { title: title.trim() } },
      { onSuccess: () => { setDialog(null); toast.success("Project renamed"); } },
    );
  };

  const submitMove = (e: FormEvent) => {
    e.preventDefault();
    update.mutate(
      { id: project.id, body: { folder_id: folderId || null } },
      { onSuccess: () => { setDialog(null); toast.success(folderId ? "Moved to folder" : "Removed from folder"); } },
    );
  };

  const confirmDelete = () =>
    remove.mutate(project.id, {
      onSuccess: () => {
        setDialog(null);
        toast.success(`Deleted "${project.title}"`);
        if (afterDelete) afterDelete();
        else router.refresh();
      },
      onError: (e) => toast.error(errorMessage(e, "Could not delete project")),
    });

  const items = [
    { label: "Rename", icon: Pencil, onClick: () => open("rename") },
    { label: project.is_favourite ? "Unfavourite" : "Favourite", icon: Star, onClick: toggleFavourite },
    { label: "Duplicate", icon: Copy, onClick: doDuplicate },
    { label: "Move to folder", icon: FolderInput, onClick: () => open("move") },
    { label: "Export bundle", icon: Download, onClick: doExport },
    { label: "Delete", icon: Trash2, onClick: () => open("delete"), danger: true },
  ];

  const renameError = update.error instanceof ApiError ? update.error.fieldErrors.title ?? update.error.message : undefined;

  return (
    <div ref={menuRef} className={cn("relative", className)}>
      <Button
        variant="ghost"
        size="icon"
        aria-label={`Actions for ${project.title}`}
        aria-haspopup="menu"
        aria-expanded={menuOpen}
        loading={exporting || duplicate.isPending}
        onClick={(e) => {
          e.preventDefault();
          e.stopPropagation();
          setMenuOpen((o) => !o);
        }}
        className="h-8 w-8"
      >
        {!(exporting || duplicate.isPending) && <MoreHorizontal size={18} />}
      </Button>
      {menuOpen && (
        <div
          role="menu"
          className="absolute right-0 z-40 mt-1 w-48 animate-rise overflow-hidden rounded-xl border border-border bg-panel py-1 shadow-panel"
          onClick={(e) => e.stopPropagation()}
        >
          {items.map(({ label, icon: Icon, onClick, danger }) => (
            <button
              key={label}
              role="menuitem"
              onClick={(e) => {
                e.preventDefault();
                onClick();
              }}
              className={cn(
                "flex w-full items-center gap-2.5 px-3 py-2 text-left text-sm hover:bg-panel-hover",
                danger ? "text-danger" : "text-text",
              )}
            >
              <Icon size={15} className={danger ? undefined : "text-muted"} />
              {label}
            </button>
          ))}
        </div>
      )}

      <Modal
        open={dialog === "rename"}
        onClose={() => setDialog(null)}
        title="Rename project"
        size="sm"
        footer={
          <>
            <Button variant="secondary" onClick={() => setDialog(null)}>Cancel</Button>
            <Button type="submit" form={`rename-${project.id}`} loading={update.isPending} disabled={!title.trim()}>
              Save
            </Button>
          </>
        }
      >
        <form id={`rename-${project.id}`} onSubmit={submitRename}>
          <TextField label="Title" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} error={renameError} />
        </form>
      </Modal>

      <Modal
        open={dialog === "move"}
        onClose={() => setDialog(null)}
        title="Move to folder"
        size="sm"
        footer={
          <>
            <Button variant="secondary" onClick={() => setDialog(null)}>Cancel</Button>
            <Button type="submit" form={`move-${project.id}`} loading={update.isPending}>Move</Button>
          </>
        }
      >
        <form id={`move-${project.id}`} onSubmit={submitMove}>
          <SelectField label="Folder" value={folderId} onChange={(e) => setFolderId(e.target.value)}>
            <option value="">No folder (library root)</option>
            {library?.folders.map((f) => (
              <option key={f.id} value={f.id}>{f.name}</option>
            ))}
          </SelectField>
          {!library?.folders.length && <p className="mt-2 text-xs text-muted">Create folders from the Library page.</p>}
        </form>
      </Modal>

      <ConfirmDialog
        open={dialog === "delete"}
        onClose={() => setDialog(null)}
        title="Delete project?"
        message={`"${project.title}" will be removed from your library.`}
        confirmLabel="Delete"
        danger
        loading={remove.isPending}
        onConfirm={confirmDelete}
      />
    </div>
  );
}
