# Phase 10 — CSV import, next steps, ⌘K, shortcuts, remaining settings

_Status: Completed · Partly tested (2026-12-26)_

## What was added

**Backend**
- Migration `0010_import_search_prefs`: `lead_imports` table (RLS), personal
  `ui_prefs`, `auto_summary_after` on the AI settings.
- New permission `leads.import` (Owner, Admin, Sales Manager; can be given to
  custom roles).
- CSV import API: upload (2 MB / 5,000 rows), automatic column matching,
  preview (new / added to an existing lead / repeated in the file / skipped,
  with reasons and line numbers), background import (Celery, resumable,
  cancellable), report + "skipped rows" CSV, notification when done, audit entry.
  Imported leads skip AI and automations unless turned on.
- Next-step suggestions on every lead (list + details) and a "Next steps" list
  on the dashboard (rules first, AI suggestion last).
- `GET /search` for ⌘K (leads, conversations, automations, with permissions).
- Personal dashboard layout (`/me/ui-preferences`).
- Admin list of signed-in sessions with sign-out (`team.manage`, audited).
- Automatic conversation summary every N messages (AI Agent → Approval Settings;
  off by default).

**Frontend**
- Leads → **Import** wizard (`/leads/import`): drop a file → match columns →
  check → import with progress → report; recent imports; example file download.
- Leads table: new **Next Step** column (can be hidden with Columns); lead page
  shows the next step under the name.
- Dashboard: **Next steps** card and **Customize** (hide sections, saved per person).
- **⌘K** command menu + Search button in the header; shortcuts L / M / W / N.
- New menu: New lead, New meeting, New automation, Import leads (by permission).
- Settings → Security: **Signed-in sessions** (team.manage).
- Calendar `?new=1` and Automations `?new=1` open their "new" dialogs.

## Sample file

`docs/samples/sample_leads_50.csv` — 50 rows. On an organization with none of
these people yet, the preview should show **44 new, 3 repeated in the file,
3 skipped** (one row has no email and no phone, one has a bad email, one has
no name).

## Tests

| Test | Where | Result |
|---|---|---|
| Migration up/down/up, RLS on `lead_imports` (other org: 0 rows, insert refused), 2 MB limit | PostgreSQL 16 in Claude's sandbox | Passed |
| `tests/test_phase10_unit.py` (CSV reading, column guessing, row checks, next-step rules) + Phase 8/9 unit tests (35) | Sandbox | Passed |
| Sample CSV dry run (44 / 3 / 3) | Sandbox | Passed |
| `services/imports.test.ts` | Sandbox | Passed |
| `tests/test_imports_search.py` (6 end-to-end) | Your Mac, `make test` | Not yet run |

## Decisions

- No IMAP adapter (optional D5): it needs a real mailbox and password; the
  customer-reply simulator stays. Can be added later if you want it.
- Not built in this phase (honest list): the inquiry-form editor and
  @mentions/comments. They are optional extras; say if you want them before
  Phase 11. Email verification at sign-up moves to Phase 11 (security review).
- Dead-button audit: no button without an action was found (`PlannedPage` is
  no longer used by any page).
