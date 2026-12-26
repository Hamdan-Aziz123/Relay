# Phase 9 — Dashboard, notifications, custom roles, settings

_Status: Completed · Partly tested (2026-12-26)_

## What was added

**Backend**
- Migration `0009_settings_dashboard`: custom roles (`roles.permissions` + a
  trigger that protects the system roles), notification preferences, `media`
  table for images, `leads.closed_at` (with back-fill), organization deletion flag.
- Dashboard API: 9 KPIs with previous-period change, 12-week performance,
  pipeline by stage with PKR value, sources, recent activity, AI activity,
  automation status and recent failures; Sales Agents see only their own leads;
  30-second Redis cache; CSV export.
- Notifications API: tabs All / Approvals / Failures / Mentions, unread count,
  mark read / all read; per-person muting; daily summary email after 09:00
  (organization time), at most once a day (Celery Beat, Mailpit in development).
- Custom roles: create (copy a role), edit the permission matrix, delete when
  unused; assign them in Team (invite + role change); enforced on every request.
- Organization logo and profile photo uploads (checked by content, max 512 KB).
- Delete organization (Owner, typed confirmation, background job, others untouched).
- Audit log viewer API; AI Activity filters (operation, status).

**Frontend**
- Overview (dashboard) page with KPI cards, SVG charts, period selector, Export.
- Bell with unread badge and panel in the header.
- Settings: new Overview tab (sections + workspace health) and Security tab
  (audit log); Roles page editor; Team role pickers include custom roles;
  Organization: logo + danger zone; Profile: photo + notification settings;
  AI Agent → AI Activity filters.

## Tests

| Test | Where | Result |
|---|---|---|
| Migration up/down/up; system roles refuse changes even with RLS bypass; org delete cascades and leaves another org intact | PostgreSQL 16 in Claude's sandbox | Passed |
| `tests/test_phase9_unit.py` (permission cleaning, image sniffing, % change, categories) | Sandbox | Passed |
| `services/team.test.ts` | Sandbox | Passed |
| `tests/test_settings_dashboard.py` (6 end-to-end: roles, notifications, digest, dashboard exact numbers, uploads, delete org) | Your Mac, `make test` | Not yet run |

## Dashboard definitions

New = created in period · Qualified = new with score ≥ 60 · Won/Lost = moved to a
Won/Lost stage in period · Conversion = won ÷ (won + lost) · Won value = deal value
(or budget) of won leads · Awaiting contact and Meetings (next 7 days) are "right now".

## Moved to later phases (honest list)

- Dashboard "Customize" (choose cards) → Phase 10.
- Org-wide active sessions list for admins → Phase 10 (each person sees their own in Profile).
- Inquiry form editor, mentions/comments → Phase 10.
- Email verification at sign-up → Phase 10.
