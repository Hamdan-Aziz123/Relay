import type { Metadata } from "next";
import { Suspense } from "react";

import { RunsPage } from "@/components/automations/runs-page";

export const metadata: Metadata = { title: "Workflow runs" };

export default function Page() {
  return (
    <Suspense>
      <RunsPage />
    </Suspense>
  );
}
