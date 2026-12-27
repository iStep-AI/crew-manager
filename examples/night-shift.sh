#!/usr/bin/env bash
# Simulates one night with a fake clock: 8 tasks, 4 agents (dana, sam, pat, rex).
# Usage: examples/night-shift.sh [scratch-dir]      (default: a fresh temp dir; never deletes anything,
#        and refuses a folder that already has a .crew in it)
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
CREW=(python3 "$HERE/../skills/crew-manager/scripts/crew.py")
if [ $# -ge 1 ]; then
  WORK="$1"
  if [ -e "$WORK/.crew" ]; then
    echo "refusing to run: \"$WORK/.crew\" already exists (it could be a real ledger). Pass another folder, or no argument for a fresh temp dir." >&2
    exit 1
  fi
  mkdir -p "$WORK" || exit 2
else
  WORK="$(mktemp -d)" || exit 2
fi
cd "$WORK" || exit 2
export CREW_DIR="$WORK/.crew"
at() { export CREW_NOW="2026-12-26T$1:00-05:00"; [ -n "${2:-}" ] && export CREW_NOW="2026-12-27T$1:00-05:00"; }
run() { echo "\$ crew.py $*"; "${CREW[@]}" "$@"; echo "(exit $?)"; echo; }

at 22:00
"${CREW[@]}" init >/dev/null
python3 - <<PY
import json,os
p=os.path.join(os.environ["CREW_DIR"],"config.json"); c=json.load(open(p)); c["budgets"]={"sam":5.0}; json.dump(c,open(p,"w"),indent=2)
PY
run add --title "Launch week prep" --assignee dana --priority high
run add --title "Build CSV export for invoices" --assignee dana --parent T1
run add --title "Fix login redirect on mobile" --assignee sam --parent T1 --priority high
run add --title "Pick payment retry policy" --assignee pat --parent T1
run add --title "Update pricing page copy" --assignee rex --parent T1
run add --title "Summarize competitor pricing" --assignee pat --parent T1
run add --title "Summarize competitor pricing page" --assignee dana --parent T1
run add --title "Connect shop account (needs owner sign-in)" --assignee rex --parent T1

at 22:10; "${CREW[@]}" start T2 >/dev/null; "${CREW[@]}" start T6 >/dev/null
at 22:20; "${CREW[@]}" start T3 >/dev/null
at 22:30; "${CREW[@]}" start T4 >/dev/null; "${CREW[@]}" start T5 >/dev/null
at 22:50; "${CREW[@]}" note T3 "out of turns, retrying" >/dev/null
at 23:30; "${CREW[@]}" start T3 >/dev/null
at 23:50; "${CREW[@]}" escalate T4 --question "Retry failed payments 3 times or 5? Both pass tests; which one do we ship?" >/dev/null
at 00:10 next; "${CREW[@]}" note T3 "still reproducing" >/dev/null
at 00:30 next; "${CREW[@]}" note T2 "export written" --evidence "pytest tests/test_export.py: 9 passed; opened out.csv, 120 rows" >/dev/null
"${CREW[@]}" done T2 --evidence "pytest tests/test_export.py: 9 passed; opened out.csv, 120 rows" >/dev/null
at 01:00 next; "${CREW[@]}" start T3 >/dev/null
at 01:15 next
run done T5 --evidence "QA passed"
at 01:30 next
run wait T8 --on "shop owner" --reason "needs a human sign-in" --deadline 2026-12-28
"${CREW[@]}" spend sam 7.40 --task T3 --model big-model >/dev/null
"${CREW[@]}" spend pat 0.60 --task T6 --model small-model >/dev/null
"${CREW[@]}" spend dana 1.10 --task T2 --model big-model >/dev/null

at 02:30 next
echo "=================== LEAD'S MORNING ROUND (02:30) ==================="
run sweep
run status
run children T1
run spend --report
