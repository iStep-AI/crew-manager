# iStep Crew Manager

**Run several AI agents like a small company: a task ledger, a daily "what needs me" sweep, and the rules that stop loops, duplicate work and unproven "done" claims.**

![One night, 8 tasks, 4 agents: the lead's sweep](assets/demo.png)

That picture is real output from `examples/night-shift.sh`: 8 tasks across 4 agents. A worker tried to close a task with "QA passed" and was refused. The sweep then lists the six things the lead must act on: an unanswered question, an unproven claim, a looping task, a stale one, a duplicate and an agent over budget.

This is the operating model iStep uses to run about ten agents every night, packaged so you can use it too.

## What's in it

- **crew-manager** skill: the ten management rules (each with its one-line reason), the ledger workflow, and a manager-round checklist. Triggers on "manage my agents", "delegate", "agent team", "orchestrate", "multi-agent".
- **brief-check** skill: write and lint the brief you hand to a worker. Triggers on "write a brief for", "hand this off", "delegate this task".
- `scripts/crew.py`: a file-based ledger (`.crew/ledger.json` plus an append-only `events.jsonl`). Commands: `init add start note handoff escalate answer wait resume done fail status sweep children show spend`.
- `scripts/brief_check.py`: lints a brief for exact branch + head commit, an acceptance line, MUST-NOT-CHANGE examples, a tests statement, open "A or B?" choices, size and local paths. `--repo` also checks the sha is still the branch head.

No server, no database, no framework. Python 3.9+ standard library only. Works with Claude Code, OpenClaw, or any agent that can run a shell command.

## Install

**Claude Code**

```
/plugin marketplace add iStep-AI/crew-manager
/plugin install crew-manager@istep-crew-manager
```

**Claude.ai** (code execution on): download `crew-manager.zip` (and `brief-check.zip` if you want the linter on its own) from the [latest release](https://github.com/iStep-AI/crew-manager/releases/latest). Go to Settings, Capabilities, Skills, Upload skill.

**OpenClaw / ClawHub**

```
clawhub install @istep/crew-manager
clawhub install @istep/brief-check
```

**Any agent that reads skills** (`npx skills`):

```
npx skills add iStep-AI/crew-manager
```

Or just copy `skills/crew-manager` into your agent's skills folder.

## Try it

Ask your agent: "I run four agents overnight and they keep looping. Help me manage them." Or run the demo yourself:

```
examples/night-shift.sh            # simulates a night in a temp folder and prints every command
python3 skills/brief-check/scripts/brief_check.py examples/briefs/bad-brief.md    # FAIL, 7 reasons
python3 skills/brief-check/scripts/brief_check.py examples/briefs/good-brief.md   # PASS
```

Everyday use:

```
python3 skills/crew-manager/scripts/crew.py init        # full path once...
alias crew.py="python3 skills/crew-manager/scripts/crew.py"   # ...then this shorthand
crew.py add --title "Fix login redirect" --assignee sam --spec-file brief.md --gate
crew.py start T1
crew.py note T1 "reproduced" --evidence "pytest tests/test_login.py: 1 failed (expected)"
crew.py done T1 --evidence "QA passed"                  # REFUSED: a claim is not proof
crew.py done T1 --evidence "pytest -q: 14 passed; opened /login on iPhone size, redirect ok"
crew.py sweep                                          # run every ~20 minutes
```

## The rules, short

1. Done means seen working: no proof, no close.
2. Brief gate: exact branch and head, MUST-NOT-CHANGE examples, tests policy, decisions made, small, inline.
3. One review per change; security only for payments, auth, secrets, public code; low findings go in a "Later" list.
4. Spot loops: split, give exact files, or reassign. Never resend unchanged.
5. Escalations never wait.
6. Urgent work for a busy worker is a child of what it is doing now.
7. Waiting on a date or a human is not in progress: deadline, or ask once with "my pick".
8. Tests on main are the contract.
9. Read the parent's other children before a handoff.
10. Cheap models for grunt work, strong model for judgment; track spend per agent.

## How the detectors decide

- **Escalated**: any unanswered escalation, at any age.
- **Looping**: sessions (`start`) plus notes without `--evidence`, since the last evidence, handoff or answer. Default 3. The lead's own notes do not count.
- **Stale**: in progress with no activity (including refused closes) for 180 minutes. Waiting and not-yet-started tasks are never stale.
- **Duplicate**: two open tasks under the same parent with near-identical titles (similarity 0.85 after dropping filler words).
- **Waiting on human**: no deadline, or deadline passed. A future deadline stays quiet.
- **Unproven claim**: a refused `done` with no evidence note since.
- **Spend**: an agent over its daily budget in `.crew/config.json`.

Thresholds live in `.crew/config.json`.

## Privacy

Everything is local files in `.crew/` and your own agent session. No network calls, no telemetry. The ledger holds whatever you type into it, so keep secrets and personal data out of briefs and notes. Add `.crew/` to `.gitignore` if the project is public.

## Limits

- It does not run your agents or send messages; it keeps the books and tells the lead what to do. You (or your agent) run the commands.
- Evidence is checked for being a real reference, not for being true. The lead still opens the output.
- Duplicate detection is title similarity only. Loop detection is a proxy: sessions and notes with no evidence.
- The brief linter is a pattern check; it cannot tell whether your MUST-NOT-CHANGE examples are good ones.
- Windows: should work (no POSIX-only calls except an optional file lock), but only tested on macOS.
- Single ledger folder; two leads writing at once rely on a file lock on macOS and Linux.

## Tests

```
python3 -m unittest discover tests      # offline, about 25 seconds
```

MIT licensed. **Built by [iStep](https://istep.dev).** Want iStep to set this up for your team? https://istep.dev/book?ref=istep-crew-manager
