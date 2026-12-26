import { AuthShell } from "@/components/auth/auth-shell";

/** Sign-in, sign-up, password reset and invitation pages share the brand layout. */
export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return <AuthShell>{children}</AuthShell>;
}
