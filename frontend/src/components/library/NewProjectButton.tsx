"use client";

import { Plus } from "lucide-react";
import { useRouter } from "next/navigation";
import { useLayoutEffect, useState } from "react";
import { Button, type ButtonProps } from "@/components/shared/Button";
import { useToast } from "@/components/shared/Toast";
import { useCreateProject } from "@/hooks/useProjects";
import { ProjectFormDialog } from "./ProjectFormDialog";

export function NewProjectButton({ folderId, label = "New project", ...props }: ButtonProps & { folderId?: string; label?: string }) {
  const [open, setOpen] = useState(false);
  const [formKey, setFormKey] = useState(0);
  const create = useCreateProject();
  const router = useRouter();
  const toast = useToast();
  useLayoutEffect(() => () => setOpen(false), []); // close when the page is hidden

  return (
    <>
      <Button
        onClick={() => {
          create.reset();
          setFormKey((k) => k + 1);
          setOpen(true);
        }}
        {...props}
      >
        <Plus size={16} />
        {label}
      </Button>
      {open && (
        <ProjectFormDialog
          key={formKey}
          mode="create"
          open={open}
          initial={{ folder_id: folderId ?? null }}
          loading={create.isPending}
          error={create.error}
          onClose={() => setOpen(false)}
          onSubmit={(values) =>
            create.mutate(values, {
              onSuccess: (p) => {
                setOpen(false);
                toast.success(`Created "${p.title}"`);
                router.push(`/projects/${p.id}/overview`);
              },
            })
          }
        />
      )}
    </>
  );
}
