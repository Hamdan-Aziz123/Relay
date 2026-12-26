# Relay — Decisions

Decisions that the master prompt leaves open or that the designs add.
**Status:** `Proposed default` until you confirm. Changing a decision later is possible,
but cheaper before the phase that uses it.

| # | Decision | Recommended default | Needed by | Status |
|---|---|---|---|---|
| D1 | Login mechanism | Server-side sessions in an HttpOnly cookie (revocable, nothing sensitive in the browser), 12 h idle / 30 days with "Remember me" | Phase 2 | Proposed default |
| D2 | Custom roles (shown on Roles board) | 4 system roles in Phase 2; custom roles (permission sets in the database) in Phase 9 | Phase 2 / 9 | Proposed default |
| D3 | Sales Manager scope | Sees all leads in the organization (no Teams in v1); round-robin uses "assignment groups" | Phase 2 / 8 | Proposed default |
| D4 | Companies | `company_name` text on the lead (no separate companies table) | Phase 3 | Proposed default |
| D5 | Customer replies into the inbox | Local "customer reply simulator" (admin dev tool) now; real mailbox (IMAP) adapter optional in Phase 10 | Phase 6 | Proposed default |
| D6 | Sentiment analysis | Local LLM through Ollama; Hugging Face classifier only if tests show the LLM is inaccurate (PyTorch has no Intel-macOS packages, so it would run in Docker) | Phase 6 | Proposed default |
| D7 | Pipeline stages | New, Qualified, Contacted, Proposal, Won, Lost; Admins can rename/add open stages; Won/Lost fixed | Phase 4 | Proposed default |
| D8 | Who approves AI emails | Sales Manager and above; configurable in AI Agent → Approval Settings | Phase 6 | Proposed default |
| D9 | Stage moves by Sales Agents | Own leads, any open stage; Won/Lost need a reason; reopening Won/Lost needs permission | Phase 4 | Proposed default |
| D10 | Sample data | Skyline Realty (Lahore/Islamabad, PKR) + a second org "Brightline Marketing" to prove isolation | Phase 3 | Proposed default |
| D11 | Hosted demo | Optional Phase 12, after the local Definition of Done passes | Phase 12 | Proposed default |
| D12 | Deal value | `deal_value` field, editable, defaults to the AI-extracted budget | Phase 3 | Proposed default |

## Decisions already made (from the master prompt)

- Modular monolith; FastAPI + PostgreSQL + Redis/Celery/Celery Beat; Next.js + shadcn/ui.
- AI through Ollama with an adapter layer; Python business rules set the final score.
- Human approval before any customer email by default; Mailpit for local email.
- Internal calendar first; Google Calendar later through a separate adapter.
- Tool installs avoid Homebrew (Intel Mac support ending in 2027).

## Change log

| Date | Change |
|---|---|
| 2026-12-23 | File created with proposed defaults |
