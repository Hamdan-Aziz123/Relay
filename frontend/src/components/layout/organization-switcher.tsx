"use client";

import { useMutation } from "@tanstack/react-query";
import { Check, ChevronsUpDown, Plus } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { CreateOrganizationForm } from "@/components/auth/create-organization-form";
import {
  Dialog,
  DialogContent,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/overlays";
import { useApplyMe, useCurrentUser } from "@/hooks/use-current-user";
import { cn, initials } from "@/lib/utils";
import { switchOrganization } from "@/services/auth";

/** Organization switcher from the Shell board (sidebar, under the logo). */
export function OrganizationSwitcher({ showLabels }: { showLabels: boolean }) {
  const { me } = useCurrentUser();
  const applyMe = useApplyMe();
  const router = useRouter();
  const [creating, setCreating] = useState(false);
  const switcher = useMutation({
    mutationFn: switchOrganization,
    onSuccess: (next) => {
      applyMe(next);
      toast.success(`Switched to ${next.organization?.name ?? "organization"}`);
      router.push("/dashboard");
    },
    onError: (error) => toast.error(error.message),
  });

  const organization = me?.organization;
  if (!me || !organization) return null;

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger
          aria-label={`Organization: ${organization.name}. Switch organization`}
          className={cn(
            "flex w-full cursor-pointer items-center gap-2.5 rounded-[10px] border border-white/10 bg-white/[0.06] p-2 text-left hover:bg-white/10",
            !showLabels && "justify-center",
          )}
        >
          <span className="flex size-[30px] shrink-0 items-center justify-center rounded-control bg-teal text-label font-bold">
            {initials(organization.name)}
          </span>
          {showLabels ? (
            <>
              <span className="hidden min-w-0 flex-1 lg:block">
                <span className="block truncate text-table font-semibold">{organization.name}</span>
                <span className="block truncate text-label text-border-strong">
                  {organization.industry} · {me.role?.name}
                </span>
              </span>
              <ChevronsUpDown className="hidden size-4 shrink-0 text-border-strong lg:block" aria-hidden="true" />
            </>
          ) : null}
        </DropdownMenuTrigger>
        <DropdownMenuContent className="w-72" side="right" align="start">
          <DropdownMenuLabel>Organizations</DropdownMenuLabel>
          {me.organizations.map((choice) => {
            const current = choice.id === organization.id;
            return (
              <DropdownMenuItem
                key={choice.id}
                disabled={switcher.isPending}
                onSelect={() => {
                  if (!current) switcher.mutate(choice.id);
                }}
              >
                <span className="flex size-7 shrink-0 items-center justify-center rounded-badge bg-[#ccfbf1] text-[11px] font-bold text-[#115e59]">
                  {initials(choice.name)}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">{choice.name}</span>
                  <span className="block truncate text-label text-ink-muted">
                    {choice.role.name} · {choice.member_count} member{choice.member_count === 1 ? "" : "s"}
                  </span>
                </span>
                {current ? <Check className="text-primary" aria-label="Current organization" /> : null}
              </DropdownMenuItem>
            );
          })}
          <DropdownMenuSeparator />
          <DropdownMenuItem onSelect={() => setCreating(true)}>
            <Plus aria-hidden="true" />
            Create organization
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      <Dialog open={creating} onOpenChange={setCreating}>
        <DialogContent title="Create organization" description="A separate workspace with its own leads and team.">
          <CreateOrganizationForm
            onDone={() => {
              setCreating(false);
              router.push("/dashboard");
            }}
          />
        </DialogContent>
      </Dialog>
    </>
  );
}
