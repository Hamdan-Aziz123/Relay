import type { Metadata } from "next";
import { Suspense } from "react";

import { LeadsPage } from "@/components/leads/leads-page";

export const metadata: Metadata = { title: "Leads" };

export default function Page() {
  return (
    <Suspense>
      <LeadsPage />
    </Suspense>
  );
}
