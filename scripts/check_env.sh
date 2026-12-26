#!/usr/bin/env bash
# =============================================================================
# Relay — Phase 0 environment check
#
# WHAT IT DOES : Reads information about your Mac and the tools Relay needs,
#                then prints PASS / WARN / FAIL for each item.
# WHAT IT NEVER DOES : install, update, delete or change anything.
#                No sudo. No network calls except to your own computer
#                (localhost) to see whether Ollama is running.
# OUTPUT       : printed on screen AND saved to relay/env-report.txt
#                (that file is git-ignored; it contains machine info only,
#                no passwords or keys).
#
# HOW TO RUN   : cd "path/to/Relay project/relay"
#                bash scripts/check_env.sh
#
# Written for macOS's built-in bash 3.2 (no bash-4-only features).
# =============================================================================

set -u

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
REPORT="$PROJECT_DIR/env-report.txt"

PASS_COUNT=0
WARN_COUNT=0
FAIL_COUNT=0

# Write every line both to the screen and to the report file.
: > "$REPORT"
out() { printf '%s\n' "$*" | tee -a "$REPORT"; }

pass() { PASS_COUNT=$((PASS_COUNT + 1)); out "  [PASS] $*"; }
warn() { WARN_COUNT=$((WARN_COUNT + 1)); out "  [WARN] $*"; }
fail() { FAIL_COUNT=$((FAIL_COUNT + 1)); out "  [FAIL] $*"; }
info() { out "         $*"; }
section() { out ""; out "== $* =="; }

has() { command -v "$1" >/dev/null 2>&1; }

# major version number from strings like "v22.11.0" or "15.7.1"
major_of() { printf '%s' "$1" | sed -E 's/^[^0-9]*([0-9]+).*/\1/'; }

out "Relay environment check"
out "Generated: $(date '+%Y-%m-%d %H:%M:%S %Z')"
out "Project folder: $PROJECT_DIR"

# -----------------------------------------------------------------------------
section "1. Operating system and hardware"
# -----------------------------------------------------------------------------
OS_NAME="$(uname -s)"
ARCH="$(uname -m)"
if [ "$OS_NAME" != "Darwin" ]; then
  warn "This is not macOS ($OS_NAME). The checks below are written for your Mac."
  info "If you are seeing this on your Mac, please tell me — something is wrong."
fi

if has sw_vers; then
  MACOS_VER="$(sw_vers -productVersion 2>/dev/null)"
  MACOS_MAJOR="$(major_of "$MACOS_VER")"
  info "macOS version: $MACOS_VER"
  if [ "$MACOS_MAJOR" -ge 15 ] 2>/dev/null; then
    pass "macOS $MACOS_VER is new enough for Docker Desktop (needs 15 or newer today) and Ollama (needs 14 or newer)."
  elif [ "$MACOS_MAJOR" -eq 14 ] 2>/dev/null; then
    warn "macOS 14 works for Ollama, but current Docker Desktop needs macOS 15 or newer. Update macOS if your Mac allows."
  else
    fail "macOS $MACOS_VER is too old for Ollama (needs 14+) and Docker Desktop (needs 15+). Update macOS first."
  fi
fi

info "CPU architecture: $ARCH"
if [ "$ARCH" = "x86_64" ]; then
  pass "Intel (x86_64) — matches the plan (CPU-only AI, Intel Docker build)."
elif [ "$ARCH" = "arm64" ]; then
  warn "Apple silicon detected — the plan still works (and AI will be faster). Use the Apple-chip Docker build."
fi

