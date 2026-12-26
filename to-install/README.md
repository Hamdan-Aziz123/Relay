# A file to put in place yourself

Your Claude desktop app protects files that can run commands (like the
`Makefile`), so Claude can't overwrite it remotely. The new version is here as
`Makefile.txt`. It adds one shortcut: `make seed` (demo data). Move it into
place once — in Terminal, inside the relay folder:

```bash
mv to-install/Makefile.txt Makefile
```

Read it first if you like: it's plain text. The only change is the `seed:` block.
