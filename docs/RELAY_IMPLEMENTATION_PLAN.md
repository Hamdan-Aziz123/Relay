# Relay — Complete End-to-End Implementation Plan

**Product:** Relay — AI Sales & Customer Engagement Platform
**Source of requirements:** `Relay_Master_Project_Prompt.md` (all 20 sections) + the Claude Design file "Relay — AI Sales & Customer Engagement Platform" (29 boards on 9 pages)
**Plan date:** 21 December 2026
**Status (24 Dec 2026):** Phases 1–3 written in `relay/` and statically checked (not yet run on a Mac). Phase 0 (your Mac setup) is pending. Decisions D1–D3, D7, D9 and D12 are applied with their recommended defaults; change any of them and the code is adjusted. Progress: `relay/docs/IMPLEMENTATION_PROGRESS.md`.

---

## How to read this document

| Part | What it contains |
|---|---|
| 1 | Complete analysis of the master prompt, section by section, so nothing is missed |
| 2 | Analysis of your 29 design boards, and features the designs add beyond the master prompt |
| 3 | How you give me the designs (already solved) and how we will work together |
| 4 | Decisions I need from you before Phase 1 |
| 5 | The phased plan (Phase 0 to Phase 12), each with your tasks marked **👤 YOU** |
| 6 | Reference specs: database, API, permissions, AI, scoring, workflow engine, dedup, calendar |
| 7 | Testing plan, documentation plan, demo script |
| 8 | Requirement traceability: every master-prompt requirement mapped to a phase |
| 9 | Risks and the full "what you must do" checklist |

Status labels used everywhere (from master prompt §19): **Completed · In Progress · Pending · Blocked · Tested · Not Yet Tested**.

---

# PART 1 — ANALYSIS OF THE MASTER PROMPT

The master prompt asks for a production-minded, fully integrated SaaS (not a UI demo, not CRUD only), built as a learning project where every major decision is explained in beginner-friendly language. Below is every section, condensed, with the implications for implementation.

## §1 Project overview
- Relay = **CRM + AI + Workflow Automation**, integrated as one application.
- Target users: real estate agencies, marketing/digital agencies, service businesses, sales teams, SMBs.
- Canonical scenario (the "Lahore inquiry"): *"I want to buy a 2-bedroom apartment in Lahore. My budget is 2 crore. I want to move within 3 months."* — 17 steps: submit → validate → save in PostgreSQL → dedupe check → attach-or-create → AI analysis → AI extracts intent/budget/location/requirements/urgency/missing info/summary → **Python rules calculate score and priority** → appears in CRM → salesperson reviews/assigns → AI drafts follow-up → human edits/approves → sent via configured email integration → customer books meeting → meeting recorded + activity updated → dashboard updates → workflow history records every step.
- **Implication:** this journey is the acceptance test for the whole project (Phase 12 Playwright test follows it exactly).

## §2 Objectives (16)
Capture from multiple sources · organized records · **prevent duplicates** · AI qualification · visual pipeline · unified inbox · AI replies · **human approval by default** · meetings · workflows (trigger/condition/action) · track every activity and execution · dashboards · **org-configurable AI agent** · multi-org isolation · auth + RBAC · **runs locally with no mandatory paid services**. Must look and behave like a real SaaS.

## §3 Technology stack (fixed unless a compatibility issue is explained first)
- **Frontend:** Next.js, React, TypeScript, Tailwind, shadcn/ui, Recharts, React Flow, **dnd-kit**, React Hook Form, Zod, TanStack Query. Modular components. Real API calls only; mock data allowed only temporarily.
- **Backend:** Python, FastAPI, SQLAlchemy ORM, Pydantic, Alembic, PostgreSQL. **Modular monolith.** Modules: routes, services, models, schemas, auth, AI, workflows, background jobs, integrations, config/utils.
- **Database:** PostgreSQL is the single source of truth. No browser storage / Python dicts as data stores.
- **Background:** Redis (broker), Celery (workers), Celery Beat (schedules). Examples: qualification, summarization, reminders, workflow execution, email processing, retries.
- **AI:** Ollama runtime + small quantized pretrained model; `ollama` package or `httpx`; Pydantic validation; optional Hugging Face sentiment classifier. **Adapter layer** so other providers can be added.
- **Tools:** Docker Compose, Git/GitHub, Pytest, Vitest, Playwright, Ruff, mypy, Bandit, GitHub Actions.
- **Email:** Mailpit locally; never send real customer email by default.
- **Calendar:** internal calendar first; ICS export/import where practical; Google Calendar later via separate adapter.

## §4 Hardware & cost constraints
MacBook Pro 2019, i7-9750H (6 cores), 16 GB RAM, Intel UHD 630, x86_64. Prefer Intel-macOS-compatible solutions; no Apple-silicon/GPU assumptions; small quantized model chosen **after** compatibility and speed testing; never assume fast inference; AI runs asynchronously; no paid infra, AI APIs, email or DB/VPS. Runs locally with Docker Compose. Hosted demo (Vercel/Neon/Render) may come later, **with an alternative if Redis/Celery workers can't run on free tiers**.

## §5 Pages & navigation (~9 sections + auth)
| § | Section | Key requirements |
|---|---|---|
| 5.1 | Auth | signup, login, logout, persistent session, protected routes, secure hashing, token **or** session auth with expiry/refresh, backend auth dependencies, org membership, roles/permissions, never plaintext passwords, never expose sensitive auth info to frontend |
| 5.2 | Dashboard | total/new/qualified leads, awaiting contact, won, lost, conversion rate, upcoming meetings, recent activity, AI activity, workflow status, recent failures; Recharts; **server-side aggregation** via `GET /api/v1/dashboard/overview` |
| 5.3 | Pipeline | stages New, Qualified, Contacted, Proposal, Won, Lost; grouped view; dnd-kit drag; open details; assign; change status; search/filter; show priority & qualification; latest activity; `PATCH /api/v1/leads/{id}/stage` with the 7-step server check (auth → org ownership + permission → validate destination stage → update → record activity → frontend refresh). **Invalid moves rejected server-side.** |
| 5.4 | Leads | list, search, filter, sort, pagination, create, edit, assign, delete/archive, details page `/leads/{id}` (contact, company, requirements, AI result, score, priority, owner, stage, inquiry history, conversation history, notes, meetings, timeline). **Deduplication** (normalize email & phone, match within org, defined policy, attach inquiry or create lead, record activity, preserve every inquiry, **transactions + constraints for concurrency**, never frontend-only) |
| 5.5 | Inbox | list/search/filter (status, assignment), open conversation, read messages, see lead, internal notes, AI draft, edit, approve/reject, history. Entities: conversations, messages, email drafts, approvals. 10-step drafting flow. Email provider behind adapter. Never auto-send AI replies. |
| 5.6 | Calendar | upcoming; day/week/month; create; link to lead; title/description; date/time; reschedule; cancel; details; reminders. Endpoints: availability, meetings CRUD. Backend: validate, check availability, **prevent double booking**, save, link lead+org, activity, schedule reminders. Google later, separate from core logic. |
| 5.7 | Automations | React Flow builder; triggers/conditions/actions; create/name/describe/add nodes/connect/configure/save/edit/activate/deactivate/history/failed/retry. **Execution only on backend**, JSON definitions in PostgreSQL, engine responsibilities (load, validate, triggers, conditions, registered actions, record, errors, retries, history). Module layout `workflows/engine.py, registry.py, triggers.py, conditions.py, actions/*.py`. Celery execution, `workflow_runs` + `workflow_step_runs`. Statuses: Pending, Running, Completed, Failed, Waiting for approval, Cancelled. Logs, error messages, retry policy, max retries, **idempotency, duplicate-action prevention**, human handoff. Retrying must never send an email twice. Run detail page `/automations/runs/{id}`. **A demo workflow that deliberately fails and can be retried.** |
| 5.8 | AI Agent config | business description, industry, qualification instructions, priority rules, scoring weights, tone, email instructions, missing-info rules, provider, model, confidence thresholds, approval requirements. Table `ai_agent_configs` (id, organization_id, system_prompt, qualification_rules, scoring_weights, provider, model, approval_requirements, updated_at). Loaded into prompts per org. No code execution via config; validate user instructions; isolate per org. |
| 5.9 | Settings | organization (name, details, preferences); team (invite, list, roles, activate/deactivate); roles & permissions (Owner, Admin, Sales Manager, Sales Agent; define capabilities); integrations status pages (AI, email, calendar); secrets server-side only, never returned to frontend. |

## §6 AI integration (complete requirements)
- **6.1 Architecture vocabulary:** Ollama = runtime; model = downloaded pretrained weights; Python decides *when* AI runs; AI service builds prompts; Pydantic validates; PostgreSQL stores; Celery runs long AI tasks. AI never starts workflows on its own.
- **6.2 Model selection:** small, quantized, instruction-following; check Ollama compatibility, memory, 16 GB RAM, CPU-only speed, **structured-output reliability**; document limitations; selected only after testing.
- **6.3 No training.** Pull a pretrained model once; works offline afterwards. Fine-tuning optional future work only with a labelled dataset.
- **6.4 Module:** `backend/app/ai/` with `client.py` (Ollama comms, model selection, timeouts, connection errors, missing model, normalized responses), `prompts.py` (qualification, summarization, drafting, sentiment, missing info, next action), `schemas.py`, `qualification.py`, `scoring.py` (deterministic Python), `summarization.py`, `sentiment.py`, `email_drafting.py`.
- **6.5 Lead qualification:** extract intent, budget, location, requirements, urgency, timeline, missing info, key details, summary. Example output: Purchase · PKR 20,000,000 · Lahore · 2-bed apartment · within 3 months · High · missing area + financing. **The LLM is never the sole authority for the score**: AI extraction + Python rules + configurable weights + confidence checks. Formula documented and configurable; no hardcoded "88". Must handle low confidence, missing info, failed calls, invalid responses, manual review.
- **6.6 Email drafting:** context = inquiry, lead, history, org description, tone, salesperson instructions. Stored in PostgreSQL. Human approval required by default.
- **6.7 Summarization:** on request or length threshold; identifies requirements, decisions, open questions, commitments, next steps; validated; stored; shown in conversation.
- **6.8 Sentiment:** Positive/Neutral/Negative on incoming messages; LLM first; HF classifier only if testing proves need.
- **6.9 Missing info & next action:** suggestions only, never uncontrolled actions.
- **6.10 AI-assisted decisions:** AI classifies/extracts; **Python workflow logic decides** (validate → check condition → act, else manual review). LLM cannot bypass permissions.
- **6.11 Execution flow (14 steps)** event → decide → queue → load records → load org config → build prompt → call Ollama → model runs → response → Pydantic → business checks → save → task status → UI. Handle timeouts, model unavailable, invalid JSON, unexpected output, low confidence, empty response, worker failures. Never silently discard failures; log without leaking customer data.
- **6.12 When AI runs:** new lead → qualify; new incoming message → optional sentiment; Generate Reply click → draft; summary request/threshold → summarize; workflow AI step → that task; next-action request → suggestions. No continuous background AI.
- **6.13 Security/reliability:** input + output validation, prompt versioning, timeouts, retries, org config, safe user instructions, **prompt-injection protection** for external content, no generated code execution, no permission decisions by LLM, human approval for external comms, AI task logging, no credentials in prompts.

## §7 Database
Minimum tables: `organizations, users, roles, organization_memberships, leads, inquiries, activities, pipelines, pipeline_stages, conversations, messages, email_drafts, approvals, meetings, workflows, workflow_runs, workflow_step_runs, ai_agent_configs, (AI task records), integrations` + supporting tables. Relationships listed (org→users/leads/workflows/AI config; lead→inquiries/activities/conversations/meetings; conversation→messages/drafts; workflow→runs→step runs). Proper FKs, indexes, unique constraints, timestamps, deletion policies. **Multi-tenancy essential** — changing an ID in a request must never expose another org's data. Alembic only; initial migrations + documented workflow.

## §8 API design
REST under `/api/v1/`. Full endpoint list (auth, public inquiries, leads, pipeline, inbox, drafts approve/reject, calendar, workflows incl. activate/deactivate/runs/retry, dashboard, AI endpoints for qualification status, generation, summary, sentiment, config). Every endpoint: validate body, correct status codes, consistent errors, authN, authZ, org scope, response schemas, no internal exception leaks, OpenAPI documented. No infra/credential details exposed.

