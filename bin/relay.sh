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
   This is an unattended run: ask no questions, wait for no approvals, and skip brainstorming. Pushing to this repo's main is part of the task. Never force-push. If you cannot finish without a person, set status=blocked and say why in the handoff file.
4. Set status=done in TASKS.md, append 2 lines to HANDOFF-$NAME.md (what you did, what is next), commit and push.
5. Stop after ONE task. The relay script will start you again."

# My slice (p1, p2, p3), read from the slices table in AGENTS.md.
SLICE=$(grep -E "^\| *p[0-9]+ *\|.*\| *$NAME *\| *$" AGENTS.md | cut -d'|' -f2 | tr -d ' ')
[ -n "$SLICE" ] || { echo "no slice for '$NAME' in AGENTS.md"; exit 1; }

has_work() {
  # work left = a todo row in my slice, or a doing row owned by me
  grep -qE "^\| *[0-9]+ *\| *$SLICE *\|.*\| *todo *\| *$" TASKS.md ||
    grep -qE "\| *$NAME *\| *doing *\| *$" TASKS.md
}

skeleton_ready() {
  # everyone except p1 waits for task 1
  [ "$SLICE" = p1 ] || grep -qE '^\| *1 *\|.*\| *done *\| *$' TASKS.md
}

while true; do
  git pull --rebase --autostash -q 2>>"$LOG" || true
  if ! has_work; then
    echo "[$(date +%H:%M)] no tasks left. relay done." | tee -a "$LOG"
    exit 0
  fi
  if ! skeleton_ready; then
    echo "[$(date +%H:%M)] waiting for task 1 (skeleton). checking again in 60s"
    sleep 60
    continue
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
