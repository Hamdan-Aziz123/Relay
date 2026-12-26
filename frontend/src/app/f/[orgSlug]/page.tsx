import type { Metadata } from "next";

import { PublicInquiryForm } from "./public-inquiry-form";

export const metadata: Metadata = { title: "Contact us", robots: { index: false } };

/** Hosted website inquiry form: /f/<organization slug> (InquiryForm board). No sign-in. */
export default async function PublicFormPage({ params }: { params: Promise<{ orgSlug: string }> }) {
  const { orgSlug } = await params;
  return <PublicInquiryForm slug={orgSlug} />;
}
