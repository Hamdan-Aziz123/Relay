"use client";

import { useMutation } from "@tanstack/react-query";
import { useState } from "react";

import { FormAlert } from "@/components/shared/form-alert";
import { Button } from "@/components/ui/button";
import { Field, Input, NativeSelect } from "@/components/ui/form-controls";
import { useApplyMe } from "@/hooks/use-current-user";
import { INDUSTRIES } from "@/lib/organization-options";
import { createOrganization } from "@/services/auth";

/** "Create organization" (organization switcher, or the no-organization screen). */
export function CreateOrganizationForm({ onDone }: { onDone?: () => void }) {
  const applyMe = useApplyMe();
  const [name, setName] = useState("");
  const [industry, setIndustry] = useState("Real Estate");
  const mutation = useMutation({
    mutationFn: createOrganization,
    onSuccess: (me) => {
      applyMe(me);
      onDone?.();
    },
  });

  return (
    <form
      className="flex flex-col gap-4"
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        if (name.trim() && !mutation.isPending) mutation.mutate({ name: name.trim(), industry });
      }}
    >
      <FormAlert error={mutation.error} />
      <Field id="new-org-name" label="Organization name" required>
        {(props) => <Input {...props} value={name} onChange={(e) => setName(e.target.value)} autoFocus />}
      </Field>
      <Field id="new-org-industry" label="Industry">
        {(props) => (
          <NativeSelect {...props} value={industry} onChange={(e) => setIndustry(e.target.value)}>
            {INDUSTRIES.map((option) => (
              <option key={option}>{option}</option>
            ))}
          </NativeSelect>
        )}
      </Field>
      <Button type="submit" disabled={!name.trim()} loading={mutation.isPending}>
        {mutation.isPending ? "Creating…" : "Create organization"}
      </Button>
      <p className="text-label text-ink-muted">You’ll be its Owner. Your other organizations stay as they are.</p>
    </form>
  );
}
