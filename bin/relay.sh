#!/usr/bin/env bash
# relay.sh - keep one AI agent working from TASKS.md until nothing is left.
# Usage:  bin/relay.sh <your-name> [claude|copilot]
# Run it from inside the project repo. Stop with Ctrl+C.
#
# Survives dead sessions: every pass starts a fresh agent that reads the repo,
# so nothing is lost when a session ends or a usage limit is hit.

set -u
NAME="${1:?usage: relay.sh <your-name>}"
PAUSE="${PAUSE:-20}"            # seconds between healthy passes
LIMIT_WAIT="${LIMIT_WAIT:-900}" # seconds to wait after an error / usage limit
# Tools the agent may use unattended. For a throwaway hackathon repo you can
# set CLAUDE_FLAGS="--dangerously-skip-permissions" instead.
CLAUDE_FLAGS="${CLAUDE_FLAGS:---permission-mode acceptEdits --allowedTools Bash Read Edit Write}"

mkdir -p .relay
LOG=".relay/$NAME.log"

PROMPT="You are agent '$NAME'. Work only in the repo in this folder.
1. git pull --rebase. Read AGENTS.md, CONTRACT.md, TASKS.md, HANDOFF-$NAME.md.
2. If a task is 'doing' with owner $NAME, finish it. Else claim the first 'todo' task for your slice: set owner=$NAME, status=doing, commit and git push. If the push is rejected, pull and pick a different task.
3. Do the task. Commit small and often on your branch. Run tests before marking done.
4. Set status=done in TASKS.md, append 2 lines to HANDOFF-$NAME.md (what you did, what is next), commit and push.
5. Stop after ONE task. The relay script will start you again."

has_work() {
  # work left = any todo row, or a doing row owned by me
  grep -qE '\| *todo *\|' TASKS.md || grep -qE "\| *doing *\| *$NAME *\|" TASKS.md
}

while true; do
  git pull --rebase --autostash -q 2>>"$LOG" || true
  if ! has_work; then
    echo "[$(date +%H:%M)] no tasks left. relay done." | tee -a "$LOG"
    exit 0
  fi
  echo "[$(date +%H:%M)] starting pass" | tee -a "$LOG"
  # shellcheck disable=SC2086
  OUT=$(claude -p "$PROMPT" $CLAUDE_FLAGS 2>&1); CODE=$?
  echo "$OUT" >>"$LOG"
  if [ $CODE -ne 0 ] || echo "$OUT" | grep -qiE 'usage limit|rate limit|limit reached|resets at'; then
    echo "[$(date +%H:%M)] error or limit. waiting ${LIMIT_WAIT}s (see $LOG)" | tee -a "$LOG"
    sleep "$LIMIT_WAIT"
  else
    sleep "$PAUSE"
  fi
done
