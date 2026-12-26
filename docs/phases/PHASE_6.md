# Phase 6 report — Unified inbox, AI drafting, approval & Mailpit

_Date: 26 Dec 2026 · Status: **Completed · Partly tested** (see §5)_

## 1. What was implemented

**Backend**
- Migration `0006_inbox`: `conversations`, `messages`, `email_drafts`, `approvals`,
  `outbound_emails` (unique idempotency key) + Communication Style / Approval
  settings on `ai_agent_configs`. Existing leads get a conversation from their
  inquiries (back-fill). Row-level security on every table; sent messages and
  approval decisions can't be deleted by the app.
- Every website inquiry becomes an inbound message in the lead's conversation.
- **Customer reply simulator** (decision D5): `POST /dev/inbound-email` (Admins,
  not in production). Threads by `In-Reply-To`, then by the sender's lead.
- **AI drafting** (`app/ai/inbox_tasks.py`, prompt `email_draft@v1`): uses the
  thread, lead facts, latest qualification, tone, length, house rules, signature
  and optional salesperson instructions. Refine: Regenerate, Improve tone, Make
  shorter, More professional. Cancel while writing. Failure → "Write manually".
- **Approval, enforced on the server**: draft → submit → approve (Sales Manager+,
  or agents for their own drafts only if allowed) → send. `POST /drafts/{id}/send`
  works only when the organization turned approval off. The send job checks the
  approval for *that version* again right before sending.
- **Sending** through the email adapter (`integrations/email/base.py`: SMTP/Mailpit,
  memory for tests): one `outbound_emails` row per draft version, fixed
  `Message-ID`, 3 attempts, and an email whose outcome is unknown is never re-sent
  automatically.
- **Summaries** (`summary@v1`) on request and **sentiment** (`sentiment@v1`) for every
  customer message (can be turned off).
- Notifications: draft waiting for approval, sent back, email sent/failed, new reply.
- `POST /integrations/email/test` sends a test email to yourself (Mailpit).
- Stale-job sweeper also re-queues lost emails and fails stuck drafts.

**Frontend**
- **Inbox** (`/inbox`, `/inbox/[id]`): list with All / Unread / Assigned to me /
  Needs response / Archived + counts, search, unread styling, sentiment and
  "Needs approval" badges; conversation with AI summary card, thread (customer,
  sent replies, internal notes), lead side panel, Mark as done / Archive / Reopen.
- Composer: Reply / Internal note; **Generate reply** (violet) with optional
  instructions; Write manually; draft editor with AI tools, Save, Submit for
  approval (or Send when approval is off), Discard; approval card with
  Approve & send / Request changes; sending, sent, failed + Retry states.
- AI Agent page: new **Communication Style** and **Approval Settings** tabs.
- Settings → **Integrations**: Mailpit test email, Ollama status.
- Lead page: **Conversation** button.

## 2. Decisions
- D5: local reply simulator now; IMAP adapter optional in Phase 10.
- D8: Sales Manager and above approve; "agents approve own drafts" off by default.
- One active draft per conversation (simple and safe).
- **Attachments moved to Phase 10** (need file storage, type/size checks); not
  shown anywhere in the UI until then.
- Automatic summaries after N messages → Phase 10 (summaries are on request now).

## 3. New packages
None.

## 4. What you do
See the chat message (restart, tests, Ahmed Khan flow in the browser, Mailpit).

## 5. Testing status
| Check | Result |
|---|---|
| Migration 0006 up/down/up + back-fill on PostgreSQL 16 | **Passed** (Claude's sandbox) |
| Ruff lint + format | **Passed** |
| AI unit tests (26, incl. drafting prompt, rules for new schemas) | **Passed** in Claude's sandbox |
| `test_inbox.py` (14 DB tests: approval, idempotent send, refusal without approval, retries, threading, sentiment, summary, isolation) | Written · run with `make test` |
| Frontend helpers (`lib/inbox.test.ts`) | Passed with Node; run `make test` |
| Browser flow + Mailpit | **On your Mac** |
