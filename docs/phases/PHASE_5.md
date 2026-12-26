# Phase 5 report — Background jobs & AI lead qualification

_Date: 26 Dec 2026 · Status: **Completed · Partly tested** (see §5)_

## 1. What was implemented

**Backend**
- Migration `0005_ai`: `ai_agent_configs`, `ai_tasks`, `lead_qualifications`
  (row-level security; qualification history is append-only).
- `app/ai/`: `client.py` (Ollama + keyword-rules providers, 4 error types),
  `prompts.py` (versioned, injection-fenced), `schemas.py` (Pydantic),
  `scoring.py` (deterministic, configurable), `qualification.py` (full flow).
- Outbox dispatcher (`events.dispatch`, every 5 s + immediately after a new lead),
  AI job `ai.qualify_lead` (3 attempts with back-off), stale-task sweeper (5 min).
- New `worker-ai` container: AI queue with concurrency 1.
- API: lead qualification + history, Re-analyze (202), AI tasks list, AI Agent
  settings (GET/PATCH with version check), preview, Ollama status and test.
- `scripts/benchmark_models.py` + `make benchmark-ai`, `make test-ollama`, `make logs-ai`.

**Frontend**
- **AI Qualification card** on the lead page in every state (queued, analyzing,
  completed, needs review, failed, AI unavailable/retrying, not analyzed) with
  field confidences, summary, missing info, suggested next action, Re-analyze and
  "How is this scored?".
- Score column: Queued / Analyzing… / score / Review / AI failed; Leads page
  refreshes itself while a lead is being analyzed.
- **AI Agent page**: General, Lead Qualification (instructions, required fields,
  threshold, auto-qualify switch, Run preview), Lead Scoring (weights must total
  100%, priority bands, budget range), Model Settings (provider, installed models,
  temperature, timeout, connection test), AI Activity.

## 2. Decisions
- Default weights and priority bands follow the AIAgent board (30/25/20/15/10;
  High ≥ 80, Medium ≥ 60), all editable.
- Leads with no text to read (e.g. a name only) are not sent to the AI.
- AI fills only *empty* lead fields, and changes priority only if nobody edited it.
- Communication Style, Approval Settings → Phase 6; Integrations page → Phase 9.

## 3. New packages
None. (`httpx` was already a dependency.)

## 4. What you do
See the chat message for the step-by-step list (benchmark, live test, Ollama on/off test).

## 5. Testing status
| Check | Result |
|---|---|
| Migration 0005 up/down/up on PostgreSQL 16 | **Passed** (Claude's sandbox) |
| Ruff lint + format | **Passed** |
| `test_ai_unit.py` (21 tests: validation, scoring, injection, rules) | **Passed** in Claude's sandbox |
| `test_ai_qualification.py` (15 DB tests with fake models) | 13 passed, 1 test bug fixed (needed a contact), 1 Ollama-only |
| `lib/ai.test.ts`, badge tests | ai helpers passed with Node; run `make test` |
| Model benchmark | **Done** on your Mac → llama3.2:3b chosen (AI_INTEGRATION.md §6) |
| Live Ollama test, browser check | **On your Mac** |