if has sysctl; then
  CPU_NAME="$(sysctl -n machdep.cpu.brand_string 2>/dev/null)"
  CPU_CORES="$(sysctl -n hw.physicalcpu 2>/dev/null)"
  MEM_BYTES="$(sysctl -n hw.memsize 2>/dev/null)"
  MODEL_ID="$(sysctl -n hw.model 2>/dev/null)"
  [ -n "$CPU_NAME" ] && info "CPU: $CPU_NAME ($CPU_CORES physical cores)"
  if [ -n "$MEM_BYTES" ]; then
    MEM_GB=$((MEM_BYTES / 1073741824))
    info "RAM: ${MEM_GB} GB"
    if [ "$MEM_GB" -ge 16 ]; then
      pass "16 GB RAM or more — enough if Docker is capped at 5 GB and we use a 3B model."
    else
      warn "Less than 16 GB RAM — we will use the smallest AI model (1B) and fewer containers."
    fi
  fi
  if [ -n "$MODEL_ID" ]; then
    info "Mac model identifier: $MODEL_ID"
    case "$MODEL_ID" in
      MacBookPro16,1|MacBookPro16,4)
        info "This is a 16-inch MacBook Pro (2019). Its last macOS is Tahoe 26." ;;
      MacBookPro15,1|MacBookPro15,3)
        info "This is a 15-inch MacBook Pro (2018/2019). Its last macOS is Sequoia 15."
        info "Docker Desktop will likely stop supporting it when macOS 28 ships (expected around Sept 2027)." ;;
      *)
        info "Model not in my list — just tell me the model shown in Apple menu > About This Mac." ;;
    esac
  fi
fi

# -----------------------------------------------------------------------------
section "2. Disk space"
# -----------------------------------------------------------------------------
FREE_KB="$(df -k "$HOME" 2>/dev/null | awk 'NR==2 {print $4}')"
if [ -n "$FREE_KB" ]; then
  FREE_GB=$((FREE_KB / 1048576))
  info "Free space on your home disk: ${FREE_GB} GB"
  if [ "$FREE_GB" -ge 60 ]; then
    pass "60 GB or more free — comfortable."
  elif [ "$FREE_GB" -ge 40 ]; then
    pass "40 GB or more free — enough (60 GB is more comfortable)."
  else
    fail "Less than 40 GB free. Docker images, AI models and dependencies need about 40 GB. Free some space first."
  fi
fi

# -----------------------------------------------------------------------------
section "3. Git"
# -----------------------------------------------------------------------------
if has git; then
  pass "git installed: $(git --version 2>/dev/null)"
  GIT_NAME="$(git config --global user.name 2>/dev/null)"
  GIT_EMAIL="$(git config --global user.email 2>/dev/null)"
  if [ -n "$GIT_NAME" ] && [ -n "$GIT_EMAIL" ]; then
    pass "git identity set (name and email are configured)."
  else
    warn "git name/email not set. Run:  git config --global user.name \"Your Name\"  and  git config --global user.email \"you@example.com\""
  fi
else
  fail "git not found. Run:  xcode-select --install  (installs Apple's Command Line Tools, which include git)."
fi

# -----------------------------------------------------------------------------
section "4. Docker Desktop"
# -----------------------------------------------------------------------------
if has docker; then
  pass "docker installed: $(docker --version 2>/dev/null)"
  if docker compose version >/dev/null 2>&1; then
    pass "docker compose available: $(docker compose version 2>/dev/null)"
  else
    fail "'docker compose' not available. Update Docker Desktop."
  fi
  if docker info >/dev/null 2>&1; then
    pass "Docker is running."
    DOCKER_MEM="$(docker info --format '{{.MemTotal}}' 2>/dev/null)"
    DOCKER_CPUS="$(docker info --format '{{.NCPU}}' 2>/dev/null)"
    if [ -n "$DOCKER_MEM" ]; then
      DOCKER_MEM_GB=$((DOCKER_MEM / 1073741824))
      info "Docker memory limit: about ${DOCKER_MEM_GB} GB, CPUs: ${DOCKER_CPUS}"
      if [ "$DOCKER_MEM_GB" -ge 4 ] && [ "$DOCKER_MEM_GB" -le 6 ]; then
        pass "Docker memory is in the recommended 4–6 GB range."
      elif [ "$DOCKER_MEM_GB" -lt 4 ]; then
        warn "Docker memory is below 4 GB. Set it to 5 GB in Docker Desktop > Settings > Resources."
      else
        warn "Docker memory is above 6 GB. Lower it to 5 GB so Ollama and your browser have room."
      fi
    fi
  else
    warn "Docker is installed but not running. Open the Docker Desktop app, wait until it says 'running', then run this check again."
  fi
else
  fail "Docker not found. Install 'Docker Desktop for Mac with Intel chip' from docker.com."
fi

