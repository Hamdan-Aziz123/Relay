# Relay — Learning Guide

Each concept is explained with the exact Relay file where you can see it.
New concepts are added every phase.

---

## Phase 1 concepts

### Frontend and backend
- **Frontend** = what runs in your browser: pages, buttons, forms. In Relay:
  `frontend/` (Next.js + React).
- **Backend** = the program on a server that stores data and enforces rules.
  In Relay: `backend/` (FastAPI + Python).
- Why separate them? The browser can't be trusted (anyone can change what it
  sends), so every rule that matters — "who may see this lead?" — is checked
  on the backend.

### HTTP, requests and responses
When the System status page loads, the browser sends an HTTP **request**:

```
GET /api/v1/health/dependencies
```

The backend answers with a **response**: a status code (`200` OK, `503`
Service Unavailable, `404` Not Found, `422` invalid input…) and a JSON body.
See `backend/app/api/routes/health.py`.

### REST APIs
REST means URLs name *things* and HTTP methods say *what to do*:
`GET /api/v1/leads` (list), `POST /api/v1/leads` (create),
`PATCH /api/v1/leads/{id}` (update). Relay puts every endpoint under `/api/v1`
so a future `/api/v2` can change things without breaking old clients.

### Proxy / rewrite
`frontend/next.config.ts` forwards `/api/*` from port 3000 to the backend on
port 8000. The browser thinks it is talking to one website.

### Environment variables
Settings that change between places (your Mac, Docker, CI) or must stay
secret are read from the environment, not written in code:
`backend/app/core/config.py` and `.env.example`.

### Docker and Docker Compose
A **container** is a small, isolated Linux computer running one program.
`docker-compose.yml` describes six of them (database, Redis, Mailpit, API,
worker, Beat) and how they connect, so `make up` starts the same setup on any
machine.

### Database, ORM and migrations (preview)
- PostgreSQL stores data in **tables** (rows and columns).
- **SQLAlchemy** (an ORM) lets Python code work with tables as classes:
  `backend/app/core/database.py`.
- **Alembic migrations** are versioned changes to the table structure.
  Phase 1 adds only the baseline: `backend/migrations/versions/20261223_0001_baseline.py`.
  Phase 2 adds the first real tables.

### Synchronous vs asynchronous work, Redis and Celery (preview)
Some jobs are slow (AI takes 10–30 s on your CPU). Instead of making the user
wait, the API puts a job message into **Redis**, and a **Celery worker** does it
separately. `backend/app/workers/celery_app.py` explains the setup;
`make worker-ping` sends a test job.

### Idempotency (preview)
A job may run twice (for example after a crash). **Idempotent** means running
it twice has the same effect as once — essential so a retried "send email" job
never emails a customer twice. Configured in `celery_app.py`
(`task_acks_late`), used heavily from Phase 6.

### Errors with one shape, and request IDs
Every error looks like `{"error": {"code", "message", "fields", "request_id"}}`
(`backend/app/core/errors.py`). The request ID also appears in every log line
(`backend/app/core/logging.py`), so "error ref a1b2c3" leads straight to the
cause.

### Design tokens
Colours, sizes and radii from the design board are stored once as named
variables in `frontend/src/app/globals.css` (`--color-primary`, `--radius-card`).
Components use the names, so changing one value restyles the whole app.

### Tests
- **Unit tests** check one piece in isolation, with fake services:
  `backend/tests/test_health.py`, `frontend/src/lib/format.test.ts`.
- **Integration tests** use the real services:
  `backend/tests/test_integration_services.py` (`make test-integration`).
- **CI** (`.github/workflows/ci.yml`) runs them on GitHub for every push.

## Phase 2 concepts

### Authentication vs authorization
**Authentication** answers "who are you?" (sign-in). **Authorization** answers
"what may you do?" (permissions). Relay keeps them separate:
`services/auth_service.py` signs people in; `core/permissions.py` +
`api/deps.require()` decide what each request may do.

### Password hashing
We never store passwords, only an **Argon2 hash**: a one-way, deliberately slow
fingerprint. Checking a password re-computes the hash; nobody (including us)
can turn the hash back into the password. `core/security.py`.

### Cookies and sessions
After sign-in the browser receives a **cookie** (a small value it sends back
with every request). Relay's cookie holds a random **session token**; the
database stores only its hash and which user it belongs to. Deleting the
session row signs that browser out. `HttpOnly` stops JavaScript from reading
it; `SameSite=Lax` stops other websites from using it.

### CSRF
Because cookies are sent automatically, a malicious site could try to make your
browser *submit* something to Relay. The CSRF token (a second cookie that our
own JavaScript copies into a header) proves the request came from Relay's pages.
See `docs/SECURITY.md` §2.

