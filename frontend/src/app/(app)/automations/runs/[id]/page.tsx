"use client";

import { useParams } from "next/navigation";

import { RunPage } from "@/components/automations/run-page";

export default function Page() {
  const { id } = useParams<{ id: string }>();
  return <RunPage runId={id} />;
}