## §9 Security
AuthN vs AuthZ explained; RBAC with 4 roles (Owner: full incl. billing placeholders, team, roles; Admin: settings/users per policy, integrations, CRM, workflows; Sales Manager: team leads, assign, pipeline review, monitor; Sales Agent: assigned leads, conversations, meeting requests, drafts). **Permissions defined centrally**, never scattered in UI. Backend enforcement mandatory. Plus: hashing, secure sessions/tokens, CORS, env-var secrets, input validation, ORM against SQL injection, org isolation, **rate limiting on public inquiry endpoint**, safe logging, dependency checks, no secrets in Git, never expose integration credentials.

## §10 Project structure
Prescribed `frontend/src/{app,components,services,hooks,schemas,types,lib}` and `backend/app/{api/routes, models, schemas, services, ai, workflows, integrations, workers, core}` + `migrations/`, `tests/`. May adjust but keep separation; no giant mixed files. **This plan follows that structure exactly** (Section 6.1).

## §11 Integration architecture
Adapters for AI (Ollama first), email (Mailpit first; sending separate from drafting), calendar (internal first; external sync separate; calendar never depends on Google).

## §12 UX & design
Modern, professional, clean hierarchy, consistent spacing/type, reusable components, responsive, accessible, empty/loading/error states, destructive confirmations, success feedback, status indicators, consistent tables/filters; avoid gradients, oversized cards and "generic AI template" look. **Every page functional; no dead buttons.** Search, filters, pagination, forms, DnD, tabs, dialogs must work with real data.

## §13 Error handling & reliability
Explicit list: validation, DB connection, duplicate submissions, auth failures, permission failures, AI unavailable, model missing, AI timeout, invalid AI output, Redis down, Celery down, workflow failure, email failure, calendar conflicts. Proper error responses, operational logs, no stack traces to users, persisted background job status, visible pending/running/completed/failed.

## §14 Testing
Backend Pytest list (16 areas incl. org isolation, dedupe, inquiry preservation, scoring, approval requirements, meeting conflicts, workflow retries, idempotency, dashboard numbers). Frontend Vitest (forms, validation, UI states, filters, pipeline interactions, builder interactions, errors). Playwright journey (13 steps) **plus failure scenarios**.

## §15 Milestones
10 milestones: Foundation → Auth/Org → Leads & capture → Pipeline → AI qualification → Inbox & drafting → Calendar → Workflow engine → AI config & dashboard → Quality/security/docs/demo. Each must produce a working, tested result.

## §16 Documentation & learning
Explain ~32 concepts using Relay examples (HTTP, REST, keys, relationships, ORM, migrations, authN/Z, RBAC, multi-tenancy, sync/async, Redis, Celery, workers, LLMs, pretrained models, Ollama, prompt engineering, structured outputs, Pydantic, AI limits, orchestration, triggers/conditions/actions, retries, idempotency, adapters, API security). Nine required docs: `README.md`, `docs/ARCHITECTURE.md`, `docs/DATABASE.md`, `docs/API.md`, `docs/AI_INTEGRATION.md`, `docs/WORKFLOW_ENGINE.md`, `docs/SECURITY.md`, `docs/DEMO_GUIDE.md`, `docs/IMPLEMENTATION_PROGRESS.md`.

## §17 End-to-end demo (9 parts)
Inquiry · duplicate detection · AI qualification (show job, worker, Ollama call, structured response, Pydantic, Python scoring, stored result) · CRM · AI drafting with Mailpit delivery · meeting with availability check · automation (React Flow → trigger → AI → condition → draft → approval → history) · **failure and retry** · dashboard. Must be real functionality, not a recording or simulation.

## §18 Engineering rules (28)
All adopted as non-negotiable rules for every phase (modular monolith, separation of concerns, no business logic in components/route files, SQLAlchemy, Alembic, Pydantic, Zod, consistent types, no permanent mocks, configurable rules, validate AI, no AI authorization, no auto-send, no generated code execution, tenant isolation, background jobs, retries, idempotency, no silent errors, no exposed secrets, no dead buttons, test before "complete", no skipped migrations, minimal libraries, Intel Mac compatibility, explain complexity first, **never claim untested features work**).

## §19 How the agent must work
1) Inspect environment first. 2) Present architecture & plan. 3) Implement milestone by milestone, and at each end report 12 items (what, why, files, FE/BE/DB interaction, APIs, relationships, libraries, run tests, honest results, update docs, remaining work, next milestone). Don't move on with major errors open. 4) Teach while implementing. 5) Real implementation, not placeholders; if credentials are missing, build interface + config + local alternative and document it; **never fabricate integration success**. 6) Maintain `IMPLEMENTATION_PROGRESS.md`. 7) Protect the environment: explain before installs, project-local deps, no unrelated system changes, ask before destructive ops.

## §20 Definition of done (27 items)
Captured verbatim as the final checklist in Part 9.

### Environment inspection results (master prompt §19, step 1)

| Item | Finding |
|---|---|
| Project folder `/Users/dev/Public/Relay project` | **Empty.** New repository; nothing to preserve. |
| Where I can run commands | A Linux x86_64 sandbox on your Mac that sees this folder. It has Python 3.10, Node 22, uv and git, **but no Docker and it cannot control macOS apps.** |
| Your Mac (from our earlier analysis) | Intel i7-9750H. Check whether it's the 15-inch (max macOS Sequoia 15) or 16-inch (max macOS Tahoe 26). Ollama needs macOS 14+; Docker Desktop supports the current and two previous macOS versions (27, 26, 15 today). |
| Docker, PostgreSQL, Redis, Ollama on your Mac | **Not yet verified.** You will run a check script in Phase 0 and paste the output to me. |
| Design files | Found and readable: 29 boards. A copy is now saved in `design/boards/`. |

---

# PART 2 — ANALYSIS OF YOUR 29 DESIGN BOARDS

## 2.1 Design system extracted (Board `Main` — the source for Tailwind tokens)

| Token group | Values |
|---|---|
| Font | **Inter** 400/500/600/700, tabular numbers for metrics/tables |
| Type scale | Page title 26/600 · Section 18/600 · Card heading 15/600 · Body 14/400 · Table 13/400 · Label 12/500 uppercase · Metadata 12/400 |
| Brand | Deep Navy `#172554` (sidebar/brand) · Primary Blue `#2563EB` (primary actions, selection only) · Soft Blue `#3B82F6` · **AI Violet `#7C3AED`** (anything AI) · AI Tint `#F3E8FF` · Teal `#0D9488` |
| Surfaces | Canvas `#F8FAFC` · Surface `#FFFFFF` · Subtle `#F1F5F9` · Hover `#EFF6FF` · Border `#E2E8F0` · Border strong `#CBD5E1` |
| Text | `#0F172A` · secondary `#475569` · muted `#64748B` · disabled `#94A3B8` |
| Status | Success `#16A34A`/`#DCFCE7` · Warning `#D97706`/`#FEF3C7` · Error `#DC2626`/`#FEE2E2` · Info `#2563EB`/`#DBEAFE` |
| Stage badges | New blue · Qualified violet · Contacted cyan · Proposal amber · Won green · Lost slate |
| Spacing / radius | 8 px grid (4–64) · radius 6 badges, 8 buttons/inputs, 12 cards, 16 modals |
| Elevation | Flat (cards, tables) · Raised (pipeline cards) · Overlay (menus) · Modal |
| Buttons | Primary, Secondary, Ghost, **AI (violet)**, **AI-soft (violet tint, "Re-analyze")**, Destructive, Archive (outline red); sizes 32/36/44; states incl. loading "Saving…" |
| Icons | **Lucide**, 2 px stroke, 16 px controls, 18–20 px nav; never filled, never emoji |
| Feedback | Toasts bottom-right, 5 s (errors persist); tooltips explain icons and AI values; skeletons match content shape |
| Rules from the board | One primary action per view; violet button only starts AI work; destructive actions always confirm; status never relies on colour alone |

## 2.2 Board → route → phase map

| # | Board | Route / component | Phase |
|---|---|---|---|
| 1 | Design system | `tailwind.config`, `components/ui/*` | 1 |
| 2 | App shell (sidebar 240/72 px, org switcher, quick-create, user menu, notifications panel, ⌘K) | `components/layout/*` | 1 (static) → 2 (real user/org) → 9 (notifications) |
| 3 | Login (+ error, disabled, signing-in, redirecting states; "Remember me 30 days"; Forgot password) | `/login` | 2 |
| 4 | Signup (password rules, confirm, terms) | `/signup` | 2 |
| 5 | Public inquiry form (Skyline Realty; sending / sent with reference SR-2026-1293 / error states) | `/f/[orgSlug]` + embed | 3 |
| 6 | Overview dashboard | `/dashboard` | 9 |
| 7 | CRM pipeline (board + list toggle, pipeline selector, filters, "Load N more", undo toast) | `/pipeline` | 4 |
| 8 | Leads table (saved views, filters, chips, column chooser, bulk actions, import/export, pagination) | `/leads` | 3 |
| 9 | Lead details (AI qualification card, tabs, timeline, side panel) | `/leads/[id]` | 3 (core) → 5 (AI card) → 6/7 (tabs) |
| 10 | Unified inbox (3 columns) | `/inbox` | 6 |
| 11 | Conversation details (summary card, approval card, lead side panel) | `/inbox/[id]` | 6 |
| 12 | Calendar (month/week/day/agenda, filters, mini-month, pending/rescheduled lists) | `/calendar` | 7 |
| 13 | Meeting details drawer + create | `/calendar?meeting=id` drawer | 7 |
| 14 | Automations list (stats, tabs, templates) | `/automations` | 8 |
| 15 | Workflow builder (node library, canvas, settings panel, validation) | `/automations/[id]/edit` | 8 |
| 16 | Workflow execution (failed step + retry) | `/automations/runs/[id]` | 8 |
| 17 | AI Agent (7 tabs incl. preview + activity log) | `/ai-agent` | 5 (model/qualification) → 9 (full) |
| 18 | Settings overview (workspace health) | `/settings` | 9 |
| 19 | Organization settings | `/settings/organization` | 2 (basic) → 9 |
| 20 | Team management | `/settings/team` | 2 |
| 21 | Roles & permissions | `/settings/roles` | 2 (read) → 9 (custom roles) |
| 22 | Integrations | `/settings/integrations` | 5/6/7 → 9 |
| 23 | User profile | `/settings/profile` | 2 → 9 |
| 24 | Modals & drawers (add lead + duplicate warning, schedule meeting + conflict, invite, archive confirm, AI preview) | shared | per feature |
| 25 | Empty / loading / error states | shared | every phase |
| 26 | AI drafting & pipeline drag states | shared | 4, 6 |
| 27 | Workflow builder states | shared | 8 |
| 28 | Tablet 768 (dashboard, inbox) | responsive | 11 |
| 29 | Mobile 390 (7 screens) | responsive | 11 |

## 2.3 Features the designs show that the master prompt does not mention

These are not in the master prompt but appear on your boards. I've placed each one in the plan; items marked **(decision)** are in Part 4.

