# Phase 8 — Workflow automation engine & builder

_Status: Completed · Partly tested (2026-12-26)_

## What was added

**Backend**
- Migration `0008_workflows`: `workflows`, `workflow_versions`, `workflow_runs`,
  `workflow_step_runs`, `assignment_groups`, `organizations.dev_flags`, with
  row-level security and the uniqueness rules that make runs and steps idempotent.
- Engine (`app/workflows/`): node registry, 7 triggers (incl. hourly/daily
  schedule), If/else conditions with a Missing branch, 4 AI steps, 6 actions,
  Human approval (role + timeout + escalation), Wait, and a demo failure step.
- Graph validation that blocks activation; versions on activation; version pinning.
- Execution through Celery with row locks, retries (30 s / 2 min / 10 min),
  max 50 steps, loop protection between workflows, cancel, retry from failed step.
- Email safety: the workflow only sends an approved draft, through the existing
  outbound email row with its unique idempotency key.
- Dry-run tests against a real lead; 5 templates; round-robin assignment groups.
- Dev-only "Simulate email outage" switch for the failure → retry demo.
- New events: `lead.priority_changed`; `lead.stage_changed` and `meeting.scheduled`
  now include the stage id / meeting type.

**Frontend**
- `/automations`: stats, tabs All / Active / Drafts / Paused / Failed, table with
  row actions, failed-runs banner, template picker.
- `/automations/[id]`: builder with step library (drag or click), canvas
  (move, connect, delete; invalid connections refused), settings panel generated
  from the server's field list, rules editor, Input / output tab, Test tab,
  autosave with Saved / Saving / Unsaved / conflict states, validation issues,
  Active switch and Publish changes.
- `/automations/runs` and `/automations/runs/[id]`: run list and run page with
  timeline, error explanation, attempts, idempotency key, JSON tab, admin-only
  technical details, Approve / Reject, Retry from failed step, Cancel, previous runs.
- Settings → Integrations: Developer switches card (development only).

## Tests

| Test | Where | Result |
|---|---|---|
| Migration up / down / up, cascade delete, unique run per event, ON CONFLICT step insert | PostgreSQL 16 in Claude's sandbox | Passed |
| `tests/test_workflow_unit.py` (27: condition table, validation, templates, placeholders, schedule slots) | Sandbox | Passed |
| `lib/workflow-graph.test.ts` (5) | Sandbox | Passed |
| `tests/test_workflows.py` (11 end-to-end incl. outage → retry → one email) | Your Mac, `make test` | Not yet run |

## Moved to later phases (honest list)

- "Create meeting" and "Extract customer info" steps → Phase 10 (qualification already extracts the info).
- Canvas zoom / minimap, undo → Phase 10.
- Playwright browser test of the failure → retry scenario → Phase 11.
