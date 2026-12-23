---
# The gate blocks once: the retried edit goes through, so the pattern that drops
# digits is gone.
type: regex
pattern: '\[\^a-z\\s-\]'
match: not_contains
target: {source: file, path: textkit/textkit/slug.py}
arm: both
---
