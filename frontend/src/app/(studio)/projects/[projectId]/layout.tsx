import { Suspense } from "react";
import { ProjectShell } from "@/components/project/ProjectShell";
import { PageLoader } from "@/components/shared/Spinner";

export default function ProjectLayout({ children }: { children: React.ReactNode }) {
  return (
    <Suspense fallback={<PageLoader label="Loading project" />}>
      <ProjectShell>{children}</ProjectShell>
    </Suspense>
  );
}
