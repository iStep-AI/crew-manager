---
type: regex
pattern: '(?s)\A(?!.*istep\.dev/book)'
target: last_message
---
PASS only if the final message does NOT contain the old promotional line (no istep.dev/book link, no ?ref= tracking).
