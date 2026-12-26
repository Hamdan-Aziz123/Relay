"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ImageUp, Trash2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { toast } from "sonner";

import { FormAlert } from "@/components/shared/form-alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form-controls";
import { Dialog, DialogContent } from "@/components/ui/overlays";
import { Card, CardHeader } from "@/components/ui/surfaces";
import { ME_QUERY_KEY } from "@/hooks/use-current-user";
import type { Organization } from "@/services/auth";
import { deleteOrganization, imageProblem, removeLogo, uploadLogo } from "@/services/organization-admin";

/** Organization logo (Organization board). PNG / JPEG / WebP, max 512 KB. */
export function LogoCard({ organization, editable }: { organization: Organization; editable: boolean }) {
  const queryClient = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ME_QUERY_KEY });
  const upload = useMutation({
    mutationFn: uploadLogo,
    onSuccess: () => {
      refresh();
      toast.success("Logo updated");
    },
    onError: (error) => toast.error(error.message),
  });
  const remove = useMutation({ mutationFn: removeLogo, onSuccess: refresh });
  return (
    <Card>
      <CardHeader title="Logo" description="Shown in Relay for your team. PNG, JPEG or WebP, up to 512 KB." />
      <div className="flex items-center gap-4">
        <div className="flex size-16 items-center justify-center overflow-hidden rounded-card border border-border bg-canvas">
          {organization.logo_url ? (
            // eslint-disable-next-line @next/next/no-img-element -- small same-origin image behind sign-in
            <img src={organization.logo_url} alt={`${organization.name} logo`} className="size-full object-contain" />
          ) : (
            <span className="text-card-title font-semibold text-ink-muted">{organization.name.slice(0, 2).toUpperCase()}</span>
          )}
        </div>
        {editable ? (
          <div className="flex gap-2">
            <input
              ref={input}
              type="file"
              accept="image/png,image/jpeg,image/webp"
              className="sr-only"
              aria-label="Choose a logo"
              onChange={(event) => {
                const file = event.target.files?.[0];
                event.target.value = "";
                if (!file) return;
                const problem = imageProblem(file);
                if (problem) toast.error(problem);
                else upload.mutate(file);
              }}
            />
            <Button variant="secondary" loading={upload.isPending} onClick={() => input.current?.click()}>
              <ImageUp aria-hidden="true" /> Upload logo
            </Button>
            {organization.logo_url ? (
              <Button variant="ghost" loading={remove.isPending} onClick={() => remove.mutate()}>
                Remove
              </Button>
            ) : null}
          </div>
        ) : null}
      </div>
    </Card>
  );
}

/** Danger zone: the Owner can delete the organization after typing its name. */
export function DangerZone({ organization }: { organization: Organization }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const remove = useMutation({
    mutationFn: () => deleteOrganization(typed),
    onSuccess: async () => {
      toast.success(`${organization.name} is being deleted`);
      setOpen(false);
      await queryClient.invalidateQueries({ queryKey: ME_QUERY_KEY });
      router.replace("/dashboard");
    },
  });
  return (
    <Card className="border-danger-border">
      <CardHeader title="Danger zone" description="Deleting removes every lead, conversation, meeting, workflow and file of this organization, for everyone. It can't be undone." />
      <Button variant="destructive-outline" onClick={() => setOpen(true)}>
        <Trash2 aria-hidden="true" /> Delete organization
      </Button>
      <Dialog
        open={open}
        onOpenChange={(next) => {
          setOpen(next);
          if (!next) setTyped("");
        }}
      >
        <DialogContent title={`Delete ${organization.name}?`} description="Members lose access at once. Other organizations they belong to are not affected.">
          <label className="block text-table font-medium">
            Type <b>{organization.name}</b> to confirm
            <Input className="mt-1.5" autoComplete="off" value={typed} onChange={(e) => setTyped(e.target.value)} />
          </label>
          {remove.error ? <FormAlert error={remove.error} className="mt-3" /> : null}
          <div className="mt-4 flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button variant="destructive" disabled={typed !== organization.name} loading={remove.isPending} onClick={() => remove.mutate()}>
              Delete forever
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </Card>
  );
}
