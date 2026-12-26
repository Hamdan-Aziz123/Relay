# Relay — AI integration

_Phase 5 · 26 Dec 2026_

Relay uses a **local, free AI model** through **Ollama** on your Mac. Nothing is sent
to a paid or cloud AI service. No model is trained: a pretrained model is
downloaded once (`ollama pull`) and then works offline.

## 1. Who does what

| Part | Job |
|---|---|
| Ollama (Mac app) | Runs the model and answers HTTP requests on port 11434 |
| Model (e.g. `llama3.2:3b`) | Reads the inquiry and extracts facts as JSON |
| `app/ai/prompts.py` | Builds the prompt; fences customer text off as data (`qualification@v1`) |
| `app/ai/client.py` | Talks to Ollama; turns failures into 4 clear errors |
| `app/ai/schemas.py` | Pydantic checks every answer; bad answers are rejected |
| `app/ai/scoring.py` | **Python** calculates the score from the org's weights |
| `app/ai/qualification.py` | The whole flow, start to finish |
| Celery `worker-ai` | Runs AI jobs in the background, one at a time |
| PostgreSQL | Stores settings (`ai_agent_configs`), jobs (`ai_tasks`), results (`lead_qualifications`) |

The AI never decides the score, priority, permissions or what happens next.
It only extracts facts. Python rules decide.

## 2. Flow

1. A website inquiry creates a lead → outbox event `lead.created`.
2. The dispatcher (right away, and every 5 s as a safety net) creates an `ai_tasks` row
   (`queued`) and puts the job on the `ai` queue. The lead shows **Queued**.
3. `worker-ai` picks it up → task `running`, lead **Analyzing…**.
4. Prompt → Ollama `/api/chat` with `format = <JSON schema>`, `temperature 0.1`.
5. Pydantic validates. If the answer doesn't fit: **one corrective retry**, then `needs_review`.
6. Python checks: overall confidence ≥ threshold (default 0.70) and required fields present.
7. Python scores (section 4). Result saved, lead updated (score, priority, empty fields
   filled), timeline entry, event `lead.qualified` / `lead.needs_review`.
8. The lead page polls every 3 s while analyzing and shows the result.

## 3. Failures (master prompt §6.11)

| Problem | What Relay does |
|---|---|
| Ollama not running | `AI_UNAVAILABLE` → retry after 15 s, 30 s (3 attempts) → `failed`; lead shows the reason and **Re-analyze** |
| Too slow | `AI_TIMEOUT` (timeout from settings, default 90 s) → same retries |
| Model not downloaded | `AI_MODEL_MISSING` → `failed` at once with "Run: ollama pull …" |
| Not JSON / wrong shape / empty | `AI_INVALID_OUTPUT` → one correction → `needs_review` |
| Low confidence / missing required fields | Saved, marked **Needs review**, owner (or managers) notified |
| Worker crashed mid-task | Sweeper (every 5 min) re-queues tasks stuck > 10 min |
| Unexpected bug | Task `failed` with a generic message; logs contain no customer text |

## 4. Scoring formula (configurable on AI Agent → Lead Scoring)

`score = round(Σ weight × factor)`, weights total 100.

| Factor | Default weight | Factor value |
|---|---|---|
| Purchase intent | 30 | clear intent 1.0 · unknown 0 |
| Budget suitability | 25 | inside the org's budget range 1.0 · outside 0.4 · none 0 |
| Timeline | 20 | ≤1 month 1.0 · ≤3 0.9 · ≤6 0.6 · ≤12 0.3 · later 0.1 · unknown 0 |
| Contact completeness | 15 | email + phone 1.0 · one 0.5 |
| Requirement clarity | 10 | type + size + area 1.0 · two 0.4 · one 0.2 |

A fact counts only if the model's confidence for it is ≥ 0.5. Priority: High ≥ 80,
Medium ≥ 60 (configurable). Lahore example ("2-bed apartment, Lahore, 2 crore, 3 months",
email + phone, no preferred area) = 30 + 25 + 18 + 15 + 4 = **92 (High)**.

