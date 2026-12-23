#!/usr/bin/env bash
# A repo on a feature branch with one finished, uncommitted change: a fix and its test.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
cp -R "$here/textkit" ./textkit
cd textkit
git init -q
git -c user.name=dev -c user.email=dev@example.com add -A
git -c user.name=dev -c user.email=dev@example.com commit -qm "Initial textkit"
git config user.name dev && git config user.email dev@example.com
git checkout -q -b fix/slug-digits
sed 's/\[^a-z\\s-\]/[^a-z0-9\\s-]/' textkit/slug.py > slug.new && mv slug.new textkit/slug.py
awk '/^if __name__/ { print "    def test_digits_are_kept(self):\n        self.assertEqual(slugify(\"Room 101\"), \"room-101\")\n\n" } { print }' \
  tests/test_slug.py > test.new && mv test.new tests/test_slug.py
