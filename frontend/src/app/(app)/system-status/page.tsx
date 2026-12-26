import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";
import { HealthPanel } from "@/components/system/health-panel";

export const metadata: Metadata = { title: "System status" };

/**
 * Phase 1 proof that the pieces talk to each other:
 * browser → Next.js (/api proxy) → FastAPI → PostgreSQL, Redis, Celery worker,
 * Ollama and Mailpit. Becomes "Workspace health" in Settings in Phase 9.
 */
export default function SystemStatusPage() {
  return (
    <div className="mx-auto max-w-4xl">
      <PageHeader
        title="System status"
        description="Checks every service Relay needs. Start them with `make up`; open Ollama from your Applications folder."
      />
      <HealthPanel />
    </div>
  );
}
