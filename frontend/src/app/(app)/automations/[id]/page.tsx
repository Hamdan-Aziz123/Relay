"use client";

import { useParams } from "next/navigation";

import { BuilderPage } from "@/components/automations/builder/builder-page";

export default function Page() {
  const { id } = useParams<{ id: string }>();
  return <BuilderPage workflowId={id} />;
}
