# dev-workflow behaviour evals

Cases for `claude plugin eval`. Each checks that a skill runs when it should (or stays quiet when it shouldn't), graded from the tool trace.

```bash
cd dev-workflow
claude plugin eval . --trust-plugin --scaffold \
  --allow-tools Skill Read Glob Grep Edit Write Bash \
  --runs 3 -j 6 --no-publish --model sonnet --ablation none
```

- `--scaffold` runs each case's `scaffold.sh`, which copies the case's fixture into the agent's working directory. `add_dirs` only grants reads; it does not seed the workspace.
- `--allow-tools` grants its tools to every case; `Write`, `Edit` and `Bash` need it. Leaving a tool out of a case's `allowed_tools` does not withhold it; `execution.disallowed_tools` does (see `edit-gate`).
- Bash is refused if `~/.docker` holds a symlink. Point `DOCKER_CONFIG` at an empty directory for the run (`DOCKER_CONFIG=$(mktemp -d) claude plugin eval …`); your real Docker config is not touched.
- Judge with `--judge-model sonnet`; an `llm` grader with `focus: files` sees only the list of changed file names, so judge content with `focus: {source: file, path: …}`.
- Pin the model with `--model`. Per-case model lives under `execution:`, not at the top level.
- Cases named "indicator (unscored)" are measured, not gated; their graders omit `arm: both`.
- Each case is tagged with the skills it exercises, plus `routing` when it only checks that a skill fires or stays quiet. `--tag deslop` runs one skill's cases, and several tags match any of them (`--tag deslop wizard`). Use tags while iterating on one skill; `--tag routing` is a quick first look after a description change.
- Run the full suite on Sonnet and Opus before and after changing `using-kisune` or a skill's description. The 39 cases cost about $14 (Sonnet) / $34 (Opus) at 3 runs, a third of that at 1 run, estimated from recorded per-case costs. To check one skill, run only its cases: `--tag <skill>` with `--max-cost-usd`, which stops new runs but not those already started.
- `skill-before-edit` and `test-before-code` are generated: edit `tools/order_graders.py`, run it, then run `tools/test_eval_graders.py`.
- Cases whose `skill` grader accepts `test-driven-development`, `systematic-debug` or `brainstorming` set `EVAL_KISUNE_EDIT_GATE: "off"`. The gate's message names those skills, so with the gate on a pass could be the gate's doing. `edit-gate` and `edit-gate-bash` test the gate itself.
