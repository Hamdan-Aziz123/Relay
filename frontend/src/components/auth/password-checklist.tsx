import { Check, Circle } from "lucide-react";

import { passwordRules } from "@/lib/password-policy";
import { cn } from "@/lib/utils";

/** Live checklist under a new-password field (Signup board). */
export function PasswordChecklist({ password, email, id }: { password: string; email: string; id?: string }) {
  return (
    <ul id={id} className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-label" aria-label="Password requirements">
      {passwordRules(password, email).map((rule) => (
        <li key={rule.id} className={cn("flex items-center gap-1.5", rule.met ? "text-success-ink" : "text-ink-muted")}>
          {rule.met ? (
            <Check className="size-3.5" aria-hidden="true" />
          ) : (
            <Circle className="size-3" aria-hidden="true" />
          )}
          <span>
            {rule.label}
            <span className="sr-only">{rule.met ? " (done)" : " (not yet)"}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}
