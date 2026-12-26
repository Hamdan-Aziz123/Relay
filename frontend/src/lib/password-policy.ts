/**
 * The password rules from the Signup board. The same rules are enforced by the
 * server (backend/app/core/security.py); this copy only gives instant feedback.
 */

export interface PasswordRule {
  id: string;
  label: string;
  met: boolean;
}

export function passwordRules(password: string, email: string): PasswordRule[] {
  const lowered = password.toLowerCase();
  const fullEmail = email.trim().toLowerCase();
  const localPart = fullEmail.split("@")[0] ?? "";
  const containsEmail =
    (fullEmail.length > 0 && lowered.includes(fullEmail)) || (localPart.length >= 4 && lowered.includes(localPart));
  return [
    { id: "length", label: "At least 12 characters", met: password.length >= 12 },
    { id: "number", label: "One number", met: /\d/.test(password) },
    { id: "symbol", label: "One symbol", met: /[^A-Za-z0-9\s]/.test(password) },
    { id: "email", label: "Not your email", met: password.length > 0 && !containsEmail },
  ];
}

export function passwordIsValid(password: string, email: string): boolean {
  return password.length <= 128 && passwordRules(password, email).every((rule) => rule.met);
}