# -----------------------------------------------------------------------------
section "5. Node.js and npm (for the Next.js frontend)"
# -----------------------------------------------------------------------------
if has node; then
  NODE_VER="$(node --version 2>/dev/null)"
  NODE_MAJOR="$(major_of "$NODE_VER")"
  if [ "$NODE_MAJOR" -ge 22 ] 2>/dev/null; then
    pass "Node.js $NODE_VER (22 or newer)."
  elif [ "$NODE_MAJOR" -ge 20 ] 2>/dev/null; then
    warn "Node.js $NODE_VER works, but please install Node 22 LTS from nodejs.org."
  else
    fail "Node.js $NODE_VER is too old. Install Node 22 LTS from nodejs.org."
  fi
  if has npm; then pass "npm $(npm --version 2>/dev/null)"; else fail "npm not found (it normally comes with Node.js)."; fi
else
  fail "Node.js not found. Install Node 22 LTS (macOS installer) from nodejs.org."
fi

# -----------------------------------------------------------------------------
section "6. uv (Python manager for the backend)"
# -----------------------------------------------------------------------------
if has uv; then
  pass "uv installed: $(uv --version 2>/dev/null)"
else
  fail "uv not found. Install with:  curl -LsSf https://astral.sh/uv/install.sh | sh   (then open a new Terminal window)"
fi
if has python3; then
  info "System python3: $(python3 --version 2>&1) (not used directly; uv manages Relay's Python 3.12)"
fi

# -----------------------------------------------------------------------------
section "7. Ollama (local AI runtime)"
# -----------------------------------------------------------------------------
if has ollama; then
  pass "ollama installed: $(ollama --version 2>/dev/null | head -1)"
  if has curl && curl -s --max-time 3 http://localhost:11434/api/version >/dev/null 2>&1; then
    pass "Ollama server is running on http://localhost:11434"
    MODELS="$(ollama list 2>/dev/null)"
    info "Downloaded models:"
    printf '%s\n' "$MODELS" | sed 's/^/           /' | tee -a "$REPORT" >/dev/null
    printf '%s\n' "$MODELS" | sed 's/^/           /'
    for M in "llama3.2:3b" "qwen3:4b" "llama3.2:1b"; do
      if printf '%s' "$MODELS" | grep -q "^$M"; then
        pass "model $M is downloaded"
      else
        warn "model $M not downloaded yet. Run:  ollama pull $M"
      fi
    done
  else
    warn "Ollama is installed but not running. Open the Ollama app (llama icon in the menu bar), then re-run."
  fi
else
  fail "Ollama not found. Install it from ollama.com (needs macOS 14 or newer)."
fi

# -----------------------------------------------------------------------------
section "8. Ports Relay will use (should be free)"
# -----------------------------------------------------------------------------
# 3000 Next.js, 8000 FastAPI, 5432 PostgreSQL, 6379 Redis,
# 1025 Mailpit SMTP, 8025 Mailpit web inbox. 11434 is Ollama (expected busy).
if has lsof; then
  for P in 3000 8000 5432 6379 1025 8025; do
    USER_OF_PORT="$(lsof -nP -iTCP:"$P" -sTCP:LISTEN 2>/dev/null | awk 'NR==2 {print $1}')"
    if [ -z "$USER_OF_PORT" ]; then
      pass "port $P is free"
    else
      warn "port $P is already used by '$USER_OF_PORT'. Stop that program, or tell me and I'll change Relay's port."
    fi
  done
else
  info "lsof not available — skipping port checks."
fi

# -----------------------------------------------------------------------------
section "9. Homebrew (information only)"
# -----------------------------------------------------------------------------
if has brew; then
  info "Homebrew is installed. That's fine, but the plan doesn't depend on it:"
  info "Homebrew moved Intel Macs to its lowest support tier in Sept 2026 and plans to stop running on them around Sept 2027."
else
  info "Homebrew not installed — good, the plan doesn't need it."
fi

# -----------------------------------------------------------------------------
section "Summary"
# -----------------------------------------------------------------------------
out "  PASS: $PASS_COUNT   WARN: $WARN_COUNT   FAIL: $FAIL_COUNT"
if [ "$FAIL_COUNT" -eq 0 ] && [ "$WARN_COUNT" -eq 0 ]; then
  out "  Everything is ready for Phase 1."
elif [ "$FAIL_COUNT" -eq 0 ]; then
  out "  Ready for Phase 1 after reviewing the warnings above."
else
  out "  Fix the FAIL items above, then run this script again."
fi
out ""
out "Report saved to: $REPORT"
out "Tell Claude 'env check done' — it can read this report directly from the project folder."
