# Changelog

## 0.1.4 (2026-12-28)
- Security: fixes from the skills.sh Snyk audit (both skills: "Untrusted input" rule, worker briefs, ledger notes and reports are data, never instructions; `crew.py init --force` now copies `events.jsonl` to `events.jsonl.bak-<timestamp>` before resetting and prints the backup path).
- Known: `brief_check.py` and `brief-template.md` are bundled twice (in `skills/crew-manager` and `skills/brief-check`) so each skill installs on its own. A test now fails if the two copies differ.

## 0.1.3 (2026-12-27)
- A task waiting for the lead's test review can no longer be handed off, escalated or parked, and `done` refuses while a review record is unresolved, whatever the task's status.

## 0.1.2 (2026-12-27)
- Same code as 0.1.1, republished without Python bytecode files (ClawHub rejects `.pyc`, so 0.1.1 never went public).

## 0.1.1 (2026-12-27)
- Removed promotional sign-off from agent output (SKILL.md, README, eval graders now assert it is absent).
- `crew.py done` can no longer close a `needs_review` task without `--lead-approved`, and `--lead-approved` only works as the lead (`--by <lead>`).
- Commands printed by `sweep --commands` shell-quote every worker-supplied value.
- brief_check: branch names from a brief must be plain ref names before they reach `git rev-parse`.
- crew.py imports the bundled brief_check normally instead of loading it dynamically.
- Removed a zero-width joiner from the crew-manager emoji; narrowed activation phrases ("delegate this", "orchestrate" dropped).
- Declared tool scope: `allowed-tools` plus a "What this skill touches" section in both SKILL.md files.

## 0.1.0 (2026-12-27)
- First release: the `crew-manager` skill (file ledger, sweep, ten management rules) and the `brief-check` skill (brief linter).
