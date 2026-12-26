"use client";

import { Toaster as Sonner } from "sonner";

/**
 * Toasts appear bottom-right for 5 seconds; error toasts stay until dismissed
 * (pass `duration: Infinity` with toast.error). Usage anywhere:
 *   import { toast } from "sonner";
 *   toast.success("Lead created", { description: "Ahmed Khan was added to New." });
 */
export function Toaster() {
  return (
    <Sonner
      position="bottom-right"
      duration={5000}
      closeButton
      toastOptions={{
        classNames: {
          toast:
            "rounded-[10px]! border! border-border! bg-surface! shadow-overlay! font-sans! text-ink!",
          title: "text-body! font-semibold!",
          description: "text-table! text-ink-secondary!",
        },
      }}
    />
  );
}
