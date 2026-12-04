import type { Metadata } from "next";
import { Suspense } from "react";
import { ImportStudio } from "@/components/audio-import/ImportStudio";
import { PageLoader } from "@/components/shared/Spinner";

export const metadata: Metadata = { title: "Import" };

export default function ImportPage() {
  return (
    <Suspense fallback={<PageLoader />}>
      <ImportStudio />
    </Suspense>
  );
}
