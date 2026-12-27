"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Check, Loader2, PenLine, RotateCcw, Send, Sparkles, StickyNote, X } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/form-controls";
import { Segmented } from "@/components/ui/overlays";
import { formatRelative } from "@/lib/dates";
import { cn } from "@/lib/utils";
import {
  addInternalNote,
  approveDraft,
  createManualDraft,
  DRAFT_STATUS_LABELS,
  editDraft,
  generateDraft,
  refineDraft,
  rejectDraft,
  retrySend,
  sendDraft,
  submitDraft,
  withdrawDraft,
  type ConversationDetail,
  type Draft,
  type RefineAction,
} from "@/services/inbox";

const REFINE: { action: RefineAction; label: string }[] = [
  { action: "regenerate", label: "Regenerate" },
  { action: "improve_tone", label: "Improve tone" },
  { action: "shorter", label: "Make shorter" },
  { action: "more_professional", label: "More professional" },
];

/**
 * Bottom of the conversation: reply composer, AI draft editor and approval card
 * (Conversation, AIStates and Overlays boards). Every rule is enforced by the
 * server; this panel only shows the buttons that make sense for the draft's state.
 */
export function DraftPanel({ conversation }: { conversation: ConversationDetail }) {
  const queryClient = useQueryClient();
  const draft = conversation.active_draft;
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["inbox"] });
  };
  const onError = (error: Error) => toast.error(error.message);

  if (!draft || draft.status === "withdrawn" || draft.status === "sent") {
    return <Composer conversation={conversation} refresh={refresh} onError={onError} />;
  }
  return <DraftCard conversation={conversation} draft={draft} refresh={refresh} onError={onError} />;
}

function Composer({
  conversation,
  refresh,
  onError,
}: {
  conversation: ConversationDetail;
  refresh: () => void;
  onError: (e: Error) => void;
}) {
  const [mode, setMode] = useState<"Reply" | "Internal note">("Reply");
  const [instructions, setInstructions] = useState("");
  const [manual, setManual] = useState(false);
  const [subject, setSubject] = useState(`Re: ${conversation.subject}`);
  const [body, setBody] = useState("");
  const [note, setNote] = useState("");
  const canReply = conversation.permissions.can_reply;
  const noEmail = !conversation.lead.email;

  const generate = useMutation({
    mutationFn: () => generateDraft(conversation.id, instructions.trim() || undefined),
    onSuccess: () => {
      setInstructions("");
      refresh();
    },
    onError,
  });
  const createManual = useMutation({
    mutationFn: () => createManualDraft(conversation.id, subject.trim(), body.trim()),
    onSuccess: () => {
      setManual(false);
      setBody("");
      refresh();
    },
    onError,
  });
  const addNote = useMutation({
    mutationFn: () => addInternalNote(conversation.id, note.trim()),
    onSuccess: () => {
      setNote("");
      refresh();
      toast.success("Internal note added. Customers never see notes.");
    },
    onError,
  });

  return (
    <div className="border-t border-border bg-surface p-4">
      <div className="mb-3 flex items-center gap-3">
        <Segmented options={["Reply", "Internal note"] as const} value={mode} onChange={setMode} label="Composer" />
        {mode === "Reply" && noEmail ? <span className="text-label text-warning-ink">This lead has no email address.</span> : null}
      </div>
      {mode === "Internal note" ? (
        <div>
          <Textarea
            rows={3}
            maxLength={20000}
            placeholder="Only your team can see this note."
            aria-label="Internal note"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            className="border-warning-border bg-warning-bg/40"
          />
          <Button className="mt-2" variant="secondary" loading={addNote.isPending} disabled={!note.trim()} onClick={() => addNote.mutate()}>
            <StickyNote aria-hidden="true" /> Add note
          </Button>
        </div>
      ) : !canReply ? (
        <p className="text-table text-ink-muted">You can read this conversation, but only the lead’s owner or a manager can reply.</p>
      ) : manual ? (
        <div className="flex flex-col gap-2">
          <Input aria-label="Subject" maxLength={200} value={subject} onChange={(e) => setSubject(e.target.value)} />
          <Textarea aria-label="Message" rows={6} maxLength={20000} value={body} onChange={(e) => setBody(e.target.value)} placeholder="Write your reply…" />
          <div className="flex gap-2">
            <Button loading={createManual.isPending} disabled={!subject.trim() || !body.trim()} onClick={() => createManual.mutate()}>
              Save draft
            </Button>
            <Button variant="ghost" onClick={() => setManual(false)}>
              Cancel
            </Button>
          </div>
          <p className="text-label text-ink-muted">Hand-written replies follow the same approval rules as AI drafts.</p>
        </div>
      ) : (
        <div className="flex flex-col gap-2">
          <Input
            aria-label="Instructions for the AI (optional)"
            placeholder="Optional: tell the AI what to include, e.g. “offer a site visit on Saturday”"
            maxLength={500}
            value={instructions}
            onChange={(e) => setInstructions(e.target.value)}
          />
          <div className="flex flex-wrap gap-2">
            <Button
              className="bg-ai-fill text-white hover:bg-ai-fill-hover"
              loading={generate.isPending}
              disabled={noEmail}
              onClick={() => generate.mutate()}
            >
              <Sparkles aria-hidden="true" /> Generate reply
            </Button>
            <Button variant="secondary" disabled={noEmail} onClick={() => setManual(true)}>
              <PenLine aria-hidden="true" /> Write manually
            </Button>
          </div>
          <p className="text-label text-ink-muted">
            The AI writes a draft. Nothing is sent until {conversation.permissions.approval_required ? "a manager approves it" : "you press Send"}.
          </p>
        </div>
      )}
    </div>
  );
}