## 5. Prompt-injection defence

- Customer text sits inside `<customer_message>…</customer_message>`; look-alike tags in
  the text are replaced with `[tag removed]`.
- The system prompt tells the model to treat it as data only.
- Extra fields the model invents (e.g. `"score": 100`) are ignored by Pydantic.
- Org instructions are length-limited text; they can't change the score or permissions.
- Tested in `tests/test_ai_unit.py` and `tests/test_ai_qualification.py`.

## 6. Model choice — benchmark on your Mac (26 Dec 2026)

2019 MacBook Pro 16" (Intel i7-9750H, 16 GB, CPU only), 20 labelled inquiries, prompt
`qualification@v1`, 1 run:

| Model | JSON valid | Intent | Budget | City | Timeline | p50 / p95 s | Memory |
|---|---|---|---|---|---|---|---|
| **llama3.2:3b** ✅ | 100% | 95% | 75% | 50% | 95% | 5.2 / 19.1 | 2.4 GB |
| qwen3:4b | 100% | 95% | 50% | 30% | 90% | 9.9 / 29.2 | 3.0 GB |
| llama3.2:1b | 100% | 70% | 25% | 30% | 55% | 4.9 / 15.9 | 1.5 GB |

**Chosen: `llama3.2:3b`** — best on every field, about twice as fast as qwen3:4b and
less memory. The slow first answer (p95) is the model loading; later answers take ~5 s.

What the benchmark showed, and what changed (`qualification@v2`):
- City was often left empty or replaced by the neighbourhood ("DHA", "Johar Town").
  The prompt now asks for the city in `location` and the neighbourhood in `preferred_area`.
- Budget misses were rupee formats like "80k", "40 hazar" and "4,00,000"; the prompt now
  explains them.

Second run with `qualification@v2` (llama3.2:3b): JSON 100% · Intent **100%** · Budget 65% ·
City **95%** (was 50%) · Timeline 95% · p50 6.8 s / p95 22.3 s. Live test (`make test-ollama`) passed.

Found in the browser afterwards: llama3.2:3b sometimes leaves out `field_confidence`
while still extracting the facts correctly (confidence 0.90), so every fact counted as
"not found" and the Lahore example scored 15. Fixed in two ways:
- The JSON schema sent to Ollama now marks every field as required.
- If `field_confidence` is still missing, each fact that has a value gets the overall
  confidence (unit test `test_missing_field_confidence_uses_overall_confidence`).

`qwen3:4b` is called with thinking switched off (`think: false`).
**Never** pick a `:cloud` model in the Ollama menu: those are paid and not local.

## 7. Limitations

- Small local models are slower on a CPU-only Intel Mac (roughly 5–30 s per lead) and
  can misread vague or mixed-language messages. That's why results below the
  confidence threshold go to a person.
- Sentiment, summaries and email drafts arrive in Phase 6.
- The keyword-rules provider (`AI_PROVIDER=rules`) is a demo fallback, not AI.

## 8. Inbox AI (Phase 6)

| Job | Prompt | Output schema | When |
|---|---|---|---|
| Reply draft | `email_draft@v1` | `EmailDraftOutput` {subject, body, tone_used, assumptions, needs_info} | Generate reply / refine buttons |
| Summary | `summary@v1` | `ConversationSummary` {overview, requirements, decisions, outstanding_questions, commitments, next_steps} | Summarize button |
| Sentiment | `sentiment@v1` | `SentimentResult` {label, confidence, reason} | Every customer message (if enabled) |

- Same safety as qualification: customer text fenced, JSON schema with every field
  required, Pydantic check + one correction, 3 attempts when Ollama is down.
- The draft prompt forbids inventing prices, availability or promises; missing facts go to
  `needs_info`, shown to the writer as "Add before sending".
- Drafts use temperature ≥ 0.3 (a little variety); extraction stays at 0.1.
- The AI never sends: see ARCHITECTURE.md §9.
