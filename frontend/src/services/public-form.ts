/** The public website inquiry form (no sign-in). */

import { apiRequest } from "./api";

export interface PublicForm {
  slug: string;
  organization_name: string;
  organization_phone: string | null;
  headline: string;
  title: string;
  intro: string;
  interest_options: string[];
  timeline_options: string[];
  consent_text: string;
}

export interface PublicInquiry {
  submission_id: string;
  full_name: string;
  email: string;
  phone: string;
  company_name?: string;
  interest?: string;
  budget?: string;
  location?: string;
  timeline?: string;
  message: string;
  consent: boolean;
  website?: string; // honeypot, always empty for people
}

export const getPublicForm = (slug: string) => apiRequest<PublicForm>(`/public/forms/${encodeURIComponent(slug)}`);

export const submitInquiry = (slug: string, body: PublicInquiry) =>
  apiRequest<{ reference: string; message: string }>(`/public/forms/${encodeURIComponent(slug)}/inquiries`, {
    method: "POST",
    json: body,
  });
