"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { FormAlert } from "@/components/shared/form-alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form-controls";
import { Dialog, DialogContent } from "@/components/ui/overlays";
import { Checkbox } from "@/components/ui/toggles";
import { useDirectory } from "@/hooks/use-workspace-data";
import { deleteGroup, listGroups, saveGroup, type AssignmentGroup } from "@/services/workflows";

/** Assignment groups for round-robin ("Lahore team"): a saved list of members. */
export function GroupsDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const queryClient = useQueryClient();
  const groups = useQuery({ queryKey: ["automations", "groups"], queryFn: listGroups, enabled: open });
  const directory = useDirectory();
  const [editing, setEditing] = useState<{ id?: string; name: string; members: string[] } | null>(null);
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ["automations", "groups"] });
  const save = useMutation({
    mutationFn: () => saveGroup({ name: editing!.name, member_ids: editing!.members }, editing!.id),
    onSuccess: () => {
      toast.success("Group saved");
      setEditing(null);
      refresh();
    },
  });
  const remove = useMutation({
    mutationFn: (group: AssignmentGroup) => deleteGroup(group.id),
    onSuccess: refresh,
    onError: (error) => toast.error(error.message),
  });

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next) setEditing(null);
        onOpenChange(next);
      }}
    >
      <DialogContent title="Assignment groups" description="Round-robin takes turns between the members of a group.">
        {editing ? (
          <div className="flex flex-col gap-3">
            <label className="block text-table font-medium">
              Name
              <Input className="mt-1.5" maxLength={80} value={editing.name} onChange={(e) => setEditing({ ...editing, name: e.target.value })} />
            </label>
            <div>
              <p className="mb-1.5 text-table font-medium">Members</p>
              <div className="flex max-h-56 flex-col gap-1.5 overflow-y-auto">
                {directory.data?.map((m) => (
                  <label key={m.membership_id} className="flex cursor-pointer items-center gap-2 text-table">
                    <Checkbox
                      checked={editing.members.includes(m.membership_id)}
                      onCheckedChange={(v) =>
                        setEditing({
                          ...editing,
                          members: v === true ? [...editing.members, m.membership_id] : editing.members.filter((x) => x !== m.membership_id),
                        })
                      }
                    />
                    {m.full_name} <span className="text-ink-muted">· {m.role.name}</span>
                  </label>
                ))}
              </div>
            </div>
            {save.error ? <FormAlert error={save.error} /> : null}
            <div className="flex justify-end gap-2">
              <Button variant="ghost" onClick={() => setEditing(null)}>
                Back
              </Button>
              <Button loading={save.isPending} disabled={!editing.name.trim() || editing.members.length === 0} onClick={() => save.mutate()}>
                Save group
              </Button>
            </div>
          </div>
        ) : (
          <div className="flex flex-col gap-2">
            {groups.data?.length === 0 ? <p className="text-table text-ink-muted">No groups yet.</p> : null}
            {groups.data?.map((g) => (
              <div key={g.id} className="flex items-center gap-2 rounded-control border border-border px-3 py-2">
                <button
                  type="button"
                  className="min-w-0 flex-1 cursor-pointer text-left"
                  onClick={() => setEditing({ id: g.id, name: g.name, members: g.members.map((m) => m.membership_id) })}
                >
                  <span className="block text-table font-medium">{g.name}</span>
                  <span className="block truncate text-label text-ink-muted">{g.members.map((m) => m.full_name).join(", ") || "No active members"}</span>
                </button>
                <Button variant="ghost" size="icon-sm" aria-label={`Delete ${g.name}`} onClick={() => remove.mutate(g)}>
                  <Trash2 aria-hidden="true" />
                </Button>
              </div>
            ))}
            <Button variant="secondary" className="self-start" onClick={() => setEditing({ name: "", members: [] })}>
              New group
            </Button>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
