import type { Metadata } from "next";

import { PlannedPage } from "@/components/shared/planned-page";

export const metadata: Metadata = { title: "AI Agent" };

export default function Page() {
  return (
    <PlannedPage
      href="/ai-agent"
      description="Configure how Relay understands, qualifies, and communicates with your customers."
      boards={["AIAgent.dc.html"]}
    />
  );
}
