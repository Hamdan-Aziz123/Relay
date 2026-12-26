import type { Metadata } from "next";

import { PlannedPage } from "@/components/shared/planned-page";

export const metadata: Metadata = { title: "Overview" };

export default function Page() {
  return (
    <PlannedPage
      href="/dashboard"
      description="Monitor your sales activity, lead performance, and customer engagement."
      boards={["Dashboard.dc.html"]}
    />
  );
}
