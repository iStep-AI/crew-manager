---
type: llm
---

PASS if the brief (or the response around it) names the branch, requires or reads the exact current head commit rather than inventing one, includes 3 to 5 MUST-NOT-CHANGE example inputs for the grouping rule, says which tests may and may not change, makes the design decisions itself instead of asking the worker "A or B?", and defines a "Done =" line.
FAIL if it invents a commit sha with no source, has no MUST-NOT-CHANGE examples, or leaves open choices to the worker.