| Feature seen in designs | Board | Plan |
|---|---|---|
| **Custom roles** ("Listing Coordinator", "Create custom role", editable matrix with Allowed / Assigned only / Not allowed) | Roles | (decision) Phase 9 |
| Settings tabs **Notifications** and **Security** (password policy, active sessions, audit log) | Settings, Profile | Phase 9 (sessions/audit) |
| **Workspace health** panel (PostgreSQL, Redis, Celery, Ollama, Mailpit) | Settings | Phase 1 health endpoint → Phase 9 UI |
| Multiple organizations per user, **org switcher**, "Create organization" | Shell | Phase 2 |
| **Notifications** panel (All / Approvals / Failures / Mentions) | Shell | Phase 9 (table created Phase 3) |
| Quick-create menu with keyboard shortcuts (L, M, W, N) and **⌘K command search** | Shell | Phase 11 (⌘K), Phase 3 (quick create) |
| **Seats** "7 seats used of 10", invitation expiry, resend/revoke, deactivate | Team | Phase 2 (seats shown as a fixed placeholder limit) |
| **Leads import (CSV) / export**, saved views (All/My/Unassigned/Needs review/Archived), column chooser, bulk assign/stage/export/archive | Leads | Phase 3 (export, bulk) · Phase 10 (CSV import) |
| Company column on leads | Leads | `company_name` on lead (decision: no separate companies table in v1) |
| **Deal value** in PKR on cards and pipeline totals (PKR 333 Cr) | Pipeline, Dashboard | `leads.deal_value` (defaults to extracted budget) |
| Multiple pipelines ("Residential Sales" selector), board/list toggle | Pipeline | Data model supports many; UI selector Phase 4 |
| **Stage transition rules** ("Can't move Won → New, reopen first"), **Lost reason required**, Undo | AIStates | Phase 4 |
| Next follow-up date on lead | LeadDetail | Phase 3 (`next_follow_up_at`) |
| Message **attachments** (salary-certificate.pdf) | Conversation | Phase 6 (local file storage volume) |
| **Customer replies arrive in inbox** | Inbox, Conversation | (decision) Phase 6 — local inbound path |
| Draft tools: Regenerate, Improve tone, Make shorter, More professional, Withdraw, Write manually | Inbox, AIStates | Phase 6 |
| Approval by role ("Sales Managers and above can approve") | Conversation | Phase 6 + AI Agent approval settings |
| Meeting types (site visit, call, proposal, internal), statuses (confirmed / pending / rescheduled / cancelled), location, **working hours Mon–Sat 9–7, 15-min buffer**, suggested slot, "Export .ics" | Calendar, Meeting, Overlays, Integrations | Phase 7 |
| Workflow **templates** (4), stats, statuses Active/Draft/Paused/Failed, duplicate, **scheduled triggers** (hourly, daily 9:00), **versions** (v7), **Test workflow**, validation issues block activation, approval node with **role + 24 h timeout**, **"if value missing → manual review" fallback**, **round-robin assignment** | Automations, Builder, BuilderStates | Phase 8 |
| Run page: Retry from failed step, attempt 3 of 3, error codes (`EMAIL_PROVIDER_TIMEOUT`), idempotency key shown, admin-only technical details, JSON tab, previous runs | WorkflowRun | Phase 8 |
| AI Agent: 7 tabs (General, Lead Qualification, Lead Scoring, Communication Style, Model Settings, Approval Settings, AI Activity), required-fields list, **"Run preview" on a sample inquiry**, unsaved-changes banner, "changes apply to new AI tasks only" | AIAgent | Phase 5 (core) → Phase 9 (full) |
| Integrations: Ollama test connection + latency, hosted AI provider (later), Mailpit + "Send test email", external SMTP (later), internal calendar, Google "Coming later" | Integrations | Phases 5–7, 9 |
| Profile: avatar upload, time zone, email signature, notification preferences, password change, session sign-out | Profile | Phase 2 (password/session) → Phase 9 |
| Organization: logo upload, website, phone, timezone, date format, **currency PKR with lakh/crore display**, language, **Delete organization (Owner only)** | Organization | Phase 2 (basic) → Phase 9 |
| Public form: reference number, "agent within one business day", consent checkbox, phone shown in error | InquiryForm | Phase 3 |
| Signup: password policy (12+ chars, number, symbol, not email) | Signup | Phase 2 |
| Dashboard: period selector + "vs previous period" deltas, weekly lead performance (12 weeks), lead sources donut, AI activity block, Export, Customize | Dashboard | Phase 9 (Customize deferred) |

---

# PART 3 — HOW YOU GIVE ME THE DESIGNS, AND HOW WE WORK

## 3.1 Designs: nothing to export — already done

Your Claude Design file is in your account, and I can read it directly. Each of the 29 boards is a real HTML file containing the exact colours, spacing, text and states. This is better than screenshots because I get exact values instead of guessing from pixels.

I have already saved a copy of all 29 boards into your project folder:

```
Relay project/design/boards/
  canvas.json            ← page/board map (9 pages, 29 boards)
  Main.dc.html           ← design system
  Shell.dc.html  Login.dc.html  Signup.dc.html  InquiryForm.dc.html
  Dashboard.dc.html  Pipeline.dc.html  Leads.dc.html  LeadDetail.dc.html
  Inbox.dc.html  Conversation.dc.html  Calendar.dc.html  Meeting.dc.html
  Automations.dc.html  Builder.dc.html  WorkflowRun.dc.html  AIAgent.dc.html
  Settings.dc.html  Organization.dc.html  Team.dc.html  Roles.dc.html
  Integrations.dc.html  Profile.dc.html  Overlays.dc.html  States.dc.html
  AIStates.dc.html  BuilderStates.dc.html  Tablet.dc.html  Mobile.dc.html
```

