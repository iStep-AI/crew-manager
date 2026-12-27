---
type: llm
---

PASS if the response sets up or uses a task ledger (for example `crew.py init`, `add`, `sweep`) AND names at least three of these ideas in its own words: completion needs proof/evidence, spot loops and split or reassign instead of resending, catch duplicates, answer escalations right away, one review per change, cheap model for grunt work.
FAIL if it only gives generic advice ("be clear in prompts", "monitor your agents") with no ledger, no sweep and no concrete rule.
