# Two files to put in place yourself

Your Claude desktop app protects files that can run commands (a `Makefile` and
GitHub workflow files), so Claude can't write them into this folder remotely.
They are here with a `.txt` ending. Move them into place once — in Terminal:

```bash
cd "/Users/dev/Public/Relay project/relay"
mv to-install/Makefile.txt Makefile
mkdir -p .github/workflows
mv to-install/ci.yml.txt .github/workflows/ci.yml
rm to-install/README.md && rmdir to-install
```

Read them first if you like — both are plain text and commented:
- `Makefile.txt` — the `make up`, `make test`, … shortcuts.
- `ci.yml.txt` — the checks GitHub runs on every push.
