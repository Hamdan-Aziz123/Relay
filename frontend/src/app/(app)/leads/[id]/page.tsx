"use client";

import { useParams } from "next/navigation";

import { LeadDetailPage } from "@/components/leads/lead-detail-page";

export default function Page() {
  const { id } = useParams<{ id: string }>();
  return <LeadDetailPage leadId={id} />;
}