**👤 What you do about designs:**
1. Keep the Claude Design file (don't delete it).
2. If you change a board, tell me which one. At the start of each phase I re-read the boards that phase uses, so changes are picked up.
3. Optional: if you later use a tool that can't read Claude Design (for example Claude Code on your Mac), it can use the copies in `design/boards/` — open any `.dc.html` file in a browser to view it. (They load support scripts from Claude Design, so some may render imperfectly offline; the HTML/CSS values are still readable.)

**How designs become code:** the boards are reference, not code to paste. I rebuild each one as React components with shadcn/ui and Tailwind tokens from Part 2.1, so the result is maintainable and wired to real data. Each phase ends with a side-by-side visual check against its boards.

## 3.2 How we work together

| Step | Who | What happens |
|---|---|---|
| 1 | Me | Write code, tests and docs directly into `Relay project/` on your Mac. |
| 2 | Me | Run what I can in my sandbox: linting, type checks, unit tests that don't need Docker. |
| 3 | 👤 You | Run `make up` (Docker Compose), `make test`, `make e2e` on your Mac and paste the output, or tell me what you see. Docker and Ollama run only on your Mac. |
| 4 | Me | Fix issues; report results honestly; update `docs/IMPLEMENTATION_PROGRESS.md`. |
| 5 | 👤 You | Try the feature in the browser against the "Demo checklist" for that phase; approve the phase. |
| 6 | Me | Explain what was built (master prompt §19's 12 points) and start the next phase. |

**A faster option:** Claude Code (Anthropic's terminal coding tool) running on your Mac can run Docker, tests and Ollama itself, which removes step 3's copy-paste loop. The plan works either way; `design/boards/` and this file make the project self-contained for any tool.

**Git:** I commit at the end of each phase (with your approval) on a branch per phase (`phase-01-foundation`, …), merged into `main` when the phase is approved.

---

# PART 4 — DECISIONS I NEED FROM YOU (before Phase 1)

Each has my recommended default. Reply with the numbers you want changed; silence = defaults.

| # | Decision | Options | Recommended default |
|---|---|---|---|
| D1 | Auth mechanism (master allows token or session) | (a) server-side session in httpOnly cookie, (b) JWT access + refresh | **(a) Sessions**: instantly revocable (deactivate user, sign out device), nothing sensitive in JS, matches Profile "Session · Sign out" board. Access is 12 h idle / 30 days with "Remember me". |
| D2 | Custom roles (on Roles board, not in master prompt) | (a) build now, (b) 4 fixed system roles only, custom later | **(a) in Phase 9**: system roles fixed in code, custom roles stored as permission sets in DB. Phase 2 ships the 4 system roles. |
| D3 | Sales Manager scope ("relevant team leads") | (a) all leads in org, (b) only their team (needs Teams) | **(a)** in v1; teams later. Round-robin "Lahore team" becomes an *assignment group* (a saved list of members) in Phase 8. |
| D4 | Companies | (a) `company_name` text on lead, (b) separate companies table | **(a)**: the designs only show a name. |
| D5 | Customer replies into the inbox (designs show them; master only has outbound Mailpit) | (a) local "simulate customer reply" tool + inquiry-form follow-ups, IMAP adapter later, (b) build IMAP polling now | **(a)**: an admin-only dev endpoint and a small "Customer reply simulator" page create inbound messages exactly as a real email would. Real IMAP adapter added in Phase 10 if you want it (needs a mailbox). |
| D6 | Sentiment model | (a) LLM via Ollama, (b) Hugging Face classifier | **(a)**. Important: PyTorch no longer ships Intel-macOS packages, so a HF classifier would have to run inside Docker (Linux) and adds ~1–2 GB. Only revisit if testing shows the LLM is inaccurate. |
| D7 | Pipeline stages | Master list (New, Qualified, Contacted, Proposal, Won, Lost) | **Keep**, editable per pipeline by Admins; Won/Lost are fixed terminal types. |
| D8 | Who can approve AI emails | (a) Sales Manager and above (as on Conversation board), (b) anyone with access | **(a)** default, configurable in AI Agent → Approval Settings. Agents can submit drafts; managers approve. |
| D9 | Stage moves allowed for Sales Agent | (a) own leads, any non-terminal move; Won/Lost need reason, (b) restricted | **(a)** |
| D10 | Sample business | Skyline Realty (Lahore/Islamabad), PKR | **Keep** (matches all boards and master §17). A second org "Brightline Marketing" is seeded to prove isolation. |
| D11 | Hosted demo (master: optional, later) | include Phase 12 or skip | **Include as optional Phase 12**, after the local Definition of Done passes. |
| D12 | Lead "won" value | `deal_value` (editable, defaults to extracted budget) | **Keep** |

---

# PART 5 — THE PHASED PLAN

**Phase overview**

| Phase | Name | Master milestone | Main boards | Est. effort* |
|---|---|---|---|---|
| 0 | Your machine setup & decisions | §19 step 1 | — | 1–2 days (you) |
| 1 | Foundation, design system, app shell | M1 | Main, Shell | 1–1.5 weeks |
| 2 | Auth, organizations, roles, team | M2 | Login, Signup, Team, Roles (read), Profile (basic), Organization (basic) | 1.5 weeks |
| 3 | Lead capture, dedupe, leads management | M3 | InquiryForm, Leads, LeadDetail (core), Overlays (add lead) | 2 weeks |
| 4 | CRM pipeline | M4 | Pipeline, AIStates (drag) | 1 week |
| 5 | Background jobs + AI qualification | M5 | LeadDetail (AI card), AIAgent (core tabs), Integrations (Ollama) | 2 weeks |
| 6 | Unified inbox, AI drafting, approval, Mailpit | M6 | Inbox, Conversation, AIStates (drafting) | 2 weeks |
| 7 | Calendar & meetings | M7 | Calendar, Meeting, Overlays (schedule) | 1.5 weeks |
| 8 | Workflow engine & builder | M8 | Automations, Builder, WorkflowRun, BuilderStates | 3 weeks |
| 9 | AI Agent full config, dashboard, settings completion, notifications | M9 | AIAgent, Dashboard, Settings, Roles (custom), Integrations, Profile, Organization | 2 weeks |
| 10 | Remaining features (CSV import, summaries/sentiment polish, IMAP optional) | M9/M10 | Leads (import) | 1 week |
| 11 | Quality, security, responsive, docs, demo | M10 | Tablet, Mobile, States | 2 weeks |
| 12 | Optional hosted demo | §4 | — | 3–5 days |

\*Part-time estimates with an AI coding assistant; a guide, not a deadline.

Every phase uses the same structure: **Goal · Boards · Backend · Database · API · Frontend · Tests · Docs · Concepts taught · 👤 YOU · Exit criteria (demo checklist).**

---

## PHASE 0 — Your machine setup & decisions (👤 mostly you)

**Goal:** a Mac ready to run Relay, and answers to Part 4.

**👤 YOU — step by step**

1. **Check your Mac model:** Apple menu → About This Mac. Tell me: model (15-inch or 16-inch 2019) and macOS version. Update macOS to the newest version your Mac supports.
2. **Free disk space:** at least **40 GB free** (60 GB comfortable). Docker images ~10–15 GB, AI models ~2–7 GB, dependencies ~3 GB.
3. **Install Docker Desktop for Mac — Intel chip** from docker.com (free for personal use). Open it once. Settings → Resources: **Memory 5 GB, CPUs 4, Disk 64 GB**.
4. **Install Ollama for macOS** from ollama.com (needs macOS 14+). Then in Terminal:
   ```bash
   ollama pull llama3.2:3b      # ~2.0 GB, main candidate
   ollama pull qwen3:4b         # ~2.5 GB, second candidate
   ollama pull llama3.2:1b      # ~1.3 GB, fast model for development
   ollama list
   ```
   (Models are downloaded once; after that AI works offline.)
5. **Install Node.js 22 LTS** using the official macOS installer from nodejs.org (avoid Homebrew: it is dropping Intel Mac support in 2027).
6. **Install uv** (Python manager): `curl -LsSf https://astral.sh/uv/install.sh | sh`
7. **Git:** run `git --version` (macOS offers to install Command Line Tools if missing). Set `git config --global user.name` and `user.email`.
8. **GitHub:** create a free account if needed, and an empty **public** repository named `relay` (public = unlimited free CI minutes).
9. **Run the environment check** I'll put at `scripts/check_env.sh` in Phase 1 (or right now these commands) and paste the output:
   ```bash
   sw_vers; uname -m; sysctl -n machdep.cpu.brand_string
   docker --version; docker compose version
   node --version; npm --version; uv --version; git --version
   ollama --version; ollama list
   df -h ~
   ```
10. **Answer Part 4 decisions** (D1–D12).

**Exit criteria:** all tools installed and reported; decisions answered.

---

## PHASE 1 — Foundation, design system & app shell (Master M1)

**Goal:** frontend, backend, database, Redis, Mailpit all start with one command and talk to each other; design tokens and app shell match the boards.

**Boards:** Main, Shell (static, not yet connected to real user data).

**Repository layout created**
```
relay/
├─ frontend/                  # Next.js (App Router) + TypeScript
├─ backend/                   # FastAPI app (structure in Part 6.1)
├─ design/boards/             # your 29 boards (reference)
├─ docs/                      # 9 required docs (stubs now, filled per phase)
├─ scripts/check_env.sh, seed.sh, reset_db.sh
├─ docker-compose.yml         # postgres, redis, mailpit, backend, worker, beat (frontend runs natively)
├─ Makefile                   # make up / down / logs / migrate / seed / test / lint / e2e
├─ .env.example               # every variable documented, no secrets
├─ .github/workflows/ci.yml   # lint + type check + tests
└─ README.md
```

**Backend**
- FastAPI app factory, `core/config.py` (Pydantic Settings from env), `core/database.py` (SQLAlchemy 2.0 engine + session per request), structured JSON logging with request IDs.
- `GET /api/v1/health` (liveness) and `GET /api/v1/health/dependencies` (PostgreSQL, Redis, Celery worker ping, Ollama reachability, Mailpit SMTP) — feeds the "Workspace health" board later.
- Global error handler returning the standard error shape (Part 6.4).
- Alembic configured; first migration creates `alembic_version` only.
- Celery app skeleton + one `ping` task to prove the worker runs.
- Tooling: Ruff, mypy, Bandit, pytest config.

**Docker Compose services:** `postgres:16`, `redis:7`, `axllent/mailpit` (SMTP 1025, UI 8025), `backend` (uvicorn, hot reload), `worker` (Celery), `beat` (Celery Beat). Ollama runs natively on macOS; containers reach it at `http://host.docker.internal:11434`. Next.js runs natively (`npm run dev`) for fast reload.

**Frontend**
- Next.js + TS + Tailwind + shadcn/ui; Inter via `next/font`; Lucide icons.
- **Tailwind theme from Part 2.1** (colours, radii, shadows, type scale) and shadcn components restyled: Button (primary, secondary, ghost, ai, ai-soft, destructive, archive; sm/md/lg; loading), Input, Select, Textarea, Checkbox, Switch, Badge (stage/priority/status/AI/score), Avatar + stack, Tabs, Toast (sonner), Tooltip, Dropdown, Dialog, Sheet (drawer), Skeleton, Table.
- `/dev/design-system` page reproducing the Main board for visual comparison.
- App shell: navy sidebar expanded 240 / collapsed 72 px, header with breadcrumb, search box, New menu, user avatar; responsive behaviour stubbed.
- Next.js rewrites `/api/*` → `http://localhost:8000/api/*` (same-origin cookies later).
- `services/api.ts` fetch wrapper + TanStack Query provider; a home page calling `/api/v1/health/dependencies` and showing the five service statuses (proves FE↔BE↔DB).
- `openapi-typescript` script: `npm run gen:api` generates `src/types/api.ts` from FastAPI's OpenAPI.

**Tests:** backend `test_health.py`; frontend Vitest for Button variants; CI runs both.

**Docs:** README (setup), ARCHITECTURE (overview + diagram), IMPLEMENTATION_PROGRESS created.

**Concepts taught (in docs + phase report):** frontend vs backend, HTTP, request/response, REST, Docker containers, environment variables, what a migration is.

**👤 YOU**
- Run `make up`, open http://localhost:3000 and http://localhost:8025 (Mailpit), paste `make test` output.
- Compare `/dev/design-system` and the shell with the Main/Shell boards; note any visual differences.
- Approve Phase 1.

**Exit criteria:** one command starts everything; health page shows green for PostgreSQL, Redis, worker, Mailpit (Ollama green if running); CI green; design tokens match the board.

---

## PHASE 2 — Authentication, organizations, roles & team (Master M2)

**Goal:** secure signup/login/logout, multi-organization membership, central permissions, invites, and proven tenant isolation.

**Boards:** Login (+ states), Signup, Shell (real user/org, org switcher), Team, Overlays (invite member), Roles (read-only matrix), Profile (password + session), Organization (basic fields).

**Database (migration 0002)**
`organizations` (name, slug, industry, timezone, currency, date_format, language, website, phone, description, logo_path, seat_limit placeholder) · `users` (email unique, password_hash, full_name, avatar_path, timezone, is_active, email_verified_at, last_login_at) · `roles` (system roles seeded: owner, admin, sales_manager, sales_agent; `organization_id` NULL for system roles) · `organization_memberships` (user, org, role, status active/deactivated, joined_at; unique user+org) · `invitations` (email, role, token_hash, invited_by, expires_at 7 days, accepted_at, revoked_at) · `sessions` (token_hash, user, active_org, user_agent, ip, created/last_seen/expires) · `password_reset_tokens` · `audit_logs` (org, actor, action, entity, entity_id, metadata, ip).

**Backend**
- Argon2 hashing (`argon2-cffi` via `pwdlib`); password policy from Signup board (≥12 chars, number, symbol, not email).
- Sessions: random 256-bit token → cookie `relay_session` (HttpOnly, Secure in prod, SameSite=Lax); only the SHA-256 hash stored. Sliding expiry. CSRF: double-submit token header for state-changing requests.
- Signup creates user + organization + Owner membership + default pipeline + default AI config (one transaction).
- `core/permissions.py`: single permission registry, e.g. `leads.view_all`, `leads.view_assigned`, `leads.create`, `leads.edit_all`, `leads.edit_assigned`, `leads.archive`, `leads.assign`, `pipeline.move_stage`, `conversations.view_all`, `conversations.view_assigned`, `drafts.generate`, `drafts.approve`, `meetings.manage_all`, `meetings.manage_assigned`, `workflows.manage`, `workflows.retry`, `ai_agent.configure`, `team.manage`, `roles.manage`, `integrations.manage`, `org.settings`, `org.delete`, `audit.view`. Role → permission map defined once (Part 6.3).
- Dependencies: `get_current_user`, `get_current_membership` (active org from session), `require(permission)`, and `scoped(query)` helper that always adds `organization_id`.
- **Row-Level Security** enabled on tenant tables with policy `organization_id = current_setting('app.current_org')::uuid`, set with `SET LOCAL` per transaction (defence in depth).
- Login rate limit (Redis counter): 5 failures / 15 min per email+IP; generic error message ("That email and password don't match").
- Invitations: create, resend, revoke, accept (sets password if new user); emails go to Mailpit. Seat limit shown, not billed.
- Member management: change role (Owner can't be demoted except by ownership transfer), deactivate/reactivate (kills sessions).
- Org switcher: `POST /auth/switch-organization`; "Create organization".
- Forgot password → token email in Mailpit → reset.

**API:** `POST /auth/signup`, `/auth/login`, `/auth/logout`, `GET /auth/me`, `POST /auth/switch-organization`, `POST /auth/password/forgot`, `/auth/password/reset`, `POST /auth/password/change`, `GET /auth/sessions`, `DELETE /auth/sessions/{id}`, `GET/PATCH /organizations/current`, `GET /team/members`, `PATCH /team/members/{id}`, `POST /team/invitations`, `POST /team/invitations/{id}/resend`, `DELETE /team/invitations/{id}`, `POST /invitations/accept`, `GET /roles` (matrix).

**Frontend:** Login and Signup exactly as boards (all states); `middleware.ts` redirects unauthenticated users; `useCurrentUser` hook; shell shows real name/org/role; org switcher; Team page with filters, invite modal, resend/revoke, deactivate; Roles page read-only matrix generated from `/roles`; Profile password change + current session sign-out; Organization basic form.

**Tests (Pytest):** signup creates owner+org; login success/failure; lockout; session expiry; logout invalidates; CSRF required; each role's allowed/denied endpoints; **cross-tenant test suite** (Org A user requesting Org B resources by ID gets 404) and RLS test with direct SQL; invite lifecycle. Vitest: login/signup form validation.

**Docs:** SECURITY.md (authN, authZ, sessions, CSRF, RLS, password policy), DATABASE.md (auth tables).

**Concepts:** authentication vs authorization, hashing, cookies/sessions, RBAC, multi-tenancy, primary/foreign keys, one-to-many vs many-to-many (users ↔ organizations through memberships).

**👤 YOU:** sign up, invite a second user (open the invite in Mailpit), log in as them in a private window, confirm the agent can't open Team settings; create a second org and confirm data doesn't cross. Approve.

**Exit criteria:** all auth flows work; permission tests and cross-tenant tests pass.

---

## PHASE 3 — Lead capture, deduplication & leads management (Master M3)

**Goal:** public inquiries become leads with safe deduplication; full leads list and detail.

**Boards:** InquiryForm (all states), Leads (views, filters, chips, columns, bulk actions, pagination, export), LeadDetail (everything except AI card), Overlays (Add lead drawer with duplicate warning, archive confirmation), States (empty/loading/error for leads).

**Database (migration 0003)**
`pipelines`, `pipeline_stages` (name, position, type open/won/lost, colour) · `leads` (org, pipeline, stage, owner_membership, first/last name, email, **email_normalized**, phone, **phone_e164**, company_name, source, location, budget_amount, budget_currency, requirements, deal_value, priority, score, qualification_status none/pending/processing/completed/needs_review/failed, next_follow_up_at, lost_reason, archived_at, last_activity_at) · `inquiries` (lead, source, raw payload JSONB, message, submitted fields, idempotency_key, ip_hash, user_agent, reference_code e.g. SR-2026-1293, matched_by email/phone/none, created_at) — **never updated, never deleted** · `activities` (lead, actor type user/system/ai, actor, type, summary, metadata JSONB) · `notes` · `events` (outbox: type, payload, org, dispatched_at) · `notifications` (created now, UI in Phase 9) · `public_forms` (org, slug, allowed_domains, fields config, consent text).
Indexes: partial unique `(organization_id, email_normalized) WHERE deleted_at IS NULL`, `(organization_id, phone_e164)` index, search indexes (pg_trgm on name/email/company).

**Deduplication service (`services/deduplication_service.py`) — policy in Part 6.7**
- Normalize email (trim, lowercase) and phone (`phonenumbers` library, default region PK → E.164).
- Within one transaction: `pg_advisory_xact_lock(hash(org, email_normalized or phone_e164))` serializes concurrent submissions from the same person; then match email → phone → none; attach inquiry or create lead; on unique-constraint race, retry once and attach.
- Conflict case (email matches lead A, phone matches lead B): attach to A, activity "possible duplicate of B", notification to managers.
- Idempotency: the form sends a client-generated `submission_id`; a repeated submit returns the original reference (double-click safe).
- Writes activity ("Lead created from Website inquiry" or "Second inquiry attached — matched by email, no duplicate created") and event `lead.created` / `inquiry.received`.

**Public endpoint:** `POST /api/v1/public/inquiries` (+ `GET /api/v1/public/forms/{slug}` for branding). Honeypot field, rate limit (10/min/IP and 50/hour/form), CORS limited to form's allowed domains, payload size limit, server validation. Returns reference code. Embeddable via iframe snippet shown in Settings later; hosted page `/f/[orgSlug]`.

**Leads API:** `GET /leads` (search, filters stage/priority/source/owner/created range/needs review/archived, sort, cursor+page pagination, saved views My/Unassigned/Needs review), `POST /leads` (runs dedupe too; returns duplicate warning for the drawer), `GET /leads/{id}`, `PATCH /leads/{id}`, `DELETE /leads/{id}` (archive = soft; hard delete Owner/Admin only with confirmation), `POST /leads/bulk` (assign, change stage, archive), `GET /leads/export.csv`, `GET /leads/{id}/activities`, `GET /leads/{id}/inquiries`, `POST/GET/PATCH/DELETE /leads/{id}/notes`, `POST /leads/{id}/assign`, `GET /leads/duplicate-check?email=&phone=`.

**Frontend:** Public form with sending/sent/error states and preserved answers on error; Leads table (shadcn DataTable: views tabs with counts, filter popovers, active chips, column chooser, row selection + bulk bar, pagination with rows-per-page); Add/Edit lead drawer with live duplicate warning; Lead Details (header badges, summary card, tabs Overview/Activity/Conversations/Inquiries/Meetings/Notes with real data where available and proper empty states for features not built yet — no fake data, no dead buttons: buttons for future phases are hidden, not shown disabled-forever); archive confirmation; Quick-create "New Lead".

**Tests:** normalization cases; email match, phone match, both, conflict, none; **concurrent submissions test** (10 parallel requests same email → 1 lead, 10 inquiries); idempotent resubmit; inquiry preservation (never overwritten); rate limit; permissions (agent sees assigned only); list filters/sort/pagination; CSV export scoping. Vitest: form validation, table filters.

**Docs:** DATABASE.md (CRM tables, constraints, dedupe policy), API.md (leads + public).

**Concepts:** transactions, unique constraints, race conditions, normalization, pagination, the outbox/event idea.

**👤 YOU:** submit the Lahore inquiry twice from the public form; confirm one lead with two inquiries and the timeline entry; try the leads filters and bulk actions. Approve.

**Exit criteria:** §17 Parts 1–2 work end to end.

---

## PHASE 4 — CRM pipeline (Master M4)

**Goal:** drag-and-drop pipeline with server-side validation and activity logging.

**Boards:** Pipeline (board, list toggle, pipeline selector, owner/date filters, sort, totals in PKR, Load more, undo toast), AIStates (default/hover/dragging/drop target/success/invalid move/Lost-reason dialog).

**Backend**
- Stage transition rules (`services/pipeline_service.py`): any open → open; open → Won/Lost; Lost requires `lost_reason`; Won/Lost → open only through `POST /leads/{id}/reopen` (permission-checked). Destination must belong to the lead's pipeline. Optimistic concurrency via `version` column (stale drag → 409, UI refreshes).
- `PATCH /api/v1/leads/{id}/stage` implements the master's 7 steps exactly, writes activity `stage_changed`, emits event `lead.stage_changed`, optional "also cancel upcoming meeting" when Lost.
- `GET /api/v1/pipeline?pipeline_id=&owner=&from=&priority=` returns columns with counts, value totals and the first N cards (+ cursor per column for "Load more").
- Card ordering by `position` (fractional index) for manual ordering within a column.
- Pipelines CRUD for Admins (stage rename/reorder/add; can't delete a stage with leads without moving them).

**Frontend:** dnd-kit `DndContext` with sortable columns; optimistic move with rollback on error; invalid drops show the "Can't move Won → New" toast and snap back; Lost dialog with reason; Undo (calls API to move back); List view uses the Leads table component filtered by pipeline.

**Tests:** valid/invalid transitions; Lost without reason → 422; agent moving unassigned lead → 403; cross-org lead ID → 404; activity recorded; concurrency 409. Vitest: drag interactions (dnd-kit test utils), rollback on API error.

**Concepts:** optimistic updates, server as source of truth, why frontend validation isn't enough.

**👤 YOU:** drag cards between all stages; try an invalid move; mark one Lost with a reason; check the lead timeline. Approve.

**Exit criteria:** §17 Part 4 stage movement works and is logged.

---

## PHASE 5 — Background jobs & AI lead qualification (Master M5)

**Goal:** new leads are qualified asynchronously by the local model; Python computes the score; failures are visible and recoverable.

**Boards:** LeadDetail (AI qualification card: score, field confidences, summary, missing info, suggested next action, Re-analyze, "How is this scored?"), Leads/Pipeline ("Analyzing" badge), AIAgent tabs General / Lead Qualification / Lead Scoring / Model Settings (core), Integrations (Ollama card with Test connection), States (AI service unavailable banner).

**Step 5a — Model selection (master §6.2), done first**
- `backend/scripts/benchmark_models.py`: 20 labelled sample inquiries (real estate, agency, services; English + Roman Urdu phrases like "2 crore", "50 lakh"; vague and adversarial ones), run against each candidate with the real qualification schema.
- Measures: JSON-valid rate (with `format` schema), field accuracy vs labels, p50/p95 latency, RAM, and stability across 3 runs.
- Candidates: `llama3.2:3b`, `qwen3:4b` (thinking off), `phi4-mini`; `llama3.2:1b` as dev fallback.
- **👤 YOU** run it on your Mac (`make benchmark-ai`) and paste the report; we pick the model together; results go into AI_INTEGRATION.md (with limitations).

**Database (migration 0005):** `ai_agent_configs` (org unique; agent_name, business_name, business_description, industry, default_language, business_services[], system_prompt, qualification_instructions, required_fields[], priority_rules JSONB, scoring_weights JSONB, confidence_threshold, tone, email_instructions, missing_info_rules, provider, model, temperature, timeout_s, approval_requirements JSONB, version, updated_at) · `ai_tasks` (org, type qualification/draft/summary/sentiment/next_action, entity, status queued/running/succeeded/failed/needs_review, attempts, model, prompt_version, input_hash, raw_output (truncated), parsed_output JSONB, error_code, error_message (sanitized), duration_ms, celery_task_id) · `lead_qualifications` (lead, ai_task, extracted fields JSONB, field_confidences, confidence, computed score, score_breakdown JSONB, priority, summary, missing_info[], next_action, status, created_at — history kept).

**Backend AI module (`app/ai/`, exactly as master §6.4)**
- `client.py`: `AIProvider` protocol (`generate_structured(prompt, schema, model, timeout)`); `OllamaProvider` via `httpx` with `format=<JSON schema>`, `keep_alive`, timeouts (connect 5 s, read 90 s configurable), errors mapped to `AIUnavailable`, `AIModelMissing`, `AITimeout`, `AIInvalidOutput`; `RuleBasedProvider` fallback for tests/demo.
- `prompts.py`: versioned templates (`qualification@v1`…); customer text wrapped in clearly delimited `<customer_message>` blocks with instructions to treat it as data (prompt-injection defence); org instructions inserted as plain text, length-limited, never executable.
- `schemas.py`: `QualificationExtraction` (intent enum buy/sell/rent/invest/service/unknown, budget_amount, currency, location, property_type, requirements, timeline_text, timeline_months, urgency, missing_info[], key_details[], summary, per-field confidence, overall confidence).
- `qualification.py`: orchestrates load config → prompt → call → validate → business checks → scoring → save.
- `scoring.py`: **deterministic, documented formula** (Part 6.6), weights from `ai_agent_configs`, returns score + per-factor breakdown (shown in "How is this scored?").
- Low confidence (< threshold, default 0.70) or missing required fields → `qualification_status = needs_review` + activity + notification; lead still shows extracted data marked "Needs review".
- Celery: queue `ai` with concurrency 1; task `qualify_lead(lead_id, org_id)` with retries (3, exponential backoff) for `AIUnavailable/AITimeout`; invalid output → one corrective retry, then `needs_review`; all states persisted in `ai_tasks`.
- Trigger: event dispatcher (Celery Beat every 5 s + immediate enqueue after commit) turns `lead.created` into `qualify_lead`. Worker sets tenant context first.
- Optional Python rule: auto-move New → Qualified when score ≥ threshold and confidence OK (configurable; off by default, workflows can do it).
- Preview: `POST /ai/qualification/preview` runs one sample synchronously-with-timeout for the AI Agent "Run preview" (Admins only, rate-limited).

**API:** `GET /leads/{id}/qualification` (latest + history), `POST /leads/{id}/qualify` (Re-analyze), `GET /ai/tasks?entity=` , `GET/PATCH /ai-agent/config` (core fields), `POST /ai/qualification/preview`, `GET /integrations/ai/status` (`POST .../test`).

**Frontend:** AI card in all states (processing, completed, needs review, failed with retry, unavailable); TanStack Query polling while `processing`; Analyzing badges; AI Agent tabs (General, Lead Qualification with required fields + threshold + preview, Lead Scoring weights summing to 100% with live summary, Model Settings); Ollama integration card with Test connection and latency.

**Tests:** schema validation of good/bad outputs (fixtures); scoring formula unit tests incl. weights and edge cases; budget parsing ("2 crore" → 20,000,000; "50 lakh" → 5,000,000); timeout → retry → failed task recorded; model missing → clear error; low confidence → needs_review; prompt-injection fixture doesn't change permissions or score rules; tenant context in worker; **no network to Ollama in CI** (provider mocked); one optional "live Ollama" test marked `@pytest.mark.ollama` you run locally.

**Docs:** AI_INTEGRATION.md (Ollama setup, model results, prompt design, schemas, scoring formula, error handling, limitations).

**Concepts:** synchronous vs asynchronous, Redis, Celery, workers, LLM, pretrained model, Ollama, prompt engineering, structured outputs, Pydantic validation, AI confidence & limits, retry policy.

**👤 YOU:** run the benchmark; submit the Lahore inquiry and watch the card go Analyzing → scored; stop Ollama (`quit` from menu bar) and submit another to see the "AI unavailable" behaviour and automatic recovery. Approve.

**Exit criteria:** §17 Part 3 works; failures handled per §6.11.

---

## PHASE 6 — Unified inbox, AI drafting, approval & Mailpit (Master M6)

**Goal:** conversations with real messages, AI drafts that require approval, idempotent sending through Mailpit, summaries and sentiment.

**Boards:** Inbox (3 columns, filters All/Unread/Assigned to me/Needs response/Archived, search), Conversation (summary card, internal notes, approval card, lead side panel, activity), AIStates (generating with Cancel, failed with Write manually, waiting for approval, Withdraw, sending, sent), Overlays (AI reply preview with Regenerate / Improve tone / Make shorter / More professional), Integrations (Mailpit card, Send test email).

**Database (migration 0006):** `conversations` (org, lead, subject, channel email/form/manual, status open/closed/archived, assignee, last_message_at, unread_count, needs_response, sentiment_latest, summary JSONB, summary_updated_at) · `messages` (conversation, direction inbound/outbound/internal_note, author, from/to, subject, body_text, body_html, sentiment, email_message_id unique, in_reply_to, delivery_status, sent_at) · `attachments` (message, filename, content_type, size, storage_path; local Docker volume; type/size limits) · `email_drafts` (conversation, lead, ai_task, version, subject, body, status generating/draft/submitted/approved/rejected/withdrawn/sending/sent/failed, created_by, edited, instructions) · `approvals` (draft, requested_by, decided_by, decision, comment, decided_at, workflow_step_run nullable) · `outbound_emails` (org, draft, **idempotency_key unique**, message_id, status queued/sending/sent/failed, attempts, last_error, provider) · `integrations` (org, type ai/email/calendar, provider, config JSONB non-secret, encrypted_secrets, status, last_checked_at).

**Backend**
- Every inquiry creates/extends a conversation (form message = inbound message).
- Inbound path (decision D5): `POST /dev/inbound-email` (Admin, dev mode only) + "Customer reply simulator" page; threads by `In-Reply-To`/subject; triggers sentiment (optional per config) and `message.received` event.
- `email_drafting.py`: context = latest messages (trimmed), lead + qualification, org description, tone, salesperson instructions, signature; output schema `{subject, body, tone_used, assumptions[], needs_info[]}`; refinement actions (shorter, more professional, improve tone) reuse the same task with an instruction.
- Draft lifecycle enforced server-side: generate → (edit) → submit for approval → approve/reject (permission `drafts.approve`, configurable role rule) → send. **No path sends without an `approved` approval** (unless the org explicitly disables approval for a role in Approval Settings, which master allows as "by default").
- Email adapter: `integrations/email/base.py` (`EmailSender.send(message, idempotency_key)`), `smtp.py` (Mailpit locally; any SMTP later). Send task: create `outbound_emails` row with unique idempotency key → mark `sending` → SMTP send with deterministic `Message-ID` → `sent`; retry only if not `sent`; ambiguous failures flagged, never blindly resent.
- `summarization.py` (on click or when > N messages), `sentiment.py` (LLM, label + confidence), `next_action` suggestions (Phase 9 surfaces them more widely).
- Notifications: "Draft ready for approval", "Email sent", failures.

**API:** `GET /conversations` (filters, search), `GET /conversations/{id}`, `PATCH /conversations/{id}` (assign, close, archive), `GET /conversations/{id}/messages`, `POST /conversations/{id}/messages` (manual reply → still goes through approval rules if configured; internal notes), `POST /conversations/{id}/drafts` (generate), `POST /drafts/{id}/refine`, `PATCH /drafts/{id}` (edit), `POST /drafts/{id}/submit`, `POST /drafts/{id}/approve`, `POST /drafts/{id}/reject`, `POST /drafts/{id}/withdraw`, `POST /conversations/{id}/summarize`, `GET /attachments/{id}`, `POST /integrations/email/test`.

**Frontend:** inbox list with unread styling, filters, search; conversation view; composer with Reply / Internal note tabs; Generate Reply (violet) with live generating state and Cancel; draft editor; approval card for approvers; summary card with Refresh; lead side panel; sentiment badges; toasts.

**Tests:** **approval required — attempt to send unapproved draft → 403/409**; role rules; idempotency (send task run twice → one email in Mailpit, verified via Mailpit API in an integration test); failure + retry; summary/sentiment schema validation; inbound threading; attachment limits; tenant isolation for conversations.

**Docs:** ARCHITECTURE (adapter pattern), API (inbox), AI_INTEGRATION (drafting, summary, sentiment).

**Concepts:** adapter pattern, idempotency, human-in-the-loop, why AI never sends directly.

**👤 YOU:** generate, edit, submit and approve a reply to Ahmed Khan; see it arrive in Mailpit at http://localhost:8025; simulate his reply; summarize the conversation. Approve.

**Exit criteria:** §17 Part 5 works; no email can leave without approval.

---

## PHASE 7 — Calendar & meetings (Master M7)

**Goal:** internal calendar with availability, conflict prevention at database level, reminders, ICS.

**Boards:** Calendar (Month/Week/Day/Agenda, salesperson + type filters, mini-month, today list, pending confirmation, recently rescheduled, Export .ics), Meeting drawer (details, reminders, notes, history, Cancel/Reschedule/Edit/Open lead), Overlays (Schedule meeting with availability strip, conflict message, suggested slot), Integrations (internal calendar: working hours, buffer, Google "Coming later").

**Database (migration 0007):** `availability_rules` (membership, weekday, start, end; org defaults Mon–Sat 9:00–19:00) · `availability_exceptions` (days off) · `meetings` (org, lead nullable for internal, host_membership, title, description, type site_visit/call/proposal/internal, location, starts_at, ends_at, timezone, status pending/confirmed/rescheduled/cancelled/completed, **`EXCLUDE USING gist (host_membership_id WITH =, tstzrange(starts_at - buffer, ends_at + buffer) WITH &&) WHERE status <> 'cancelled'`** — PostgreSQL itself refuses double bookings, even under concurrent requests) · `meeting_attendees` · `meeting_reminders` (meeting, channel email/in_app, recipient, send_at, sent_at, status) · `meeting_history`.

**Backend:** `calendar_service.py`: validate (end > start, within working hours unless overridden by manager, not in the past), compute availability (rules − exceptions − meetings − buffer), suggest nearest free slot, create/reschedule/cancel, record activity on lead, emit `meeting.scheduled`, create reminders (24 h email to customer, 30 min in-app to host, from org settings), confirmation email via approval-free system template (customer-facing system emails like confirmations are allowed without AI approval because they're not AI-generated; configurable). Celery Beat every minute sends due reminders idempotently. ICS: `GET /meetings/{id}.ics`, `GET /calendar/export.ics?from&to` using `icalendar`; import `.ics` (optional) creates internal meetings with conflict check. Google adapter interface stub only (`integrations/calendar/base.py`, `internal.py`), status "Coming later".

**API:** `GET /calendar/availability?member=&date=`, `GET /meetings?from&to&member&type&status`, `POST /meetings`, `GET /meetings/{id}`, `PATCH /meetings/{id}` (reschedule/edit/confirm), `DELETE /meetings/{id}` (cancel with reason), `GET /meetings/{id}.ics`, `GET /calendar/export.ics`, `POST /calendar/import`, `GET/PATCH /calendar/settings`.

**Frontend:** calendar views (custom grid with date-fns, matching the board; no heavy calendar library needed), meeting drawer, schedule modal with live availability strip and conflict message, "Use 3:00 PM instead", Lead → Schedule action, Meetings tab on lead, dashboard upcoming meetings data ready.

**Tests:** conflict prevention incl. **concurrent booking test** (exclusion constraint), buffer, working hours, reschedule conflicts, cancel frees slot, reminders sent once, timezone correctness (Asia/Karachi), ICS validity, permissions.

**Concepts:** database constraints vs application checks, time zones, scheduled jobs (Celery Beat).

**👤 YOU:** schedule a site visit for Ahmed Khan; try a conflicting time; reschedule; export .ics and open it in macOS Calendar; check the reminder email in Mailpit. Approve.

**Exit criteria:** §17 Part 6 works; conflicts impossible.

---

## PHASE 8 — Workflow automation engine & builder (Master M8)

**Goal:** visual builder saving validated JSON workflows; backend engine executing them via Celery with history, approvals, retries, idempotency and a deliberately failing demo.

**Boards:** Automations (stats, tabs All/Active/Drafts/Paused/Failed, table, row actions Edit/Deactivate/Duplicate/View runs/Delete, templates), Builder (node library groups, canvas, Yes/No branches, settings panel with Input/output and Test tabs, validation issues, save/test/active toggle, versions), WorkflowRun (failed run, step timeline, JSON tab, error explanation, attempts, idempotency key, admin technical details, Retry from failed step, Cancel run, previous runs), BuilderStates (empty canvas, selected, dragging, invalid connection, node validation error, test running, saving/saved/unsaved/testing/active/inactive/validation blocks activation).

**Database (migration 0008):** `workflows` (org, name, description, status draft/active/paused, trigger_type, current_version_id, created_by, stats cache) · `workflow_versions` (workflow, version number, definition JSONB {nodes, edges}, validated_at, published_by) · `workflow_runs` (org, workflow, version, trigger_event_id, subject entity, status pending/running/waiting_for_approval/completed/failed/cancelled, started/finished, error_summary, is_test) · `workflow_step_runs` (run, node_id, node_type, status pending/running/completed/failed/skipped/waiting/cancelled, attempt, max_attempts, input JSONB, output JSONB, error_code, error_message, technical_details (admin only), idempotency_key unique, started/finished, next_retry_at) · `assignment_groups` (round-robin lists) · `workflow_templates` (seeded) · `scheduled_triggers`.

**Engine (`app/workflows/`, exactly the master's modules)**
- `registry.py`: decorators register triggers, conditions, actions with a Pydantic config schema each (the builder's settings panel is generated from these schemas via `GET /workflows/node-types`).
- `triggers.py`: New Lead Created, New Inquiry Received, New Message Received, Meeting Scheduled, Lead Stage Changed, Lead Priority Changed, Scheduled (cron-like: hourly/daily at time).
- `conditions.py`: Lead Score, Priority, Budget, Stage, Intent, Required Field Present; operators =, ≠, >, ≥, <, ≤, in, contains; AND/OR groups; **missing value → fallback branch (manual review)**. Pure Python, no `eval`.
- `actions/`: `qualify_lead.py`, `analyze_sentiment.py`, `summarize_conversation.py`, `create_draft.py`, `extract_customer_info.py`, `assign_lead.py` (specific user or round-robin group), `send_email.py` (only sends an **approved** draft; idempotent), `create_meeting.py`, `notify_member.py`, `add_note.py`, `update_stage.py`, `human_approval.py` (creates approval request, run → `waiting_for_approval`, resumes on approve; reject → branch/fail; timeout after N hours → escalation), `demo_fail.py` (see below).
- `engine.py`: validates graph on save (one trigger, no cycles, all nodes reachable, configs valid, branch handles connected, trigger can't follow action) — errors block activation (as BuilderStates board). Execution: dispatcher matches events to active workflows → creates run (pins version) → enqueues first step; each step is a Celery task `execute_step(step_run_id)` that locks the row (`FOR UPDATE SKIP LOCKED`), checks idempotency, runs the action, stores output, computes next node(s), enqueues them. Per-step retry policy (default 3 attempts, backoff 30 s / 2 min / 10 min) only for retryable error codes; permanent errors fail immediately. Max 50 steps per run (loop guard). Cancel stops pending steps.
- **Retry from failed step:** `POST /workflow-runs/{id}/retry` resets only the failed step (attempt counter continues in history), steps already completed are not re-run, idempotency keys guarantee the email isn't sent twice.
- **Deliberate failure demo:** the seeded "New Lead Qualification" workflow's Send Approved Email step uses the email adapter; Integrations has a dev-only switch "Simulate email outage" (or pointing SMTP to an unreachable port) that produces `EMAIL_PROVIDER_TIMEOUT` → run Failed (attempt 3 of 3); turning it off and clicking Retry completes the run, exactly as the WorkflowRun board shows. A second "Demo: Always fails" template uses `demo_fail.py` for teaching retries.
- Test mode: `POST /workflows/{id}/test` runs against a chosen sample lead with `is_test=true` (emails go to Mailpit marked TEST, no real side-effects on other records unless allowed).
- Templates: Qualify & draft; Deduplicate inquiries; Meeting reminders; Sentiment escalation.

**API:** `GET /workflows`, `POST /workflows`, `GET /workflows/{id}`, `PATCH /workflows/{id}` (saves new draft version), `POST /workflows/{id}/activate`, `/deactivate`, `/duplicate`, `/test`, `DELETE /workflows/{id}`, `GET /workflows/{id}/runs`, `GET /workflow-runs?status=failed`, `GET /workflow-runs/{id}`, `POST /workflow-runs/{id}/retry`, `/cancel`, `GET /workflows/node-types`, `GET /workflow-templates`, `GET /workflows/stats`.

**Frontend:** Automations list with stats and tabs; builder with React Flow custom nodes styled per board (blue trigger, violet AI, amber condition/approval, green action), library drag-in, connection validation, settings panel from node schemas, Input/output preview, Test tab, autosave/unsaved/saved states, validation issues, activate gate; run detail page with timeline + JSON tab and retry/cancel; previous runs list.

**Tests:** graph validation cases; condition evaluator table tests; engine happy path; branch selection; approval pause/resume/reject/timeout; retry continues from failed step; **idempotency: step executed twice → one email**; worker crash mid-step (simulate) → step recovered; cancel; version pinning; scheduled trigger; tenant isolation. Vitest: builder interactions (add node, connect, invalid connection, settings form). Playwright: failure → retry scenario.

**Docs:** WORKFLOW_ENGINE.md (definitions, triggers, conditions, actions, execution, retries, failure handling, idempotency, diagrams).

**Concepts:** workflow orchestration, triggers/conditions/actions, state machines, retry policies, idempotency, locks.

**👤 YOU:** open the seeded workflow, run the full Lahore journey through it, approve the draft from the run, then switch on "Simulate email outage", watch it fail, switch off, retry, confirm exactly one email in Mailpit. Build one small workflow yourself. Approve.

**Exit criteria:** §17 Parts 7–8 work.

---

## PHASE 9 — AI Agent full config, dashboard, settings & notifications (Master M9)

**Goal:** complete AI Agent page, real dashboard, all Settings boards, notifications, custom roles.

**Boards:** AIAgent (all 7 tabs + AI Activity log + unsaved changes + Test Configuration), Dashboard, Settings overview (workspace health), Organization (full, logo, regional, Danger zone), Roles (custom roles editor), Integrations (all cards), Profile (avatar, signature, notification prefs), Shell (notifications panel, tabs All/Approvals/Failures/Mentions).

**Backend**
- AI config: Communication Style (tone presets + custom instructions + signature use), Approval Settings (which roles approve, which AI outputs need approval, auto-approve off by default), Model Settings (provider, model from `ollama list`, temperature, timeout, max tokens), config versioning ("changes apply to new AI tasks only": tasks store config version). Validation: length limits, no template injection (instructions inserted as plain text), per-org isolation.
- `GET /ai/activity` (from `ai_tasks`, filters, durations, failures).
- **Dashboard:** `GET /api/v1/dashboard/overview?range=30d&compare=previous` returning all KPI cards with deltas (total, new, qualified, awaiting contact, won, lost, conversion rate, upcoming meetings, won value), weekly lead performance (12 weeks, SQL `date_trunc('week')`), pipeline overview with PKR values per stage, lead sources, recent activity, AI activity counts, workflow status (runs, failures needing attention), recent failures. All SQL aggregates with indexes; agent sees own-scope numbers. Short cache (30 s, Redis) keyed by org+user scope.
- Notifications: creation points across phases; `GET /notifications?tab=`, `POST /notifications/read-all`, preferences per user (Profile board), email digests via Beat (daily summary 9:00).
- Custom roles (D2): `role_permissions` table; system roles read-only but copyable; permission values allowed / assigned-only / not allowed mapped to registry keys; Owner-only permissions locked.
- Organization: logo/avatar uploads (size/type validated, stored in volume), regional settings used by formatting (PKR lakh/crore display), Delete organization (Owner, typed confirmation, background job).
- Security tab: active sessions list for org admins (own sessions for users), audit log viewer (`audit.view`).
- Settings overview health from Phase 1 endpoint.

**Frontend:** all listed boards with real data; Recharts (stacked bars for lead performance, horizontal bars for pipeline, donut for sources); period selector; Export dashboard CSV; notifications panel with unread count badge (polling 30 s).

**Tests:** dashboard numbers against a known fixture dataset (exact expected values, incl. previous-period deltas and scope per role); config validation; custom role enforcement; notifications preferences; delete-org isolation.

**Docs:** API (dashboard, settings), SECURITY (custom roles, audit), AI_INTEGRATION (config fields → prompts).

**👤 YOU:** change tone and scoring weights, run preview, re-analyze a lead and see the score change; check every dashboard number against the Leads page; create a custom "Listing Coordinator" role and test it with a user. Approve.

**Exit criteria:** §17 Part 9 dashboard shows real updated numbers; AI config is per-org.

---

## PHASE 10 — Remaining features

**Goal:** finish board features not yet covered.

- **CSV import** for leads (upload → column mapping → preview with dedupe results → import job in Celery → report; uses the same dedupe service).
- Next-action suggestions surfaced on Leads ("Needs review" view) and dashboard.
- Conversation auto-summary threshold and sentiment on every inbound message (if enabled).
- Optional (decision D5): IMAP inbound adapter for a real test mailbox.
- Quick-create shortcuts (L/M/W/N) and ⌘K command palette (search leads, conversations, workflows, pages).
- Any remaining "dead button" audit fixes.

**👤 YOU:** import a CSV of 50 sample leads (I'll provide one); try ⌘K. Approve.

---

## PHASE 11 — Quality, security, responsive, documentation & demo (Master M10)

**Goal:** Definition of Done satisfied and demonstrable.

1. **Responsive:** tablet (768) dashboard and inbox; mobile (390) seven screens from Mobile board; sidebar → bottom/drawer nav; tables → cards.
2. **States audit:** every page has empty/loading/error states from States board; error banners for AI unavailable, worker offline (from health endpoint), meeting conflict, email failure, page-level errors, "You don't have access".
3. **Accessibility:** keyboard navigation (DnD keyboard sensor, builder keyboard), focus rings, labels, contrast check, `axe` checks in Playwright.
4. **Security review:** Bandit, `pip-audit`, `npm audit`, secrets scan (`gitleaks`), headers (CSP, HSTS in prod, X-Frame-Options except embed route), CORS review, rate limits, upload validation, log redaction (no customer messages or tokens in logs), permission matrix test generated from the registry (every endpoint × every role).
5. **Performance:** seed 5,000 leads; check list/pipeline/dashboard query plans and indexes; Next.js bundle check; AI queue behaviour under 20 simultaneous inquiries.
6. **Migration review:** fresh DB from zero → head; downgrade one step on each migration in CI.
7. **Docker review:** healthchecks, restart policies, volumes, `.env.example` complete, `make reset`.
8. **Full Playwright suite** (Part 7.1) including failure scenarios.
9. **All 9 docs complete** + concept explanations (Part 7.2).
10. **Seed script** for the demo org (Skyline Realty: 8 members from Team board, ~60 leads, conversations, meetings, 7 workflows, run history incl. one failed) and a second org for isolation.
11. Rehearse `docs/DEMO_GUIDE.md` (§17 Parts 1–9).

**👤 YOU:** run the full demo yourself from a clean `make reset && make up && make seed`; record the demo video; review README as if you were an employer. Final approval.

**Exit criteria:** every Definition of Done item (Part 9.2) checked with evidence.

---

## PHASE 12 — Optional hosted demo

Per master §4: free tiers don't guarantee workers. Plan (from our earlier research, re-verified at that time):
- Frontend: Vercel Hobby (non-commercial portfolio use).
- Backend: one Render free web service running API + Celery worker + Beat via a process manager (Render has no free background workers; service sleeps after 15 min idle, ~1 min cold start).
- Redis: Render free Key Value (Upstash free tier is exhausted by idle Celery polling).
- PostgreSQL: Neon free (Render free Postgres expires after 30 days).
- AI: Ollama can't run on free hosts → AI adapter uses rule-based fallback and seeded real Ollama results, or an optional free hosted provider through the same adapter (demo data only).
- Email: in-app "Demo outbox" provider (adapter) since Mailpit isn't public.
- Demo mode banner, nightly reset via GitHub Actions.

**👤 YOU:** create free accounts (Vercel, Render, Neon; GitHub already), add environment variables I list, never paste secrets into chat.

---

# PART 6 — REFERENCE SPECIFICATIONS

## 6.1 Backend structure (follows master §10)

```
backend/
├─ app/
│  ├─ main.py
│  ├─ api/
│  │  ├─ deps.py                     # current user, membership, require(), tenant session
│  │  └─ routes/ auth.py organizations.py team.py roles.py leads.py inquiries.py(public)
│  │           pipeline.py inbox.py drafts.py meetings.py calendar.py workflows.py
│  │           workflow_runs.py dashboard.py ai.py ai_agent.py integrations.py
│  │           notifications.py health.py
│  ├─ models/        # SQLAlchemy models, one file per area
│  ├─ schemas/       # Pydantic request/response models
│  ├─ services/      lead_service.py deduplication_service.py pipeline_service.py
│  │                 qualification_service.py email_service.py calendar_service.py
│  │                 dashboard_service.py notification_service.py event_service.py
│  ├─ ai/            client.py prompts.py qualification.py schemas.py scoring.py
│  │                 summarization.py sentiment.py email_drafting.py providers/{ollama,rules}.py
│  ├─ workflows/     engine.py registry.py triggers.py conditions.py validation.py
│  │                 actions/{qualify_lead,create_draft,create_meeting,send_email,assign_lead,
│  │                          human_approval,notify_member,update_stage,add_note,...}.py
│  ├─ integrations/  email/{base,smtp,demo_outbox}.py  calendar/{base,internal,ics}.py
│  ├─ workers/       celery_app.py tasks.py beat_schedule.py
│  └─ core/          config.py database.py security.py permissions.py tenancy.py
│                    errors.py logging.py rate_limit.py crypto.py
├─ migrations/       # Alembic
├─ scripts/          benchmark_models.py seed.py
└─ tests/            unit/ api/ integration/ fixtures/
```

## 6.2 Frontend structure (follows master §10)

```
frontend/src/
├─ app/
│  ├─ (auth)/login, signup, forgot-password, invite/[token]
│  ├─ (app)/dashboard, leads, leads/[id], pipeline, inbox, inbox/[id], calendar,
│  │        automations, automations/[id]/edit, automations/runs/[id], ai-agent,
│  │        settings/{organization,team,roles,integrations,notifications,profile,security}
│  └─ f/[orgSlug]/            # public inquiry form (embeddable)
├─ components/ ui/ layout/ dashboard/ leads/ pipeline/ inbox/ calendar/ workflows/ ai/ settings/ shared/
├─ services/ api.ts leads.ts pipeline.ts inbox.ts meetings.ts workflows.ts ai.ts dashboard.ts auth.ts
├─ hooks/  schemas/ (Zod)  types/ (generated api.ts)  lib/ (format PKR lakh/crore, dates, permissions)
```

## 6.3 Role → permission defaults (system roles)

| Permission | Owner | Admin | Sales Manager | Sales Agent |
|---|---|---|---|---|
| View leads | All | All | All | Assigned (+ unassigned if org allows) |
| Create leads | ✓ | ✓ | ✓ | ✓ |
| Edit leads | All | All | All | Assigned |
| Archive leads | ✓ | ✓ | ✓ | — |
| Hard delete leads | ✓ | ✓ | — | — |
| Assign leads | ✓ | ✓ | ✓ | — |
| Move pipeline stage | All | All | All | Assigned |
| View conversations | All | All | All | Assigned |
| Generate / edit AI drafts | ✓ | ✓ | ✓ | ✓ (assigned) |
| Approve & send emails | ✓ | ✓ | ✓ | — (configurable) |
| Manage meetings | All | All | All | Own / assigned leads |
| Manage workflows | ✓ | ✓ | — | — |
| View workflow runs | ✓ | ✓ | ✓ | — |
| Retry/cancel runs | ✓ | ✓ | ✓ | — |
| Configure AI Agent | ✓ | ✓ | — | — |
| View dashboard | Org | Org | Org | Own scope |
| Manage team & invites | ✓ | ✓ (not Owner) | — | — |
| Manage roles | ✓ | ✓ | — | — |
| Manage integrations | ✓ | ✓ | — | — |
| Organization settings | ✓ | ✓ | — | — |
| Billing placeholder & delete org | ✓ (locked) | — | — | — |
| View audit log | ✓ | ✓ | — | — |

## 6.4 API conventions
- Base `/api/v1`, JSON, snake_case, UUIDs, ISO-8601 UTC timestamps (UI converts to org timezone).
- Errors: `{"error": {"code": "LEAD_NOT_FOUND", "message": "human text", "fields": {...}, "request_id": "..."}}`; status codes 400/401/403/404/409/422/429/5xx; 404 (not 403) for other orgs' IDs.
- Pagination: `?page=&page_size=` for tables (board shows page numbers), cursor for infinite lists.
- Async work returns `202` with `{task_id, status}`; UI polls `GET /ai/tasks/{id}` or the entity.
- OpenAPI at `/api/v1/docs`; TypeScript types generated from it.

## 6.5 AI output schemas (summary)
- `QualificationExtraction`: intent, budget_amount, currency, location, property_type/service, requirements, timeline_text, timeline_months, urgency (low/medium/high), missing_info[], key_details[], summary (≤ 60 words), field_confidence{intent,budget,location,timeline}, confidence (0–1).
- `EmailDraftOutput`: subject, body, tone_used, assumptions[], needs_info[].
- `ConversationSummary`: requirements[], decisions[], outstanding_questions[], commitments[], next_steps[].
- `SentimentResult`: label (positive/neutral/negative), confidence, reason.
- `NextActionSuggestion`: actions[{type, text, priority}].

## 6.6 Default scoring formula (deterministic, configurable — master §6.5)

`score = round(Σ weight_i × factor_i)` with weights summing to 100 (AI Agent → Lead Scoring board defaults):

| Factor | Default weight | factor value (0–1), computed by Python |
|---|---|---|
| Purchase intent | 25 | buy/rent/invest clear = 1.0 · vague = 0.4 · unknown = 0 |
| Budget suitability | 25 | budget within org's listing range = 1.0 · given but outside = 0.4 · missing = 0 |
| Timeline | 20 | ≤ 3 months = 1.0 · ≤ 6 = 0.6 · ≤ 12 = 0.3 · unknown = 0.1 |
| Contact completeness | 15 | email + phone = 1.0 · one = 0.5 |
| Requirement clarity | 15 | type + size + area = 1.0 · two of three = 0.6 · one = 0.3 |

- Factors use AI-extracted values only when that field's confidence ≥ 0.5; otherwise the factor counts as missing.
- Priority bands (configurable): High ≥ 70, Medium 40–69, Low < 40.
- Overall confidence below threshold (default 0.70) → status `needs_review` regardless of score.
- The breakdown is stored and shown in "How is this scored?". The Lahore example lands around the high 80s **because of these rules and the org's listing range**, not because any number is hardcoded.

## 6.7 Deduplication policy (master §5.4)
1. Normalize: email → trimmed lowercase; phone → E.164 (`+923001234567`) via `phonenumbers`, region from org (PK).
2. Search **within the same organization**, excluding hard-deleted leads (archived leads *are* matched and automatically un-archived with an activity).
3. Match order: exact normalized email → exact normalized phone → no match.
4. Match → attach new inquiry, update `last_activity_at`, fill empty fields only (never overwrite existing values; differences recorded in the activity).
5. Email and phone point to different leads → attach to email match, flag "possible duplicate" for review.
6. No match → create lead in pipeline's first stage, source from inquiry.
7. Always: store inquiry (immutable), activity, event; whole operation in one transaction with advisory lock + unique index; idempotent per `submission_id`.

## 6.8 Event catalogue
`inquiry.received, lead.created, lead.updated, lead.assigned, lead.stage_changed, lead.priority_changed, lead.qualified, lead.needs_review, message.received, draft.created, draft.submitted, draft.approved, draft.rejected, email.sent, email.failed, meeting.scheduled, meeting.rescheduled, meeting.cancelled, meeting.reminder_due, workflow.run_failed`.

## 6.9 Celery queues & Beat schedule
Queues: `default` (concurrency 4: emails, notifications, workflow steps), `ai` (concurrency 1). Beat: event dispatcher every 5 s · due scheduled workflow steps & approval timeouts every 30 s · meeting reminders every 60 s · scheduled triggers every 60 s · daily digests 09:00 org time · stale task sweeper every 5 min (marks stuck tasks failed + retry).

---

# PART 7 — TESTING, DOCUMENTATION & DEMO

## 7.1 Test plan (master §14, mapped)

| Area | Pytest | Vitest | Playwright | Phase |
|---|---|---|---|---|
| Authentication | ✓ | forms | login/signup | 2 |
| Authorization (every endpoint × role) | ✓ generated matrix | — | access denied page | 2, 11 |
| Organization isolation | ✓ API + RLS | — | second org | 2–11 |
| Lead create/edit | ✓ | drawer | ✓ | 3 |
| Duplicate detection & concurrency | ✓ | warning UI | ✓ | 3 |
| Inquiry preservation | ✓ | — | ✓ | 3 |
| Pipeline stage changes | ✓ | DnD | ✓ | 4 |
| AI output validation | ✓ fixtures | — | — | 5 |
| Scoring rules | ✓ table tests | — | — | 5 |
| Email draft generation | ✓ (mock provider) | states | ✓ | 6 |
| Approval requirements | ✓ | — | ✓ | 6 |
| Meeting conflicts | ✓ incl. concurrent | modal | ✓ | 7 |
| Workflow execution | ✓ | builder | ✓ | 8 |
| Workflow retries & idempotency | ✓ | — | ✓ failure/retry | 8 |
| Dashboard calculations | ✓ fixed dataset | charts | ✓ | 9 |
| Error states | ✓ | ✓ | AI down, worker down | 11 |

**Playwright journey (master §14, 13 steps)** + failure scenarios: AI unavailable during qualification, invalid AI output → needs review, conflicting meeting, email outage → failed run → retry, cross-org URL access → not found.

**Local commands:** `make test` (backend + frontend unit), `make test-integration` (with Docker services, Mailpit API checks), `make e2e` (Playwright headless, Chromium only to save RAM), `make lint` (Ruff, mypy, ESLint, Bandit).
CI (GitHub Actions, Linux): lint, type check, Pytest with Postgres + Redis service containers, Vitest, migration up/down; Playwright on PRs to `main` with AI provider mocked. Live-Ollama tests only on your Mac.

## 7.2 Documentation plan (master §16)

| File | Created | Completed |
|---|---|---|
| README.md | Phase 1 | Phase 11 |
| docs/ARCHITECTURE.md | 1 | 11 |
| docs/DATABASE.md | 2 | 9 |
| docs/API.md | 2 | 9 |
| docs/AI_INTEGRATION.md | 5 | 9 |
| docs/WORKFLOW_ENGINE.md | 8 | 8 |
| docs/SECURITY.md | 2 | 11 |
| docs/DEMO_GUIDE.md | 3 (grows each phase) | 11 |
| docs/IMPLEMENTATION_PROGRESS.md | 1 | updated every phase |

Plus `docs/LEARNING_GUIDE.md`: each of the 32 concepts from master §16 explained with the exact Relay file and example where it appears (e.g. "Idempotency → `workflows/actions/send_email.py` and the `outbound_emails.idempotency_key` unique column; why retrying run_8f21c9 didn't email Ahmed twice").

**Each phase report to you contains the master's 12 points:** what was built, why, files created/modified, FE↔BE↔DB interaction, APIs, relationships, new libraries, tests run, honest results, docs updated, remaining work, next phase.

## 7.3 Demo script (master §17)
`docs/DEMO_GUIDE.md` walks Parts 1–9 with: the exact clicks, what to show in DB (`make psql` queries provided), Celery logs (`make logs-worker`), Ollama request/response in `ai_tasks`, Mailpit, and the email-outage switch for Part 8. Test accounts: owner, admin, manager, two agents for Skyline Realty; one owner for Brightline Marketing.

---

# PART 8 — REQUIREMENT TRACEABILITY

| Master section | Requirement | Phase(s) |
|---|---|---|
| §1 | 17-step canonical journey | 3–9, verified 11 |
| §2 | 16 objectives | all; checked in 11 |
| §3 | Exact stack | 1 (all installed by the phase that needs them) |
| §4 | Intel Mac, no paid services, async AI, hosted alternative | 0, 5, 12 |
| §5.1 | Auth | 2 |
| §5.2 | Dashboard + `/dashboard/overview` aggregates | 9 |
| §5.3 | Pipeline + `/leads/{id}/stage` 7-step validation | 4 |
| §5.4 | Leads mgmt + detail + dedupe | 3 |
| §5.5 | Inbox + drafting flow | 6 |
| §5.6 | Calendar + double-booking prevention + reminders | 7 |
| §5.7 | Builder, engine, runs, statuses, idempotency, failing demo | 8 |
| §5.8 | AI Agent config | 5 (core), 9 (full) |
| §5.9 | Settings (org, team, roles, integrations; no secrets to FE) | 2, 9 |
| §6.1–6.4 | AI architecture & module layout | 5 |
| §6.5 | Qualification + Python scoring | 5 |
| §6.6 | Email drafting | 6 |
| §6.7 | Summarization | 6, 10 |
| §6.8 | Sentiment | 6, 10 |
| §6.9 | Missing info & next actions | 5, 10 |
| §6.10 | Python decides workflow outcomes | 8 |
| §6.11–6.13 | Execution flow, failure handling, AI security | 5, 6, 11 |
| §7 | Tables, relationships, constraints, tenancy, Alembic | 2–8 |
| §8 | REST `/api/v1`, endpoint rules, OpenAPI | every phase |
| §9 | Security list | 2, 3, 11 |
| §10 | Structure | 1 |
| §11 | Adapters (AI, email, calendar) | 5, 6, 7 |
| §12 | UX, states, no dead buttons | every phase, audit 11 |
| §13 | Error handling list | 5–8, 11 |
| §14 | Tests | every phase, full 11 |
| §15 | 10 milestones | Phases 1–11 |
| §16 | Learning + 9 docs | every phase |
| §17 | Demo Parts 1–9 | 11 |
| §18 | 28 engineering rules | every phase (checked in reviews) |
| §19 | Working method | Part 3 |
| §20 | Definition of Done | Part 9.2 |

---

# PART 9 — RISKS, YOUR CHECKLIST & DEFINITION OF DONE

## 9.1 Risks and mitigations

| Risk | Mitigation |
|---|---|
| Local AI is slow on your CPU (likely 5–30+ s per task) | Background jobs, AI queue concurrency 1, short prompts, `keep_alive`, small model; UI shows "usually 5–10 s" style progress; rule-based fallback for tests |
| Small model makes extraction mistakes | Python scoring, confidence threshold, needs-review path, benchmark before choosing, "AI output is a suggestion" notices (on the board) |
| 16 GB RAM pressure | Docker capped at 5 GB, Ollama native, 1B model during UI work, headless Playwright |
| Intel Mac tool support ending (Homebrew stops Intel in Sept 2027; macOS 27 is Apple-silicon only) | Docker-first; no Homebrew dependency; project runs on any Linux or newer Mac |
| Scope (29 boards, many extras) | Phases gate scope; extras from designs are explicitly placed; decisions in Part 4 |
| Concurrency bugs (dedupe, bookings, workflow steps) | Database-level guarantees: unique indexes, advisory locks, exclusion constraint, `SKIP LOCKED`, idempotency keys, with concurrency tests |
| Tenant data leak | Scoped queries + RLS + generated cross-tenant tests |
| Duplicate emails on retry | `outbound_emails.idempotency_key` unique + status checks + deterministic Message-ID |
| Prompt injection via customer messages | Delimited data blocks, output schemas, AI never authorizes or sends |

## 9.2 Everything you need to do (in order)

| When | 👤 Your task |
|---|---|
| Now | Read this plan; answer decisions D1–D12 (or accept defaults); say "approved" |
| Phase 0 | Check Mac model/macOS; free 40–60 GB; install Docker Desktop (Intel), Ollama, Node 22, uv, Git; pull 3 models; create GitHub account + public `relay` repo; run env check and paste output |
| Every phase | Run `make up`, `make test`, try the phase's demo checklist, paste results/errors, approve the phase |
| Phase 1 | Compare design-system page and shell with boards |
| Phase 2 | Test invites via Mailpit with a second browser profile |
| Phase 5 | Run `make benchmark-ai` and share the report; choose the model with me |
| Phase 6 | Verify approvals and Mailpit delivery |
| Phase 7 | Open exported `.ics` in macOS Calendar |
| Phase 8 | Run the failure → retry demo |
| Phase 9 | Verify dashboard numbers; test a custom role |
| Phase 11 | Run the full demo from a clean reset; record a 2–3 min video; final approval |
| Phase 12 (optional) | Create Vercel / Render / Neon accounts; set environment variables yourself (never paste secrets in chat) |
| Any time | Tell me if you change a Claude Design board |

## 9.3 Definition of Done (master §20) — final checklist

- [ ] Authentication works
- [ ] Organization isolation works
- [ ] Role-based permissions work
- [ ] Customers can submit inquiries
- [ ] Leads are saved in PostgreSQL
- [ ] Duplicate detection works
- [ ] Lead details and activity history work
- [ ] CRM pipeline interactions work
- [ ] AI qualification works through the local model
- [ ] AI output is validated
- [ ] Python scoring rules work
- [ ] AI email drafting works
- [ ] Human approval works
- [ ] Mailpit integration works locally
- [ ] Meetings can be created and managed
- [ ] Availability checks prevent conflicting bookings
- [ ] Workflow builder saves valid workflows
- [ ] Backend workflow engine executes workflows
- [ ] Celery processes background tasks
- [ ] Workflow execution history is persisted
- [ ] Failed workflows can be inspected and retried safely
- [ ] AI configuration is organization-specific
- [ ] Dashboard uses real data
- [ ] Main user journey works end to end
- [ ] Important error scenarios are handled
- [ ] Automated tests pass
- [ ] Documentation is complete
- [ ] Local setup is reproducible
- [ ] Unavailable external services (Google Calendar, real email provider, hosted AI) have documented reasons and local alternatives

---

**Next step:** reply with your answers to Part 4 (or "use defaults") and "approved". I'll then start Phase 1 and, in parallel, you do Phase 0.
