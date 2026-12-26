# Phase 3 report — Lead capture, deduplication & leads management

_Date: 24 Dec 2026 · Status: **Completed · Partly tested** (see §9)_

## 1. What was implemented

**Backend**
- Default sales pipeline (New, Qualified, Contacted, Proposal, Won, Lost) and a
  public inquiry form for every organization (also back-filled for organizations
  created before this phase).
- **Public inquiry form API** (no sign-in): form description, submission with
  reference numbers like `SR-2026-1001`, honeypot, per-IP and per-form rate
  limits, idempotent re-submission.
- **Deduplication**: email → phone → none, normalized (`+923001234567`),
  advisory lock + unique index against races, "fill empty fields only",
  automatic restore of archived leads, "possible duplicate" flag when email and
  phone point to different leads (managers notified).
- **Leads API**: list with views (All, My, Unassigned, Needs review, Archived),
  search (name, email, company, phone digits), filters (stage, priority,
  source, assigned to, created), sorting, pagination, tab counts, CSV export
  (formula-safe), duplicate check, create, edit, assign, stage changes (Lost
  needs a reason; Won/Lost must be reopened explicitly), archive/restore,
  permanent delete (Owner/Admin, audited), bulk assign/stage/archive/restore,
  timeline, inquiries, notes.
- Sales Agents only see and change leads assigned to them; leads they add are
  theirs.
- Outbox events and notifications are recorded for Phases 5 and 9.
- Inquiries and the timeline are append-only (enforced by database rights).

**Frontend**
- Hosted inquiry form `/f/<slug>` (InquiryForm board): all fields, sending /
  received-with-reference / error-keeps-your-answers states, hidden honeypot.
- **Leads page** (Leads board): view tabs with counts, search, filter menus,
  removable filter chips, column chooser (remembered), row selection with bulk
  bar (Assign, Change stage with lost-reason dialog, Archive/Restore),
  sortable columns, pagination with rows per page, Export, empty / no-results /
  error states.
- **Add / Edit lead drawer** (Overlays board) with the live duplicate warning.
- **Lead details** (LeadDetail board): header with badges and actions, summary
  card, tabs Overview / Activity (filterable) / Inquiries / Notes, side panel
  (assigned salesperson, stage with reopen and lost-reason flows, priority,
  deal value, next follow-up), archive and delete with confirmation,
  duplicate and archived banners.
- Header **New → New Lead** (and the **L** shortcut).
- Settings → Organization shows the inquiry form link with Copy / Open.

## 2. Why it was built this way

| Choice | Reason |
|---|---|
| Advisory lock **and** unique index | The lock makes simultaneous submissions wait their turn; the index is the database's final guarantee. Either alone has gaps. |
| `submission_id` from the browser | A double click or a retry after a timeout must not create a second inquiry. |
| Fill empty fields only | A new inquiry must never silently overwrite what the team already knows. Differences are noted in the timeline. |
| Inquiries append-only | The customer's original words stay available, whatever the AI or the team later write. |
| 404 for leads you can't see | Doesn't reveal that a colleague's (or another company's) lead exists. |
| Reopen must be explicit | Matches "Can't move Won → New, reopen first" on the AIStates board; Phase 4 adds drag-and-drop on top. |
| CSV cells starting with = + - @ get an apostrophe | Prevents spreadsheet formula injection from customer-typed text. |
| AI card, conversations, meetings, Import hidden | Built in Phases 5, 6, 7 and 10; no dead buttons or fake data. |

## 3. Files created or changed

```
backend/
  migrations/versions/20261224_0003_leads.py            (new)
  app/models/crm.py, app/models/identity.py (phone region), app/models/__init__.py
  app/core/context.py (new), app/core/database.py (timezone-aware datetimes)
  app/schemas/{leads,public}.py                         (new)
  app/services/{normalization,deduplication_service,lead_service,public_form_service,
                activity_service,event_service,counter_service}.py   (new)
  app/services/pipeline_defaults.py                     (now creates pipeline + form)
  app/api/routes/{leads,public}.py (new), app/api/router.py, app/api/deps.py
  tests/test_normalization_unit.py, tests/test_leads_api.py   (new)
  pyproject.toml (phonenumbers)
frontend/src/
  app/f/[orgSlug]/{page,public-inquiry-form}.tsx
  app/(app)/leads/page.tsx, app/(app)/leads/[id]/page.tsx
  components/leads/{leads-page,lead-detail-page,lead-form-drawer,lead-badges}.tsx + test
  components/layout/app-header.tsx (New menu), components/ui/overlays.tsx (checkbox menu items)
  app/(app)/settings/organization/page.tsx (inquiry form link)
  services/{leads,public-form}.ts + test, hooks/use-workspace-data.ts
docs/ API.md (new), DATABASE.md, LEARNING_GUIDE.md, phases/PHASE_3.md
```

