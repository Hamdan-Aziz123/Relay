import type { Metadata } from "next";

import { PlannedPage } from "@/components/shared/planned-page";

export const metadata: Metadata = { title: "Inbox" };

export default function Page() {
  return (
    <PlannedPage
      href="/inbox"
      description="Customer conversations, AI reply drafts and approvals in one place."
      boards={["Inbox.dc.html", "Conversation.dc.html"]}
    />
  );
}