function DraftCard({
  conversation,
  draft,
  refresh,
  onError,
}: {
  conversation: ConversationDetail;
  draft: Draft;
  refresh: () => void;
  onError: (e: Error) => void;
}) {
  const { can_reply: canReply, can_approve: canApprove, approval_required: approvalRequired } = conversation.permissions;
  const [subject, setSubject] = useState(draft.subject);
  const [body, setBody] = useState(draft.body);
  const [comment, setComment] = useState("");
  const [rejecting, setRejecting] = useState(false);

  // When the server sends a new version (AI finished, someone else edited), show it.
  useEffect(() => {
    setSubject(draft.subject);
    setBody(draft.body);
  }, [draft.id, draft.version, draft.subject, draft.body]);

  const dirty = subject !== draft.subject || body !== draft.body;
  const run = (fn: () => Promise<unknown>, success?: string) =>
    fn()
      .then(() => {
        if (success) toast.success(success);
        refresh();
      })
      .catch(onError);

  const save = useMutation({ mutationFn: () => editDraft(draft.id, { version: draft.version, subject, body }), onSuccess: refresh, onError });
  const refine = useMutation({ mutationFn: (action: RefineAction) => refineDraft(draft.id, action), onSuccess: refresh, onError });
  const submit = useMutation({
    mutationFn: async () => {
      if (dirty) await editDraft(draft.id, { version: draft.version, subject, body });
      return submitDraft(draft.id);
    },
    onSuccess: () => {
      toast.success("Submitted for approval");
      refresh();
    },
    onError,
  });
  const sendNow = useMutation({
    mutationFn: async () => {
      if (dirty) await editDraft(draft.id, { version: draft.version, subject, body });
      return sendDraft(draft.id);
    },
    onSuccess: () => {
      toast.success("Sending…");
      refresh();
    },
    onError,
  });
  const approve = useMutation({
    mutationFn: () => approveDraft(draft.id, comment.trim() || undefined),
    onSuccess: () => {
      toast.success("Approved. Sending the email…");
      setComment("");
      refresh();
    },
    onError,
  });
  const reject = useMutation({
    mutationFn: () => rejectDraft(draft.id, comment.trim()),
    onSuccess: () => {
      toast.success("Sent back with your comment");
      setComment("");
      setRejecting(false);
      refresh();
    },
    onError,
  });

  const lastDecision = draft.approvals.at(-1);
  const sendFailed = draft.status === "failed" && draft.approvals.some((a) => a.decision !== "rejected");
  const editable = (draft.status === "draft" || draft.status === "rejected") && canReply;

  return (
    <div className="border-t border-border bg-surface p-4" aria-live="polite">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h3 className="text-card-title font-semibold">Reply</h3>
        {draft.source === "ai" ? (
          <Badge tone="ai" dot={false} icon={<Sparkles className="size-3" aria-hidden="true" />}>
            AI draft{draft.edited ? " · edited" : ""}
          </Badge>
        ) : (
          <Badge tone="slate" dot={false}>
            Written by {draft.created_by?.full_name ?? "a teammate"}
          </Badge>
        )}
        <Badge
          tone={
            draft.status === "failed" ? "red" : draft.status === "rejected" ? "amber" : draft.status === "submitted" ? "amber" : "blue"
          }
        >
          {DRAFT_STATUS_LABELS[draft.status]}
        </Badge>
        <span className="ml-auto text-label text-ink-muted">Updated {formatRelative(draft.updated_at).toLowerCase()}</span>
      </div>

      {draft.status === "generating" ? (
        <div className="flex items-center gap-3 rounded-control border border-ai-border bg-ai-tint px-3 py-3 text-table text-ai-ink">
          <Loader2 className="size-4 animate-spin" aria-hidden="true" />
          The AI is writing a reply with your local model (10–40 s)…
          <Button variant="ghost" size="sm" className="ml-auto" onClick={() => run(() => withdrawDraft(draft.id), "Cancelled")}>
            <X aria-hidden="true" /> Cancel
          </Button>
        </div>
      ) : null}

      {draft.status === "failed" && !sendFailed ? (
        <div className="rounded-control border border-danger-border bg-danger-bg px-3 py-3 text-table text-danger-ink">
          <p className="flex items-start gap-2">
            <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            Couldn’t write a reply: {draft.error_message}
          </p>
          {canReply ? (
            <div className="mt-2 flex flex-wrap gap-2">
              <Button size="sm" variant="secondary" onClick={() => refine.mutate("regenerate")} loading={refine.isPending}>
                <RotateCcw aria-hidden="true" /> Try again
              </Button>
              <Button size="sm" variant="ghost" onClick={() => run(() => withdrawDraft(draft.id))}>
                Write manually instead
              </Button>
            </div>
          ) : null}
        </div>
      ) : null}

      {sendFailed ? (
        <div className="rounded-control border border-danger-border bg-danger-bg px-3 py-3 text-table text-danger-ink">
          <p className="flex items-start gap-2">
            <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            {draft.error_message}
          </p>
          <Button size="sm" variant="secondary" className="mt-2" onClick={() => run(() => retrySend(draft.id), "Trying again…")}>
            <RotateCcw aria-hidden="true" /> Retry sending
          </Button>
        </div>
      ) : null}

      {draft.status === "rejected" && lastDecision?.comment ? (
        <p className="mb-3 rounded-control border border-warning-border bg-warning-bg px-3 py-2 text-table text-warning-ink">
          {lastDecision.decided_by?.full_name ?? "A manager"} asked for changes: “{lastDecision.comment}”
        </p>
      ) : null}

      {draft.status !== "generating" && !(draft.status === "failed" && !sendFailed) ? (
        <div className="flex flex-col gap-2">
          <Input aria-label="Subject" maxLength={200} value={subject} readOnly={!editable} onChange={(e) => setSubject(e.target.value)} className={cn(!editable && "bg-canvas")} />
          <Textarea
            aria-label="Message"
            rows={8}
            maxLength={20000}
            value={body}
            readOnly={!editable}
            onChange={(e) => setBody(e.target.value)}
            className={cn(!editable && "bg-canvas")}
          />
        </div>
      ) : null}

      {draft.needs_info.length && editable ? (
        <p className="mt-2 text-label text-warning-ink">Add before sending: {draft.needs_info.join(", ")}</p>
      ) : null}

      {editable ? (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {REFINE.map((r) => (
            <Button key={r.action} size="sm" variant="ghost" className="text-ai-ink" disabled={refine.isPending || dirty} title={dirty ? "Save your edits first" : undefined} onClick={() => refine.mutate(r.action)}>
              <Sparkles aria-hidden="true" /> {r.label}
            </Button>
          ))}
          <span className="ml-auto flex flex-wrap gap-2">
            <Button variant="ghost" onClick={() => run(() => withdrawDraft(draft.id), "Draft discarded")}>
              Discard
            </Button>
            {dirty ? (
              <Button variant="secondary" loading={save.isPending} onClick={() => save.mutate()}>
                Save
              </Button>
            ) : null}
            {approvalRequired ? (
              <Button loading={submit.isPending} disabled={!subject.trim() || !body.trim()} onClick={() => submit.mutate()}>
                <Check aria-hidden="true" /> Submit for approval
              </Button>
            ) : (
              <Button loading={sendNow.isPending} disabled={!subject.trim() || !body.trim()} onClick={() => sendNow.mutate()}>
                <Send aria-hidden="true" /> Send
              </Button>
            )}
          </span>
        </div>
      ) : null}

      {draft.status === "submitted" ? (
        <div className="mt-3 rounded-control border border-border bg-canvas p-3">
          <p className="text-table font-medium">
            Waiting for approval{draft.created_by ? ` · submitted by ${draft.created_by.full_name}` : ""}
          </p>
          {canApprove ? (
            <div className="mt-2 flex flex-col gap-2">
              <Input
                aria-label="Comment for the writer"
                placeholder={rejecting ? "What should change? (required)" : "Optional comment"}
                maxLength={500}
                value={comment}
                onChange={(e) => setComment(e.target.value)}
              />
              <div className="flex flex-wrap gap-2">
                {rejecting ? (
                  <>
                    <Button variant="destructive-outline" loading={reject.isPending} disabled={!comment.trim()} onClick={() => reject.mutate()}>
                      Send back for changes
                    </Button>
                    <Button variant="ghost" onClick={() => setRejecting(false)}>
                      Cancel
                    </Button>
                  </>
                ) : (
                  <>
                    <Button loading={approve.isPending} onClick={() => approve.mutate()}>
                      <Send aria-hidden="true" /> Approve & send
                    </Button>
                    <Button variant="secondary" onClick={() => setRejecting(true)}>
                      Request changes
                    </Button>
                  </>
                )}
              </div>
            </div>
          ) : (
            <p className="mt-1 text-label text-ink-muted">A Sales Manager, Admin or Owner will review it. You’ll get a notification.</p>
          )}
          {canReply ? (
            <Button variant="ghost" size="sm" className="mt-2" onClick={() => run(() => withdrawDraft(draft.id), "Withdrawn")}>
              Withdraw
            </Button>
          ) : null}
        </div>
      ) : null}

      {draft.status === "approved" || draft.status === "sending" ? (
        <p className="mt-3 flex items-center gap-2 text-table text-ink-secondary">
          <Loader2 className="size-4 animate-spin" aria-hidden="true" /> Sending through your email server…
        </p>
      ) : null}
    </div>
  );
}
