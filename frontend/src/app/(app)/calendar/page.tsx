import type { Metadata } from "next";

import { PlannedPage } from "@/components/shared/planned-page";

export const metadata: Metadata = { title: "Calendar" };

export default function Page() {
  return (
    <PlannedPage
      href="/calendar"
      description="Meetings, site visits and calls with your leads."
      boards={["Calendar.dc.html", "Meeting.dc.html"]}
    />
  );
}
