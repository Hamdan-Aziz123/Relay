# Phase 0 — Set up your Mac for Relay

**Goal:** install the free tools Relay needs, check them with one script, and confirm
the decisions in `DECISIONS.md`. Nothing here changes your system settings except
installing these apps. You can do the steps in any order; the check script at the end
tells you what is still missing.

**Time:** about 1–2 hours, mostly waiting for downloads (~6 GB in total).

**Safety rules for this phase**
- Install only from the official websites listed below.
- Never paste passwords, API keys or tokens into the chat.
- No `sudo` commands are needed except what the official installers ask for themselves.
- We do **not** use Homebrew: it is ending support for Intel Macs in 2027.

---

## Step 1 — Know your Mac

1. Apple menu  → **About This Mac**. Note the model (for example "MacBook Pro, 16-inch, 2019") and the macOS version.
2. Apple menu  → **System Settings → General → Software Update**. Install the newest macOS your Mac offers.
   - 16-inch 2019 → up to macOS Tahoe 26.
   - 15-inch 2019 → up to macOS Sequoia 15.
   - Relay needs **macOS 15 or newer** (Docker Desktop's current requirement; Ollama needs 14+).

## Step 2 — Free disk space

Apple menu  → **System Settings → General → Storage**. You need **at least 40 GB free** (60 GB is comfortable):
Docker images 10–15 GB, AI models 2–7 GB, project dependencies about 3 GB.

## Step 3 — Git and Apple's command-line tools

Open **Terminal** (Applications → Utilities → Terminal) and run:

```bash
git --version
```

If macOS offers to install the "command line developer tools", click **Install** and wait.
Then tell git who you are (used only to label your commits):

```bash
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
```

## Step 4 — Docker Desktop (runs PostgreSQL, Redis, Mailpit and the backend)

1. Go to **docker.com → Products → Docker Desktop → Download for Mac – Intel Chip**.
   (Free for personal use and small businesses.)
2. Open the downloaded `Docker.dmg`, drag Docker to Applications, open it, accept the terms.
   You can skip signing in.
3. When it says **Engine running**, open **Settings (gear icon) → Resources**:
   - **Memory: 5 GB**
   - **CPUs: 4**
   - **Disk usage limit: 64 GB**
   Click **Apply & restart**.

*Why 5 GB?* Your Mac has 16 GB. Docker gets 5, the AI model about 3, your browser and
editor about 3, macOS about 4. That leaves a little room so the Mac doesn't slow down.

## Step 5 — Ollama (runs the AI model on your Mac)

1. Go to **ollama.com → Download → macOS**. Open the file and move Ollama to Applications.
2. Open Ollama. A llama icon appears in the menu bar: that means the AI server is running.
3. In Terminal, download the three models we will compare in Phase 5 (one-time, ~5.5 GB):

```bash
ollama pull llama3.2:3b     # ~2.0 GB — main candidate
ollama pull qwen3:4b        # ~2.5 GB — second candidate
ollama pull llama3.2:1b     # ~1.3 GB — small, fast model for development
ollama list
```

4. Quick test (takes 10–60 seconds the first time on an Intel CPU — that's normal):

```bash
ollama run llama3.2:3b "Reply with one word: ready"
```

*What just happened?* Ollama is the **runtime** (the program). `llama3.2:3b` is the
**model** (the downloaded "brain"). Relay's Python code will send text to Ollama at
`http://localhost:11434`, and Ollama runs the model on your CPU. After downloading,
this works offline and costs nothing.

## Step 6 — Node.js 22 LTS (runs the Next.js frontend)

1. Go to **nodejs.org → Download → LTS (v22)** and choose the **macOS Installer (.pkg)**.
2. Run the installer, then in a **new** Terminal window:

```bash
node --version    # should print v22.x.x
npm --version
```

## Step 7 — uv (manages Python for the backend)

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Close Terminal, open a new one, then run `uv --version`.
*What it does:* uv installs the exact Python version Relay uses (3.12) inside the project,
without touching the Python that came with your Mac.

## Step 8 — GitHub (free)

1. Create an account at **github.com** if you don't have one.
2. Click **New repository** → name it `relay` → **Public** → don't add a README → **Create**.
   (Public repositories get unlimited free automatic testing with GitHub Actions.)
3. Don't push anything yet. We'll connect the project in Phase 1.

## Step 9 — Run the environment check

In Terminal (the quotes matter because the folder name has a space):

```bash
cd "/Users/dev/Public/Relay project/relay"
bash scripts/check_env.sh
```

It prints PASS / WARN / FAIL for every item and saves `env-report.txt` in the project
folder. It is read-only: it never installs or changes anything.

- **FAIL** → fix that item (the line tells you how), then run the script again.
- **WARN** → read it; most are fine to continue with.
- When you're done, tell Claude **"env check done"**. Claude reads `env-report.txt`
  directly — no need to copy and paste.

## Step 10 — Confirm the decisions

Open `docs/DECISIONS.md`. Each decision has a recommended default. Reply with
**"use defaults"**, or name the ones you want changed.

---

## Phase 0 is complete when

- [ ] macOS is 15 or newer
- [ ] At least 40 GB free disk space
- [ ] git installed and name/email set
- [ ] Docker Desktop running with 5 GB memory, 4 CPUs
- [ ] Ollama running with `llama3.2:3b`, `qwen3:4b`, `llama3.2:1b` downloaded
- [ ] Node.js 22, npm and uv installed
- [ ] Empty public GitHub repository `relay` created
- [ ] `scripts/check_env.sh` shows 0 FAIL
- [ ] Decisions D1–D12 confirmed
