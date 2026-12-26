"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Field, Input, NativeSelect } from "@/components/ui/form-controls";
import { Dialog, DialogClose, DialogContent } from "@/components/ui/overlays";

/** Same list as the backend (app/schemas/pipeline.py LOST_REASONS). */
export const DEFAULT_LOST_REASONS = [
  "Chose another agency",
  "Found a property elsewhere",
  "Budget too low",
  "Not ready to buy",
  "No response",
  "Not a fit",
  "Other",
];

/**
 * "Move to Lost" dialog from the AIStates board: a reason (required) and
 * optional details. Nothing is saved until "Move to Lost" is pressed.
 */
export function LostReasonDialog({
  stage,
  reasons = DEFAULT_LOST_REASONS,
  loading = false,
  onCancel,
  onConfirm,
}: {
  stage: { name: string } | null;
  reasons?: string[];
  loading?: boolean;
  onCancel: () => void;
  onConfirm: (reason: string, details: string | null) => void;
}) {
  const [reason, setReason] = useState("");
  const [details, setDetails] = useState("");

  useEffect(() => {
    setReason("");
    setDetails("");
  }, [stage]);

  const name = stage?.name ?? "Lost";
  return (
    <Dialog open={stage !== null} onOpenChange={(open) => !open && onCancel()}>
      <DialogContent title={`Move to ${name}`} description="Tell us why so your team can learn from it.">
        <form
          className="flex flex-col gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            if (reason) onConfirm(reason, details.trim() || null);
          }}
        >
          <Field id="lost-reason" label="Reason" required>
            {(props) => (
              <NativeSelect {...props} autoFocus value={reason} onChange={(e) => setReason(e.target.value)}>
                <option value="" disabled>
                  Choose a reason…
                </option>
                {reasons.map((option) => (
                  <option key={option}>{option}</option>
                ))}
              </NativeSelect>
            )}
          </Field>
          <Field id="lost-details" label="Details (optional)">
            {(props) => (
              <Input
                {...props}
                maxLength={500}
                placeholder="e.g. Found a cheaper unit in Bahria Town."
                value={details}
                onChange={(e) => setDetails(e.target.value)}
              />
            )}
          </Field>
          <div className="flex justify-end gap-2">
            <DialogClose asChild>
              <Button variant="secondary">Cancel</Button>
            </DialogClose>
            <Button type="submit" variant="destructive" disabled={!reason} loading={loading}>
              Move to {name}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
