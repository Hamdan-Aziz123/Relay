"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";

import { FormAlert, fieldError } from "@/components/shared/form-alert";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/form-controls";
import { Dialog, DialogClose, DialogContent } from "@/components/ui/overlays";
import { cn } from "@/lib/utils";
import { inviteMember, type AssignableRole } from "@/services/team";

export const ROLE_OPTIONS: { key: AssignableRole; name: string; description: string }[] = [
  { key: "admin", name: "Admin", description: "Settings, team, integrations and all data" },
  { key: "sales_manager", name: "Sales Manager", description: "Assign leads, approve emails, see whole pipeline" },
  { key: "sales_agent", name: "Sales Agent", description: "Work on assigned leads and draft replies" },
];

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/** "Invite team member" modal (Overlays board). */
export function InviteMemberDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<AssignableRole>("sales_agent");
  const [message, setMessage] = useState("");
  const [touched, setTouched] = useState(false);

  const mutation = useMutation({
    mutationFn: inviteMember,
    onSuccess: (invitation) => {
      void queryClient.invalidateQueries({ queryKey: ["team"] });
      toast.success(`Invitation sent to ${invitation.email}`);
      setName("");
      setEmail("");
      setMessage("");
      setTouched(false);
      mutation.reset();
      onOpenChange(false);
    },
  });

  const emailError =
    touched && !EMAIL_PATTERN.test(email.trim()) ? "Enter a valid work email." : fieldError(mutation.error, "email");

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        title="Invite team member"
        description="They’ll get an email with a link that expires in 7 days."
      >
        <form
          className="flex flex-col gap-4"
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            setTouched(true);
            if (!EMAIL_PATTERN.test(email.trim()) || mutation.isPending) return;
            mutation.mutate({
              email: email.trim(),
              full_name: name.trim() || undefined,
              role_key: role,
              message: message.trim() || undefined,
            });
          }}
        >
          <FormAlert error={mutation.error && !fieldError(mutation.error, "email") ? mutation.error : null} />
          <Field id="invite-name" label="Name">
            {(props) => <Input {...props} value={name} onChange={(e) => setName(e.target.value)} />}
          </Field>
          <Field id="invite-email" label="Work email" required error={emailError}>
            {(props) => (
              <Input {...props} type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoFocus />
            )}
          </Field>
          <fieldset>
            <legend className="mb-1.5 text-table font-medium text-ink-label">Role</legend>
            <div className="flex flex-col gap-2" role="radiogroup" aria-label="Role">
              {ROLE_OPTIONS.map((option) => (
                <label
                  key={option.key}
                  className={cn(
                    "flex cursor-pointer items-start gap-3 rounded-control border p-3",
                    role === option.key ? "border-primary bg-hover" : "border-border hover:bg-canvas",
                  )}
                >
                  <input
                    type="radio"
                    name="invite-role"
                    value={option.key}
                    checked={role === option.key}
                    onChange={() => setRole(option.key)}
                    className="mt-1 accent-[#2563eb]"
                  />
                  <span>
                    <span className="block text-body font-medium">{option.name}</span>
                    <span className="block text-table text-ink-muted">{option.description}</span>
                  </span>
                </label>
              ))}
            </div>
          </fieldset>
          <Field id="invite-message" label="Personal message (optional)" hint="Up to 500 characters.">
            {(props) => (
              <Input {...props} maxLength={500} value={message} onChange={(e) => setMessage(e.target.value)} />
            )}
          </Field>
          <div className="flex justify-end gap-2 pt-1">
            <DialogClose asChild>
              <Button variant="secondary">Cancel</Button>
            </DialogClose>
            <Button type="submit" loading={mutation.isPending}>
              {mutation.isPending ? "Sending…" : "Send invitation"}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
