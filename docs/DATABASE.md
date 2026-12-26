# Relay — Database

PostgreSQL 16. Tables are created by SQL migrations in
`backend/migrations/versions/` (applied automatically by `make up`, or with
`make migrate`). Python classes describing them are in `backend/app/models/`.

_Last updated: Phase 6 (26 Dec 2026)_

## Conventions

* Primary keys are UUIDs (`gen_random_uuid()`), so IDs can't be guessed or
  counted.
* Times are `timestamptz` (stored in UTC; the UI shows the org/user time zone).
* `updated_at` is kept current by a trigger (`set_updated_at()`).
* Every tenant table has `organization_id` and a row-level security policy
  (see SECURITY.md §4).
* Emails are stored lowercase (a CHECK constraint enforces it).

## Phase 2 tables (migration 0002)

```
organizations ──< organization_memberships >── users
       │                    │
       │                    └── roles (owner, admin, sales_manager, sales_agent)
       ├──< invitations ──── roles
       └──< audit_logs
users ──< user_sessions
users ──< password_reset_tokens
```

| Table | Purpose | Key columns & constraints |
|---|---|---|
| `organizations` | A company using Relay (a "tenant"). | `slug` unique (`skyline-realty`), `timezone`, `currency` (PKR), `date_format`, `seat_limit` (placeholder, default 10) |
| `users` | A person who can sign in. | `email` unique + lowercase, `password_hash` (Argon2), `last_organization_id` (reopened after sign-in) |
| `roles` | Role definitions. `organization_id` NULL = built-in system role. | Partial unique indexes: one system role per key; one custom role per key per org (Phase 9) |
| `organization_memberships` | Which user belongs to which organization, with which role. Many-to-many between users and organizations. | Unique `(organization_id, user_id)`; `status` active/deactivated; `last_active_at` (Team board) |
| `invitations` | Pending invites. | `token_hash` unique; at most one *open* invitation per email per org (partial unique index); `expires_at` (7 days), `accepted_at`, `revoked_at` · **RLS** |
| `user_sessions` | Signed-in browsers. | `token_hash` unique; `active_organization_id`; `remember`; `last_seen_at`; `expires_at` |
| `password_reset_tokens` | One-time reset links. | `token_hash` unique; `expires_at` (60 min); `used_at` |
| `audit_logs` | Append-only history of important changes. | `action`, `entity_type`, `entity_id`, `metadata` (JSONB) · **RLS**; app role can't update/delete |

### Relationship words (for learning)

* **One-to-many**: one organization has many invitations (`invitations.organization_id`).
* **Many-to-many**: users ↔ organizations, through `organization_memberships`.
* **Foreign key**: a column that must point to an existing row
  (`ON DELETE CASCADE` removes children with the parent; `SET NULL` keeps the
  child and clears the link; `RESTRICT` refuses the delete).
* **Partial unique index**: uniqueness only for rows matching a condition, e.g.
  "one *open* invitation per email".

## Phase 3 tables (migration 0003)

```
pipelines ──< pipeline_stages
    │              │
    └──< leads >───┘        leads.owner_membership_id → organization_memberships
           ├──< inquiries   (append-only: exactly what the customer sent)
           ├──< activities  (append-only timeline)
           └──< notes
events (outbox) · notifications · public_forms · organization_counters
```

| Table | Purpose | Key columns & constraints |
|---|---|---|
| `pipelines` | Sales pipelines (one default per organization). | Partial unique index: one `is_default` per org |
| `pipeline_stages` | Stages of a pipeline (decision D7). | `kind`: open / won / lost; `color`; unique `(pipeline_id, position)` |
| `leads` | A potential customer. | `full_name` computed from first + last; `email_normalized` **unique per organization**; `phone_e164` indexed; `budget_amount`, `deal_value` (defaults to budget, D12); `priority`, `score`, `qualification_status` (filled by AI in Phase 5); `possible_duplicate_of_id`; `archived_at`; `last_activity_*`; CHECK: email or phone required |
| `inquiries` | Every message a customer sent, unchanged. | `reference_code` unique per org (SR-2026-1001); `submission_id` unique per org (idempotency); `matched_by` email/phone/none; `ip_hash` (not the IP) · **app may insert only** |
| `activities` | Lead timeline. | `actor_type` user/system/ai/customer; `type`; `summary`; `details` JSONB · **app may insert only** |
| `notes` | Team notes on a lead. | Author membership; edited time |
| `events` | Outbox: "lead.created", "inquiry.received", "lead.assigned", "lead.stage_changed", "lead.updated". | `dispatched_at` NULL until Phase 5 processes it |
| `notifications` | In-app notifications (shown from Phase 9). | Recipient membership; `read_at` |
| `public_forms` | The hosted inquiry form per organization (`/f/<slug>`). | `slug` unique; texts and options; `reference_prefix` (SR) |
| `organization_counters` | Running numbers per organization. | Primary key `(organization_id, key)`; incremented atomically |

Also: `organizations.default_phone_region` (PK) tells the phone normalizer how
to read numbers without a country code. The `pg_trgm` extension powers
"contains" search on lead names, emails, companies and phones.

Every table above has `organization_id` and the row-level security policy.

### Why inquiries are never edited
The original wording is the evidence of what the customer asked for. AI
summaries (Phase 5) and the team's edits to the lead never overwrite it. The
database enforces this: the app role has no UPDATE or DELETE right on
`inquiries` and `activities` (deleting a whole lead still removes them, through
the foreign key).

## Phase 4 changes (migration 0004)

| Column on `leads` | Type | Why |
|---|---|---|
| `version` | integer ≥ 1 | Goes up by 1 on every stage change. A move sent with an old version is refused (two people moving the same card). |
| `position` | double precision | Manual order inside a column. A dropped card gets the midpoint of its neighbours, so only one row changes. |
| `lost_details` | text ≤ 500 | Optional note next to the Lost reason. |

