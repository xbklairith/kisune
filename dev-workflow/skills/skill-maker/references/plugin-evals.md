# Plugin eval cases for a skill

`claude plugin eval` runs each case with the plugin loaded and (by default) again without it, then grades the trace.

## Layout

```
<plugin>/evals/<case>/
├── case.yaml          # settings
├── prompt.md          # what the user says — organic, no test vocabulary
├── scaffold.sh        # optional: seeds the working directory with fixtures
├── <fixture-dir>/     # optional: files the prompt is about
└── graders/*.md       # one grader per file, YAML frontmatter
```

## case.yaml

```yaml
schema_version: "1.1"
name: bug report invokes the skill
context:
  scaffold_script: scaffold.sh      # runs only with --scaffold
execution:
  max_turns: 25
  allowed_tools: [Skill, Read, Glob, Grep, Edit, Write]
runs: 1
```

- `context.add_dirs` grants **read** access to a path inside the case directory; it does not copy anything into the working directory. To give the agent files to edit, copy them in with `scaffold.sh`.
- `--allow-tools` grants tools to every case in the run, and `Write`, `Edit` and `Bash` need it. A case's `allowed_tools` pre-approves only read-only tools (`Read`, `Glob`, `Grep`, `Skill`, `Agent`, the task tools).
- Leaving a tool out of `allowed_tools` does not withhold it. To take one away, name it in `execution.disallowed_tools`.
- Per-case model goes under `execution.model`; `--model` on the command line overrides every case.
- A name containing `: ` breaks the YAML; quote it or rephrase.

## scaffold.sh

```bash
#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
cp -R "$here/fixture-project" ./fixture-project
```

## Graders

```yaml
---
type: tool_used            # the skill fired
tool: Skill
input_match: '"skill"\s*:\s*"(?:[\w-]+:)?my-skill"'
arm: both                  # score it in both arms (see below)
---
```

| type | keys |
|---|---|
| `tool_used` | `tool`, `input_match`, `min`, `max` (`min: 0, max: 0` = must NOT fire) |
| `tool_order` | `before`, `after` (fails if either tool never runs; a file changed with `sed -i` or a heredoc is a `Bash` call, not an `Edit`, so check edit order with a `regex` on `trace`) |
| `file_exists` | `path` (glob), `exists` |
| `regex` | `pattern`, `flags` (JS: `i`, `m`…; no inline `(?i)`), `match: contains\|not_contains\|count:N`, `target: last_message\|trace\|files` |
| `llm` | body = rubric; `focus: last_message\|trace\|files`; judge defaults to haiku |

**What a `target` holds.** `trace` is the run's JSONL: one line per content block, compact JSON, and the blocks of one assistant message share its `"id":"msg_…"`. `files` is only the list of paths the run created, not their contents. To grade what a file says, name it: `target: {source: file, path: docx/out.html}`.

**A forked skill** (`context: fork`) runs in a subagent. Its tool calls are in `trace` and count for `tool_used`. Its output is the result line `Skill "<name>" completed (forked execution)`. `last_message` is the main session's reply, which often paraphrases that result, so grade the skill's own output on `trace`.

**Scored or not.** Under the default `--ablation with-without`, a grader without `arm: both` (including every `tool_used: Skill`) is a plugin-fired indicator, shown but left out of the score. Under `--ablation none` there is only one arm, so every grader counts. A grader meant only to report a count needs `min: 0` there.

## The three cases every skill gets

1. **Triggers**: an organic prompt the skill exists for → `tool_used` Skill, `arm: both`.
2. **Stays quiet**: a nearby prompt it must not take → `tool_used` Skill with `max: 0`.
3. **Does the work**: a task whose output shows the skill's effect → `file_exists` / `regex` / `llm` on what it produced.

## Running

```bash
claude plugin eval <plugin-dir> --trust-plugin --scaffold \
  --allow-tools Skill Read Glob Grep Edit Write \
  --runs 3 --model sonnet --no-publish
```

Run on every model the plugin targets. Add `--ablation none` to skip the no-plugin arm when comparing two versions of the same skill.

## Reading a run back

The working directory is deleted after each run. Add `--keep-temp` to keep it under the system temp dir (`/private/tmp/e-*` on macOS). `out/trace.jsonl` there is readable and holds every tool call, including the full content of each `Write`. The `sealed/` directory is mode 000; `chmod 700` it (and the run directory) before reading, and delete the kept directories when done.

Test a regex grader against strings built to pass and to fail before trusting a run's score. The eval runner uses JavaScript regexes, so run the pattern under node, not Python's `re`.
