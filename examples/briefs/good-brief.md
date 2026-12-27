# Fix street-name grouping so "St." and "Street" match

Branch: fix/street-grouping
Head: 7c1e9a4b2d (read with `git rev-parse` just before sending)
Repo: shop-orders (worker clone, already checked out)

## The change
In `normalize_street()` (orders/normalize.py), expand the suffix "St", "St." and "ST" to "Street"
so these group together. Decision made for you: use a lookup table (`SUFFIXES`), not a regex.
Keep the leading house number: grouping keys stay `<number> <name> <suffix>`.

```python
SUFFIXES = {"st": "Street", "ave": "Avenue", "rd": "Road"}
```

## MUST-NOT-CHANGE (these already give the right output on main; I ran the rule on all four first)
- `"12 Main St."`      -> `"12 Main Street"`   (this is the new behaviour)
- `"7 Saint Marks Pl"` -> `"7 Saint Marks Pl"` ("Saint" is not "St", "Pl" is not in the table)
- `"350 5th Ave"`      -> `"350 5th Avenue"`  (already correct, number kept)
- `"PO Box 44"`        -> `"PO Box 44"`        (no suffix, unchanged)

## Tests
Tests may change: only new tests in `tests/test_street_suffix.py`.
Existing tests on main must not change; if one fails, stop and escalate instead of editing it.

## Done =
`pytest -q` output pasted in your completion note, all green, plus the four examples above
printed from a Python shell with their actual outputs.
