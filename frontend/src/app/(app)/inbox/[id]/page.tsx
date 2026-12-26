"use client";

import { useParams } from "next/navigation";
import { Suspense } from "react";

import { InboxPage } from "@/components/inbox/inbox-page";

export default function Page() {
  const { id } = useParams<{ id: string }>();
  return (
    <Suspense>
      <InboxPage conversationId={id} />
    </Suspense>
  );
}