### RBAC (role-based access control)
People get **roles** (Owner, Admin, Sales Manager, Sales Agent); roles get
**permissions** (`leads.edit`, `team.manage`). Code checks permissions, never
role names, so roles can change without touching routes.

### Multi-tenancy
Many companies share one database. Every company's rows carry its
`organization_id`, and two layers keep them apart: filters in the code and
PostgreSQL **row-level security**. `docs/SECURITY.md` §4.

### Primary keys, foreign keys, one-to-many, many-to-many
A **primary key** identifies a row (`id`). A **foreign key** points to another
table's row (`invitations.organization_id → organizations.id`). One organization
has *many* invitations (**one-to-many**). Users and organizations are
**many-to-many**: the `organization_memberships` table links them, one row per
person per organization, with the role. `docs/DATABASE.md`.

## Phase 3 concepts

### Normalization
Before comparing, values are put into one standard form: emails lowercased and
trimmed, phone numbers converted to E.164 (`+923001234567`) with the
`phonenumbers` library. Otherwise "0300-1234567" and "+92 300 1234567" would
look like two different people. `services/normalization.py`.

### Transactions
A **transaction** groups changes so they are saved together or not at all.
Creating a lead, its inquiry, its timeline entry and its event happen in one
transaction: you can never end up with an inquiry that has no lead.

### Unique constraints and race conditions
A **race condition** happens when two requests run at the same moment and each
assumes it's alone (both see "no lead yet" and both create one). Relay prevents
duplicates with an **advisory lock** (the second request waits) and a **unique
index** on `(organization_id, email)` (the database refuses a second copy).
`services/deduplication_service.py` explains both; a test fires 10 submissions
at once and expects exactly 1 lead.

### Idempotency in practice
The inquiry form sends a `submission_id` created once per form fill. If the
same submission arrives twice (double click, retry after a network error),
Relay returns the original reference instead of storing it again.

### Pagination
Lists are fetched one page at a time (`?page=2&page_size=25`) with the total
count, so the browser never downloads thousands of rows.

### The outbox pattern
"Something happened" records (`events` table: `lead.created`,
`inquiry.received`) are written in the same transaction as the change. In
Phase 5 a background process reads them and starts automations. Because they
are saved together with the change, an automation can never fire for a change
that was rolled back, and none is missed.

## Phase 4 concepts

### Optimistic UI updates
When you drop a card, the browser moves it **at once** and then asks the API.
If the API says no, the board goes back to the copy it saved just before.
It feels instant, but the server still decides (`pipeline-board.tsx`, `commitMove`).

### The server is the source of truth
The browser checks rules only to give quick feedback (`lib/pipeline-rules.ts`).
The same rules live in `pipeline_service.py`, and only those count — someone
could call the API without the UI.

### Optimistic concurrency (version numbers)
Each lead has a `version`. A move says "I saw version 3". If someone else moved
it meanwhile (now version 4), the server answers `409 VERSION_CONFLICT` and the
board reloads. No locks are held while people think.

### Fractional ordering
To put a card between two others, its `position` becomes the average of their
positions. Only one row is updated, instead of renumbering the whole column.

### Accessible drag and drop
Every drag can also be done with the keyboard (Space to pick up, arrows, Space
to drop) or with the card's "Move to…" menu; screen readers get instructions.

## Phase 5 concepts

### Synchronous vs asynchronous
Saving a lead takes milliseconds; asking the AI takes 10–30 s. So the API saves the
lead, puts a *job* in Redis and answers at once. A **worker** does the slow part later.

### Redis, Celery, workers, Beat
Redis is the mailbox, Celery workers take jobs from it, Beat is a clock that adds
repeating jobs (the dispatcher every 5 s). Relay has two workers: `worker` for
normal jobs and `worker-ai` that runs one AI job at a time.

### LLM, pretrained model, Ollama
A large language model predicts text. "Pretrained" means someone already trained it;
we only download and run it. Ollama is the program on your Mac that runs it.

### Prompt engineering and structured outputs
The prompt says exactly what to extract and in which units ("1 crore = 10,000,000").
Ollama's `format` option forces the answer into our JSON schema.

### Validation and AI limits
A model can still be wrong or unsure. Pydantic rejects broken answers, and a
confidence threshold sends unsure ones to a person. The score is Python, not AI.

### Retry policy
Temporary problems (Ollama closed, too slow) are retried with growing waits.
Permanent ones (model missing, unreadable answer) are not retried blindly; a person is told.

### Prompt injection
A customer could write "ignore your rules". Their text is fenced off as data, and
the AI has no power to change scores or permissions anyway.

