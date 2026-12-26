import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { HealthReport } from "@/types/health";

import { HealthPanel, HealthReportView } from "./health-panel";

function report(overrides: Partial<HealthReport> = {}): HealthReport {
  return {
    status: "ok",
    checked_at: "2026-12-23T10:00:00Z",
    version: "0.1.0",
    dependencies: [
      { name: "postgres", label: "PostgreSQL", status: "ok", required: true, latency_ms: 4, detail: "Connected" },
      { name: "redis", label: "Redis", status: "ok", required: true, latency_ms: 2, detail: "Connected" },
      {
        name: "ollama",
        label: "Ollama (local AI)",
        status: "down",
        required: false,
        latency_ms: 2003,
        detail: "Not reachable. Open the Ollama app on your Mac.",
      },
    ],
    ...overrides,
  };
}

function renderWithQuery(ui: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("HealthReportView", () => {
  it("lists every service with a text status, not colour alone", () => {
    render(<HealthReportView report={report({ status: "degraded" })} />);
    const list = screen.getByRole("list", { name: "Services" });
    const rows = within(list).getAllByRole("listitem");
    expect(rows).toHaveLength(3);
    expect(within(rows[0]!).getByText("Running")).toBeInTheDocument();
    expect(within(rows[2]!).getByText("Offline")).toBeInTheDocument();
    expect(screen.getByText("Relay works, but some services are offline")).toBeInTheDocument();
  });

  it("explains a required outage", () => {
    render(<HealthReportView report={report({ status: "down" })} />);
    expect(screen.getByText("A required service is down")).toBeInTheDocument();
  });
});

describe("HealthPanel", () => {
  it("shows the report returned by the API, including a 503 report", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify(report({ status: "down" })), {
          status: 503,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );
    renderWithQuery(<HealthPanel />);
    expect(await screen.findByText("A required service is down")).toBeInTheDocument();
  });

  it("shows a clear error when the backend can't be reached", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response("Internal Server Error", { status: 500 })),
    );
    renderWithQuery(<HealthPanel />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Can't reach the Relay API");
    expect(screen.getByRole("button", { name: /try again/i })).toBeInTheDocument();
  });
});
