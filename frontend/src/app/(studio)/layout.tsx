import { Suspense } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { PageLoader } from "@/components/shared/Spinner";

export default function StudioLayout({ children }: { children: React.ReactNode }) {
  return (
    <Suspense fallback={<PageLoader label="Loading your studio" />}>
      <AppShell>{children}</AppShell>
    </Suspense>
  );
}