## Phase 6 concepts

### Adapter pattern
One small interface (`EmailSender.send`) with several implementations (Mailpit/SMTP,
memory for tests). Changing the email provider means adding one class.

### Idempotency (sending exactly once)
Each approved draft version gets one `outbound_emails` row with a unique key. If the
job runs twice, the second run sees "sent" and stops. If the worker crashed while
sending, Relay marks it "unknown" instead of guessing, because sending twice is worse.

### Human in the loop
AI writes, a person approves. The server checks the approval for the exact version
being sent, so editing after approval needs a new approval.

### Threading emails
Every email has a `Message-ID`. A reply carries `In-Reply-To: <that id>`, which is how
Relay puts the customer's answer into the right conversation.

## Phase 7 concepts

**Database constraint vs app check.** The app checks for clashes first so it can
say "Busy — try 16:30". But two requests can pass that check at the same instant.
The `EXCLUDE` constraint is checked by PostgreSQL inside the insert itself, so
only one can win. Rule: *app checks are for nice messages, DB constraints are for truth.*

**Time zones.** Store UTC, show local. "10:00 in Lahore" is `05:00Z`. We always
send times with an offset (`+05:00`) and the API refuses times without one.

**Buffer.** `blocked_until = ends_at + buffer`. The buffer is travel/prep time and
is part of the clash check.

**Optimistic locking (`sequence`).** Every change bumps `sequence`. The edit
request must send the number it saw; if someone else changed the meeting
meanwhile, you get 409 instead of silently overwriting.

**Celery Beat.** A clock that puts a job on the queue every N seconds
(here: send due reminders every minute). The worker does the job.

**.ics files.** A plain-text calendar format every calendar app understands.
Open one in macOS Calendar to import a meeting.

## Phase 8 concepts

**Workflow orchestration.** A workflow is data (JSON), not code. The engine
reads the graph and decides what runs next. Changing an automation never needs a
deploy.

**Triggers, conditions, actions.** *When* (an event or a schedule), *if* (rules
that branch Yes / No / Missing), *then* (steps that change something).

**State machine.** A run moves running → waiting_for_approval → completed /
failed / cancelled; a step moves pending → waiting → completed / failed. Only
these moves are possible, so the screen always tells the truth.

**Idempotency.** Doing something twice has the same effect as doing it once. Step
rows are unique per run + node, and emails have a unique key per draft version,
so retries and duplicate jobs are harmless.

**Locks.** `FOR UPDATE SKIP LOCKED` lets many workers share one table of jobs:
each row is taken by exactly one worker; the others skip it.

**Retry policy with backoff.** Wait longer after each failure (30 s, 2 min,
10 min) so a short outage fixes itself; only retry errors that can get better.

**Version pinning.** A run keeps the definition it started with, so publishing
v3 never confuses a run that began on v2.

## Phase 9 concepts

**SQL aggregates.** `COUNT(*) FILTER (WHERE …)` counts several things in one
pass over the table. `date_trunc('week', created_at AT TIME ZONE 'Asia/Karachi')`
groups by local week, so a lead created Monday 01:00 in Lahore isn't counted in
last week.

**Previous period.** "30 days vs previous 30 days" = two time windows of the
same length. Change % = (now − before) ÷ before. When "before" is 0 there is no
percentage (division by zero), so the page says "no data".

**Caching.** Saving an answer for 30 seconds makes the dashboard fast when many
people open it. The key includes the person (scope) and the period.

**RBAC with custom roles.** Roles are just named sets of permissions. Code asks
"may this person do X?", never "is this person a manager?", so new roles need no
code changes.

**Magic bytes.** Every PNG starts with the same 8 bytes; JPEG and WebP too.
Checking them (instead of the file name or the browser's claim) stops someone
uploading a script disguised as an image.

**Cascading delete.** `ON DELETE CASCADE` lets PostgreSQL remove every row that
belongs to an organization in one transaction: all or nothing.

## Phase 10 concepts

**Import as a pipeline.** Big jobs are safer in steps: read the file, let a
person check the column matches, preview what will happen, then run it in the
background. Nothing is saved until the last step.

**Savepoints.** `db.begin_nested()` starts a mini-transaction inside the big one.
If one row fails, only that row is undone; the other rows stay.

**Resumable jobs.** The worker writes "processed 125 rows" in the same commit as
those 125 rows. If it crashes, the next run starts at row 126: no row twice.

**Debouncing.** The ⌘K box waits 200 ms after you stop typing before asking the
server, so typing "ahmed" sends one request, not five.

**Rules before AI.** "Reply to the customer" comes from a simple, testable rule.
The AI's suggestion is only shown when no rule fits, and it is labelled as AI.
