import type { Metadata } from "next";

import { AIAgentPage } from "@/components/ai/ai-agent-page";

export const metadata: Metadata = { title: "AI Agent" };

export default function Page() {
  return <AIAgentPage />;
}