## 4. Database changes

Migration **0003**: `pipelines`, `pipeline_stages`, `leads`, `inquiries`,
`activities`, `notes`, `events`, `notifications`, `public_forms`,
`organization_counters`, `organizations.default_phone_region`, `pg_trgm`,
row-level security on all of them, append-only rights on inquiries and
activities, and starter records for existing organizations. Details:
`docs/DATABASE.md`.

## 5. API endpoints

See `docs/API.md` (public form + leads tables).

## 6. Background jobs

None new. Events are stored in the outbox; the dispatcher arrives in Phase 5.

## 7. AI features

None yet. New website leads get `qualification_status = pending` ("Waiting" in
the AI Score column); Phase 5 picks them up.

## 8. Security considerations

Public endpoint: rate limits, honeypot, length limits, hashed IPs, no session
and no CSRF (exempt by design). Leads: permission per action, assigned-only
scope for agents, 404 across tenants and for invisible leads, RLS on every new
table, append-only history, audited permanent delete, formula-safe CSV,
`LIKE` wildcards escaped in search.

## 9. Test status (honest)

| Check | Result |
|---|---|
| Migrations 0002 → 0003 → down → down → up → up on a fresh **PostgreSQL 16.15** | **Passed** (19 tables; 12 with RLS forced) |
| Starter pipeline/form back-fill for existing organizations; reference prefixes (SR, BM, RX, ASP) | **Passed** |
| 10 parallel database sessions doing the lock-then-insert pattern for the same email | **Passed**: 1 lead, 10 inquiries, 10 distinct references |
| As `relay_app`: `UPDATE`/`DELETE` on inquiries refused; deleting a lead still removes its inquiries via the foreign key | **Passed** |
| Budget parser (2 crore, 45 lakh, 2.5 Cr, 50k, ranges, unclear text) | **Passed** (12 cases, plain Python) |
| Ruff lint + format, Python compiles | **Passed** |
| Frontend: 93 TS/TSX files parse; stand-in type check shows no errors in Relay's own code; URL-filter and pagination logic run with Node | **Passed** |
| Backend Pytest: `test_normalization_unit.py` (≈30 cases) and `test_leads_api.py` (16 tests incl. 10 concurrent submissions, tenant isolation, agent scope) | **Written, not run** (needs FastAPI/SQLAlchemy/phonenumbers) |
| Vitest: leads page helpers, badges, services | **Written, not run** |
| `next build`, real `tsc`, ESLint, mypy, browser click-through | **Not run** |

## 10. Known limitations

- Import Leads (CSV) is Phase 10; AI qualification card and "Run AI
  qualification after saving" are Phase 5; conversation, meeting tabs and the
  Email / Schedule buttons are Phases 6–7. They are hidden until then.
- Export downloads the current filtered list, not only the selected rows.
- The "Created" filter offers presets (7/30/90/365 days), not a calendar.
- Embedding the form on another website (iframe snippet, allowed domains) is
  Phase 9; the hosted page works now.
- Notifications are stored but the bell menu arrives in Phase 9.

## 11. How to test it yourself (after Phase 0 and Phase 2's checks)

1. `make up && make web`, sign in as Ali (Skyline Realty).
2. Settings → Organization → **Website inquiry form** → *Open form*. Submit the
   Lahore inquiry: Ahmed Khan, ahmed@example.com, +92 300 1234567, Buy an
   apartment, 2 crore, Lahore, Within 3 months, the message from the board,
   tick consent. You get a reference like SR-2026-1001.
3. Submit again from the form with the **same email** (another message). You
   get a new reference.
4. **Leads**: one Ahmed Khan, AI Score "Waiting", Stage New. Open him:
   Inquiries · 2, the timeline says "New inquiry attached … matched by email,
   no duplicate created", budget PKR 2,00,00,000.
5. Add a lead with the same email from **Add Lead**: the drawer warns before
   saving.
6. Try filters, search "0300 1234", column chooser, selection → Assign to
   Bilal, Change stage → Lost (asks for a reason), Archive and Restore, Export.
7. Sign in as Bilal (Sales Agent, private window): he sees only the leads
   assigned to him.
8. Approve Phase 3, or tell me what's wrong.

## 12. Recommended next step

Run Phases 1–3 on your Mac (Phase 0 first), fix whatever the first real
install/test run reports, then Phase 4 (CRM pipeline board with drag-and-drop,
undo, stage rules, list view).
