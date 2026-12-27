import { AlertTriangle, ChevronDown } from "lucide-react";
import * as React from "react";

import { cn } from "@/lib/utils";

/**
 * Form controls from the design system board.
 * Labels sit above fields; required fields get a red asterisk; error messages
 * explain how to fix the problem and are announced to screen readers.
 */

const controlBase =
  "w-full rounded-control border border-border-strong bg-surface text-body text-ink placeholder:text-ink-disabled transition-shadow focus-visible:border-primary focus-visible:shadow-[0_0_0_3px_var(--color-focus-ring)] focus-visible:outline-none disabled:cursor-not-allowed disabled:border-border disabled:bg-subtle disabled:text-ink-disabled aria-[invalid=true]:border-danger";

export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(
  ({ className, ...props }, ref) => (
    <input ref={ref} className={cn(controlBase, "h-10 px-3", className)} {...props} />
  ),
);
Input.displayName = "Input";

export const Textarea = React.forwardRef<
  HTMLTextAreaElement,
  React.TextareaHTMLAttributes<HTMLTextAreaElement>
>(({ className, ...props }, ref) => (
  <textarea
    ref={ref}
    className={cn(controlBase, "min-h-[88px] resize-y px-3 py-2.5 leading-normal", className)}
    {...props}
  />
));
Textarea.displayName = "Textarea";

/** Native <select> styled like the board: accessible and keyboard-friendly by default. */
export const NativeSelect = React.forwardRef<
  HTMLSelectElement,
  React.SelectHTMLAttributes<HTMLSelectElement>
>(({ className, children, ...props }, ref) => (
  <div className="relative">
    <select
      ref={ref}
      className={cn(controlBase, "h-10 cursor-pointer appearance-none pl-3 pr-9", className)}
      {...props}
    >
      {children}
    </select>
    <ChevronDown
      aria-hidden="true"
      className="pointer-events-none absolute right-3 top-3 size-4 text-ink-muted"
    />
  </div>
));
NativeSelect.displayName = "NativeSelect";

export function Label({
  className,
  required,
  children,
  ...props
}: React.LabelHTMLAttributes<HTMLLabelElement> & { required?: boolean }) {
  return (
    <label className={cn("mb-1.5 block text-table font-medium text-ink-label", className)} {...props}>
      {children}
      {required ? (
        <span className="text-danger" aria-hidden="true">
          {" "}
          *
        </span>
      ) : null}
    </label>
  );
}

interface FieldProps {
  id: string;
  label: string;
  required?: boolean;
  hint?: string;
  error?: string;
  children: (controlProps: {
    id: string;
    "aria-invalid"?: boolean;
    "aria-describedby"?: string;
    "aria-required"?: boolean;
  }) => React.ReactNode;
}

/** Label + control + hint/error, wired together for accessibility. */
export function Field({ id, label, required, hint, error, children }: FieldProps) {
  const messageId = error || hint ? `${id}-message` : undefined;
  return (
    <div className="w-full min-w-0">
      <Label htmlFor={id} required={required}>
        {label}
      </Label>
      {children({
        id,
        "aria-invalid": error ? true : undefined,
        "aria-describedby": messageId,
        "aria-required": required || undefined,
      })}
      {error ? (
        <p id={messageId} role="alert" className="mt-1.5 flex items-center gap-1 text-label text-danger-ink">
          <AlertTriangle className="size-3 shrink-0" aria-hidden="true" />
          {error}
        </p>
      ) : hint ? (
        <p id={messageId} className="mt-1.5 text-label text-ink-muted">
          {hint}
        </p>
      ) : null}
    </div>
  );
}
