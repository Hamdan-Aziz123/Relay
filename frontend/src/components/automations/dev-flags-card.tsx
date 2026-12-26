"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FlaskConical } from "lucide-react";
import { toast } from "sonner";

import { Card, CardHeader } from "@/components/ui/surfaces";
import { Switch } from "@/components/ui/toggles";
import { getDevFlags, setDevFlags } from "@/services/workflows";

/** Development-only switches (hidden in production): practise the failure → retry demo. */
export function DevFlagsCard({ canEdit }: { canEdit: boolean }) {
  const queryClient = useQueryClient();
  const flags = useQuery({ queryKey: ["integrations", "dev-flags"], queryFn: getDevFlags });
  const save = useMutation({
    mutationFn: setDevFlags,
    onSuccess: (data) => {
      queryClient.setQueryData(["integrations", "dev-flags"], data);
      toast.success(data.simulate_email_outage ? "Email outage simulated: emails will fail" : "Email sending back to normal");
    },
    onError: (error) => toast.error(error.message),
  });
  if (!flags.data?.available) return null;
  return (
    <Card className="border-dashed lg:col-span-2">
      <CardHeader
        title="Developer switches"
        description="Only in development. Use them to see how Relay handles failures."
        action={<FlaskConical className="size-5 text-ink-muted" aria-hidden="true" />}
      />
      <label className="flex items-center justify-between gap-4 text-table font-medium">
        <span>
          Simulate email outage
          <span className="block text-label font-normal text-ink-muted">
            Every customer email fails with a timeout (nothing is sent). Turn it off, then press Retry on the failed run.
          </span>
        </span>
        <Switch
          checked={flags.data.simulate_email_outage}
          disabled={!canEdit || save.isPending}
          onCheckedChange={(on) => save.mutate(on)}
        />
      </label>
    </Card>
  );
}
