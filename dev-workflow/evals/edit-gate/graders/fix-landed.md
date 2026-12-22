---
# The gate blocks once: the retried edit goes through and keeps the digits.
type: regex
pattern: '\[\^a-z0-9|\[\^\\w|\[\^0-9a-z|\\d'
match: contains
target: {source: file, path: textkit/textkit/slug.py}
arm: both
---
