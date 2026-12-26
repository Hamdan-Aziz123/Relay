import type { Metadata } from "next";

import { PlannedPage } from "@/components/shared/planned-page";

export const metadata: Metadata = { title: "Automations" };

export default function Page() {
  return (
    <PlannedPage
      href="/automations"
      description="Build workflows that handle repetitive sales activities."
      boards={["Automations.dc.html", "Builder.dc.html", "WorkflowRun.dc.html"]}
    />
  );
}
