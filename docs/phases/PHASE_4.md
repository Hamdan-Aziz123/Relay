# Phase 4 report — CRM pipeline

_Date: 26 Dec 2026 · Status: **Completed · Partly tested** (see §5)_

## 1. What was implemented

**Backend**
- Migration `0004_pipeline`: leads get `version` (optimistic concurrency),
  `position` (manual order inside a stage) and `lost_details`
  (optional note next to the Lost reason). Index on `(stage_id, position)`.
- `services/pipeline_service.py` — the single place where a lead changes stage.
  The Leads page, Lead details, bulk actions and the board all go through it,
  so the rules are the same everywhere:
  - target stage must belong to the lead's pipeline;
  - Won/Lost leads must be **reopened** to an open stage first
    (`409 REOPEN_REQUIRED`);
  - Lost needs a reason (`422 LOST_REASON_REQUIRED`); Won fills the deal value
    from the budget if it is empty (D12);
  - every move writes a timeline entry ("Stage changed: New → Qualified") and
    an outbox event `lead.stage_changed`;
  - a stale `version` is refused with `409 VERSION_CONFLICT` (two people
    moving the same card at once);
  - Sales Agents may move only their own leads (D9).
- Board API: `GET /pipeline` (columns with counts, open-pipeline value, first
  20 cards each; sort by last activity, created, value, score or manual),
  `GET /pipeline/columns/{id}` (load more), `PATCH /leads/{id}/stage`,
  `POST /leads/{id}/reopen`.
- Pipeline settings API (Owner/Admin): create/rename/delete pipelines, set the
  default, add/rename/recolour/reorder/delete open stages (only empty stages;
  Won and Lost always stay last). All changes are audited.
- New leads can be created in any open stage of the organization.

**Frontend**
- **Sales Pipeline page** (`/pipeline`): pipeline selector, search, owner,
  date and priority filters with removable chips, sort menu, Board/List switch,
  totals line.
- **Board** with drag and drop (dnd-kit): mouse, touch and keyboard
  (Tab → Space → arrows → Space). Drop-zone highlight, drag preview,
  optimistic move with rollback, "Undo" toast, invalid-move toast with a
  "Reopen" action, Lost-reason dialog, "Load more" per column, collapsed Lost
  column, "Move to…" menu on each card for people who don't drag.
- **List view** of the same pipeline.
- **Settings → Pipelines** page for Owners/Admins.
- Lead details and Leads page now share the Lost-reason dialog and show the
  extra details.

## 2. Files
Backend: `migrations/versions/20261226_0004_pipeline.py`,
`schemas/pipeline.py`, `services/pipeline_service.py`,
`api/routes/pipeline.py`, `tests/test_pipeline_api.py`; changes in
`models/crm.py`, `services/lead_service.py`,
`services/deduplication_service.py`, `schemas/leads.py`, `api/router.py`.

Frontend: `components/pipeline/*` (page, board, card, list, lost-reason
dialog), `lib/pipeline-rules.ts` (+ test), `services/pipeline.ts`,
`app/(app)/pipeline/page.tsx`, `app/(app)/settings/pipelines/page.tsx`;
changes in `nav-items.ts`, `leads-page.tsx`, `lead-detail-page.tsx`,
`services/leads.ts`, `package.json` (dnd-kit).

## 3. New packages
`@dnd-kit/core`, `@dnd-kit/sortable`, `@dnd-kit/utilities` — free, MIT,
project-local (installed into `frontend/node_modules` by `npm install`).

## 4. Decisions applied
D7 (stages), D9 (agents move own leads, Lost needs reason), D12 (deal value
defaults to budget).

## 5. Testing status
| Check | Result |
|---|---|
| Migration 0004 up/down/up on PostgreSQL 16 | **Passed** (Claude's sandbox) |
| Ruff lint + format (backend) | **Passed** |
| `pipeline-rules` unit tests (9) | **Passed** (run with Node) |
| Stand-in TypeScript check of new frontend files | Passed (only stand-in noise) |
| 11 Pytest API tests (`test_pipeline_api.py`) | **Passed** on your Mac (make test, 26 Dec) |
| Real `npm run typecheck` / build | **Run on your Mac** |
| Drag and drop in the browser | **Manual check on your Mac** |

## 6. Known limitations
- List view sorts "Deal value" by created date (the list API has no value sort yet).
- Custom pipeline per lead source is Phase 8 (workflows).