Index `ix_leads_stage_position (stage_id, position)` keeps column queries fast.

## Phase 5 tables (migration 0005)

| Table | What it holds |
|---|---|
| `ai_agent_configs` | One per organization: business info for prompts, qualification instructions, required fields, scoring weights, priority bands and budget range, confidence threshold, provider/model/temperature/timeout, auto-qualify switch, `version` |
| `ai_tasks` | Every AI job: type, lead, status (queued/running/succeeded/needs_review/failed), attempts, model, prompt version, input hash, shortened raw answer, parsed answer, sanitized error, duration. A unique index allows only one open qualification per lead |
| `lead_qualifications` | Every result (history kept, append-only): extracted facts, field confidences, confidence, score, score breakdown, priority, summary, missing info, next action, review reasons |

`leads.qualification_status` now moves through `pending → processing → completed / needs_review / failed`.

## Phase 6 tables (migration 0006)

| Table | What it holds |
|---|---|
| `conversations` | One email thread per lead: subject, status (open/closed/archived), unread count, needs response, latest sentiment, AI summary |
| `messages` | inbound (customer), outbound (sent), internal_note; sentiment; `email_message_id` (unique per org) and `in_reply_to` for threading; delete not allowed for the app |
| `email_drafts` | AI or manual replies, `version`, status generating → draft → submitted → approved → sending → sent (or rejected / withdrawn / failed); only one active per conversation |
| `approvals` | Who approved/rejected which draft version and why (append-only) |
| `outbound_emails` | One row per email leaving Relay; **unique `idempotency_key`** (`draft:<id>:v<version>`), fixed Message-ID, attempts, last error |

`ai_agent_configs` gained: `email_signature`, `response_length`, `require_email_approval`,
`agents_can_self_approve`, `analyze_sentiment`.

## Phase 7 tables (calendar)

| Table | What it stores |
|---|---|
| `calendar_settings` | One row per organization: working days, hours, buffer, default length, reminder timings, customer emails on/off |
| `meetings` | Site visits, calls, proposal meetings, internal meetings. `blocked_until` = end + buffer. `sequence` goes up on every change (used for safe editing and in .ics files) |
| `meeting_reminders` | Planned reminders (`customer_email`, `host_in_app`) with `send_at` and `status` |
| `meeting_history` | Who scheduled, rescheduled, cancelled, confirmed, completed (append-only: `relay_app` cannot UPDATE/DELETE) |

**The database itself refuses double bookings.** `meetings` has

```sql
EXCLUDE USING gist (host_membership_id WITH =,
                    tstzrange(starts_at, blocked_until, '[)') WITH &&)
WHERE (status <> 'cancelled')
```

Meaning: for the same host, two active meetings (including the buffer) may not
overlap. It needs the `btree_gist` extension (created by migration 0007). Even if
two people click "Schedule" at the same moment, only one row gets in.

## Phase 8 tables (automations)

| Table | What it stores |
|---|---|
| `workflows` | Name, status (draft / active / paused), the builder's `draft_definition`, `revision` (safe autosave), `current_version_id` |
| `workflow_versions` | Frozen definition per activation (v1, v2 …). Append-only for the app |
| `workflow_runs` | One run for one lead: copied definition (version pinning), trigger, status, error summary, `is_test`. **UNIQUE (workflow, lead, trigger_key) NULLS NOT DISTINCT**: one event starts a workflow once |
| `workflow_step_runs` | One row per node reached: status, attempt / max_attempts, `run_at` (next check), input / output / state JSON, error code + message, technical details, attempt history. **UNIQUE (run_id, node_id)** and a unique idempotency key |
| `assignment_groups` | Saved member lists for round-robin assignment |

`organizations.dev_flags` (JSON) holds development-only switches such as
`simulate_email_outage`; the server ignores them in production.

## Phase 9 changes

| Change | Why |
|---|---|
| `roles.permissions`, `roles.updated_at` + trigger `protect_system_roles` | Custom roles store their permission map; system roles stay read-only for the app |
| `organization_memberships.notification_prefs`, `last_digest_at` | Muted categories, daily summary email (sent once per day) |
| `media` table (bytea, ≤ 512 KB, RLS) | Organization logo and profile photos without extra storage |
| `leads.closed_at` (+ back-fill, index) | When a lead was won or lost, for the dashboard |
| `organizations.deletion_requested_at` | Locks an organization while it is being deleted |
| `ix_notifications_unread` | Fast unread badge |

## Phase 10 changes

| Change | Why |
|---|---|
| `lead_imports` table (RLS, file ≤ 2 MB, cleared when done) | CSV import: mapping, options, progress and skipped-row report |
| `organization_memberships.ui_prefs` | Personal page settings (hidden dashboard sections) |
| `ai_agent_configs.auto_summary_after` (0–50, default 0 = off) | Summarize a conversation every N messages |

## Phase 11 changes

| Change | Why |
|---|---|
| `email_verification_tokens` (hash only, one use, 48 h) | "Confirm your email" link at sign-up. Existing accounts are marked verified. |

## Database roles

| Role | Used by | Can |
|---|---|---|
| `relay` (from `POSTGRES_USER`) | Migrations, `make psql` | Everything (owner/superuser) |
| `relay_app` | The API and worker (`SET ROLE` on connect) | Read/write rows only; no RLS bypass; can't change system roles or delete audit entries |

`relay_app` is created by migration 0002. It is cluster-wide, so downgrading
the migration keeps it (other databases such as `relay_test` may use it).

## Tests

`make test-backend` creates a separate database `relay_test`, applies all
migrations, and empties it before each test. Your `relay` data is never touched.
