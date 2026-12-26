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
