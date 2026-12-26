"use client";

import { useQueryClient } from "@tanstack/react-query";
import { LogOut } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { Avatar } from "@/components/ui/avatar";
import { Tooltip } from "@/components/ui/overlays";
import { useCurrentUser } from "@/hooks/use-current-user";
import { cn } from "@/lib/utils";
import { logout } from "@/services/auth";

/** Signed-in user + Log out, at the bottom of the sidebar (Shell board). */
export function UserCard({ showLabels }: { showLabels: boolean }) {
  const { me } = useCurrentUser();
  const queryClient = useQueryClient();
  const [signingOut, setSigningOut] = useState(false);
  if (!me) return null;

  async function signOut() {
    setSigningOut(true);
    try {
      await logout();
      queryClient.clear();
      window.location.assign("/login?reason=signed-out");
    } catch (error) {
      setSigningOut(false);
      toast.error(error instanceof Error ? error.message : "Couldn't sign out. Try again.");
    }
  }

  const logoutButton = (
    <button
      type="button"
      onClick={() => void signOut()}
      disabled={signingOut}
      aria-label="Log out"
      className="flex size-8 shrink-0 cursor-pointer items-center justify-center rounded-badge text-border-strong hover:bg-white/10 hover:text-white disabled:opacity-50"
    >
      <LogOut className="size-4" aria-hidden="true" />
    </button>
  );

  return (
    <div className={cn("flex items-center gap-2 border-t border-white/10 pt-3", !showLabels && "flex-col")}>
      <Link
        href="/settings/profile"
        aria-label={`Your profile: ${me.user.full_name}`}
        className="flex min-w-0 flex-1 items-center gap-2.5 rounded-control p-1 hover:bg-white/[0.08]"
      >
        <Avatar name={me.user.full_name} src={me.user.avatar_url} size="md" />
        {showLabels ? (
          <span className="hidden min-w-0 lg:block">
            <span className="block truncate text-table font-semibold text-white">{me.user.full_name}</span>
            <span className="block truncate text-label text-border-strong">{me.user.email}</span>
          </span>
        ) : null}
      </Link>
      {showLabels ? logoutButton : <Tooltip content="Log out" side="right">{logoutButton}</Tooltip>}
    </div>
  );
}
