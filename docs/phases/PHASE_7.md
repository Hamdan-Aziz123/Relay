# Phase 7 — Calendar & meetings

_Status: Completed · Partly tested (2026-12-26)_

## What was added

**Backend**
- Migration `0007_calendar`: `calendar_settings`, `meetings`, `meeting_reminders`,
  `meeting_history`, row-level security, and an `EXCLUDE` constraint that makes
  double booking of a host impossible (buffer included, cancelled ignored).
- `calendar_service`: schedule, reschedule (keeps length), confirm, complete,
  cancel (reason required); working-hours check in the organization time zone;
  no meetings in the past; conflict check with a suggested free time; managers may
  override working hours; agents can only host their own meetings.
- Availability endpoint (busy blocks + free slots), .ics for one meeting and for a range.
- Reminders: email to customer (default 24 h before) and in-app to host (30 min before),
  sent by Celery Beat every minute, never twice.
- Customer emails (confirmation, new time, cancellation, reminder) from fixed
  templates, sent only after commit, through Mailpit in development. Can be switched off.
- Lead activity entries and outbox events (`meeting.scheduled/rescheduled/cancelled`)
  ready for the Phase 8 workflow engine.

**Frontend**
- `/calendar`: Month / Week / Day / Agenda, Today/prev/next, filter by salesperson
  (managers) and type, working hours shaded, click an empty hour to schedule,
  side lists Today / Pending confirmation / Recently rescheduled, Export .ics.
- Schedule dialog: lead search, type, host, date, time, length, live availability
  strip, conflict message with "Use 16:30 instead".
- Meeting drawer: details, reminders, history, Confirm / Reschedule / Mark completed /
  Cancel / download .ics.
- Lead page: **Schedule** button and **Meetings** tab.
- Settings → Integrations: Calendar card (working days/hours, buffer, default length,
  reminders, customer emails switch; Google/Outlook "Coming later").

## Tests

| Test | Where | Result |
|---|---|---|
| Migration up/down/up, constraint rejects overlap & buffer overlap, allows after cancel | PostgreSQL 16 in Claude's sandbox | Passed |
| `lib/tz.test.ts` (time-zone helpers) | Sandbox | 3/3 passed |
| `tests/test_ics_unit.py` | Sandbox | Passed |
| `tests/test_calendar.py` (10 tests incl. 6 parallel bookings → exactly one wins) | Your Mac, `make test` | Not yet run |

## Moved to later phases (honest list)

- Per-person availability rules and days off, extra attendees, .ics import,
  .ics attachments in emails → Phase 10.
- Google Calendar / Outlook sync → "Coming later" (needs paid/verified OAuth apps for production).
