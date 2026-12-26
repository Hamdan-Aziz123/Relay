# Workflow engine (Phase 8)

Relay's automations are small graphs: **one trigger → steps → branches**. You draw
them in the builder (Automations → a workflow); the backend runs them in the
Celery worker. This page explains how it works and why it is safe.

## 1. What a workflow is

```json
{
  "nodes": [
    {"id": "n1", "type": "trigger.lead_created", "position": {"x": 40, "y": 200}, "config": {}},
    {"id": "n2", "type": "ai.qualify_lead",      "position": {"x": 320, "y": 200}, "config": {}},
    {"id": "n3", "type": "condition.check",      "position": {"x": 600, "y": 200},
     "config": {"match": "all", "rules": [{"field": "score", "operator": "gte", "value": 60}]}}
  ],
  "edges": [
    {"id": "e1", "source": "n1", "target": "n2", "handle": "out"},
    {"id": "e2", "source": "n2", "target": "n3", "handle": "out"}
  ]
}
```

- Every node type is registered once in `backend/app/workflows/registry.py`
  with a Pydantic model for its settings and a list of form fields.
  `GET /api/v1/workflows/node-types` sends that list to the builder, so the
  builder's settings panel and the engine can never disagree.
- `handle` says which output an edge leaves from: `out`, or `yes` / `no` /
  `missing` (condition), or `approved` / `rejected` (approval).

## 2. Node types

| Group | Type | What it does |
|---|---|---|
| Triggers | New lead created · New inquiry received · Customer email received · Meeting scheduled · Lead stage changed · Lead priority changed | Listen to the outbox events Relay already writes |
| | On a schedule | Hourly or daily (organization time zone); one run per matching lead (max 200) |
| Conditions | If / else | 1–5 rules on score, priority, budget, intent, stage, city, source, sentiment, days since contact, "has …"; all / any; **Yes / No / Missing** |
| AI | Qualify lead · Analyse sentiment · Summarise conversation · Write reply draft | Queue an AI job and wait for it (reuses a job that is already running) |
| Actions | Assign lead (person or round-robin group) · Send approved email · Notify team · Add note · Move to stage · Set priority | Change the lead, always with a timeline entry |
| Flow | Human approval · Wait | Pause until a person decides / until a time |
| Developer | Demo: fail on purpose | Practise retries (hidden in production) |

Text fields can use placeholders such as `{{lead.name}}`, `{{lead.score}}`.
They are filled from a fixed list; no code is ever run (no `eval`, no templates).

## 3. Saving, validating, versions

```
 edit in builder ──autosave──▶ workflows.draft_definition   (nothing runs from a draft)
                                    │  Activate (only if 0 errors)
                                    ▼
                          workflow_versions  v1, v2, v3 …   (frozen copies)
                                    │  a trigger fires
                                    ▼
                          workflow_runs.definition          (copied into the run)
```

Validation (`validation.py`) runs on every save and blocks activation when it
finds an **error**: no trigger / two triggers, something leading into the
trigger, a loop, a step not connected to the trigger, wrong handle, invalid
settings, and "Send approved email" without "Write reply draft" and a
"Human approval" before it on *every* path. An unconnected branch is only a
**warning** (the run just ends there).

**Version pinning:** a run copies its definition when it starts, so publishing a
new version never changes a run that is already going.

## 4. How a run executes

```
 outbox event ─▶ dispatcher (every 5 s) ─▶ engine.on_event
                                              │ matching active workflows
                                              ▼
                     workflow_runs (UNIQUE workflow+lead+event) + trigger step
                                              │ next nodes
                                              ▼
           workflow_step_runs (UNIQUE run+node) ─▶ Celery "workflows.execute_step"
                                              │
                    ┌─────────────────────────┼───────────────────────────┐
                    ▼                         ▼                           ▼
                completed                  waiting                      failed
        save output, create next   check again later (AI job,   retryable? try again after
        steps (by handle)          approval, wait step)          30 s / 2 min / 10 min,
                                                                 else the run fails
```

`execute_step` does everything for one step in **one transaction**:

1. `SELECT … FOR UPDATE SKIP LOCKED` on the step row: two workers can never run
   the same step; a second copy of the job simply finds nothing to do.
2. Run the node inside a savepoint. If it raises, its changes are rolled back
   and only the failure is recorded.
3. Save the result and create the next steps; commit; queue the next jobs.

If the worker crashes half-way, nothing was committed: the step is still
`pending` and Celery Beat's `workflows.tick` (every 15 s) queues it again.

## 5. Retries and failures

- Each step has `attempt` and `max_attempts` (3). Retryable errors (AI down, a
  crash, the demo step) wait 30 s, then 2 min, then 10 min.
- Permanent errors (no email address, draft not approved, …) fail at once.
- A failed run shows **what went wrong** in plain words (`ERROR_HELP` in
  `workflow_service.py`), the error code (e.g. `EMAIL_PROVIDER_TIMEOUT`),
  every attempt, and technical details for Admins and the Owner only.
- **Retry from failed step** (`POST /workflow-runs/{id}/retry`) resets only the
  failed step(s). Finished steps are never run again; the attempt history stays.
- **Cancel** stops steps that haven't run and withdraws a draft that was waiting
  for approval. Finished steps are not undone.

## 6. Emails are sent exactly once

The workflow never talks to the mail server itself.

1. "Write reply draft" creates an AI draft (status `draft`).
2. "Human approval" submits it; a manager approves it on the run page or in the Inbox.
3. Approving creates **one** `outbound_emails` row with the idempotency key
   `draft:<id>:v<version>` (UNIQUE in the database). The email worker sends it
   (3 attempts) and never resends a row whose outcome is unknown.
4. "Send approved email" only reports what happened to that row. Retrying the
   run puts the **same** row back in the queue, so a second email is impossible.

Demo: Settings → Integrations → *Simulate email outage* makes every attempt fail
with a timeout (development only). The run fails with `EMAIL_PROVIDER_TIMEOUT`,
attempt 3 of 3. Turn the switch off, press Retry: exactly one email in Mailpit.

## 7. Loops between workflows

Events written by a workflow step carry `_origin` (workflow id, run id, depth).
A workflow never starts from its own events, and chains of workflows stop after
3 levels. A run has at most 50 steps.

## 8. Test runs

**Test** in the builder runs the *draft* against a real lead, immediately, in the
request. Conditions read real data; AI, emails, notes, assignments and approvals
are **not** done: each step reports what it *would* do. Test runs are marked
`is_test` and hidden from the normal run list.

## 9. Permissions

| Who | Can |
|---|---|
| Owner, Admin (`workflows.manage`) | Create, edit, test, activate, delete workflows; manage assignment groups |
| + Sales Manager (`workflows.view_runs`, `workflows.retry`) | See workflows and runs, retry / cancel runs, approve steps whose approver role allows it |
| Sales Agent | Nothing in Automations (their leads still get the results) |

## 10. Files

`backend/app/workflows/` (engine), `backend/app/services/workflow_service.py`
(API rules), `backend/app/api/routes/workflows.py`, migration `0008_workflows`,
`frontend/src/components/automations/` (list, builder, run page),
`frontend/src/lib/workflow-graph.ts` (builder geometry and connection rules).
