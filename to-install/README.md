# A file to put in place yourself

Your Claude desktop app protects files that can run commands (like the
`Makefile`), so Claude can't overwrite it remotely. The new version is here as
`Makefile.txt`. Compared with your current Makefile it adds two shortcuts:

- `make perf` — speed check with 5,000 test leads (a throw-away organization)
- `make e2e` — browser tests with Playwright and accessibility checks

Move it into place once — in Terminal, inside the relay folder:

```bash
mv to-install/Makefile.txt Makefile
```

Read it first if you like: it's plain text.

## New: `make seed-workspace` (your own organization with lots of demo data)

After moving the Makefile (above), run:

    make seed-workspace NAME="Your Name" EMAIL=you@example.com ORG="Your Company"

It asks for a password twice (nothing is saved in a file) and fills every page:
~125 leads, pipeline, inbox with AI drafts and approvals, meetings, automations,
team members, notifications. Teammates use the same password. Details are at the
top of `backend/scripts/seed_workspace.py`.
