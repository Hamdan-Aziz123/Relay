# Relay demo guide

A 10-minute walk through Relay with the demo data. Everything runs on your Mac.

## 0. Prepare (once)

```bash
make reset        # deletes ALL local data (asks first)
make up           # starts the database, API, workers, Mailpit
make seed         # creates the demo; prints the logins and the password
make web          # frontend on http://localhost:3000
```

Open the Ollama app if you want live AI on new leads (the seed itself doesn't need it).

## 1. Overview (Ali Raza, Owner)

Sign in as `ali@skylinerealty.pk`. The dashboard shows 12 weeks of leads,
won value in PKR, pipeline, sources, **Next steps** and automation health.
Switch the period (7 days / 30 days / 12 months) and **Export**.

## 2. A new website inquiry

Open the public form (`/f/skyline-realty`) in a private window and send an
inquiry. Back in Relay: the bell shows it, the lead appears in **Leads**, and the
AI qualifies it (score, priority, summary). Send the *same email* again: no
duplicate, the inquiry is attached to the existing lead.

## 3. Pipeline

**CRM Pipeline**: drag a lead to *Proposal*, then to *Won*. Watch the dashboard
change. Drag one to *Lost*: Relay asks for the reason.

## 4. Inbox and AI drafts

**Inbox**: open a conversation with a customer reply. Click **Generate reply**,
edit the AI draft, then **Submit for approval**. Sign in as `omar@skylinerealty.pk` (Sales Manager)
and click **Approve & send**: the email appears in Mailpit (http://localhost:8025), never on the
real internet.

## 5. Calendar

**Calendar**: the week has site visits. Book another at the same time: Relay
warns about the conflict. Download the `.ics` file.

## 6. Automations and a failed run

**Automations → All runs**: the "Demo: always fails" run failed after 3 tries.
Open it to see each attempt and the error, then **Retry**. "Unhappy customer
escalation" shows runs where the AI read a negative message and raised the priority.

## 7. Import and search

**Leads → Import** `docs/samples/sample_leads_50.csv`: check the preview
(44 new, 3 repeated, 3 skipped), import, open the report. Press **⌘K** and type a
name.

## 8. Roles and isolation

Sign in as `bilal@skylinerealty.pk` (Sales Agent): only his leads, no settings
for the team. Sign in as `fatima@brightline.pk`: a different organization that
can't see any Skyline data. Paste a Skyline lead URL there: "not found".

## 9. Settings

Roles & Permissions (custom roles), Security (signed-in sessions, audit log),
Organization (logo), Profile (photo, notifications, daily summary email).
