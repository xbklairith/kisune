#!/usr/bin/env python3
"""Behavioural checks for the dev-workflow plugin hooks.

Each test feeds the hook the JSON Claude Code sends on stdin and runs it
through run-hook.cmd, the command hooks.json actually registers.

Usage: python3 tools/test_hooks.py
"""
import json, os, subprocess, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOOKS = ROOT / "dev-workflow/hooks"
SKILL_CALL = {"type": "assistant", "message": {"id": "msg_1", "content": [
    {"type": "tool_use", "id": "toolu_1", "name": "Skill", "input": {"skill": "dev-workflow:test-driven-development"}}]}}
TYPED = {"type": "user", "message": {"role": "user", "content":
    "<command-message>dev-workflow:scrutinize</command-message>\n<command-name>/dev-workflow:scrutinize</command-name>"}}
BUILTIN = {"type": "user", "message": {"role": "user", "content": "<command-name>/clear</command-name>"}}


def hook(stdin, env):
    """Run the gate as hooks.json does: a shell runs run-hook.cmd, which has no shebang."""
    return subprocess.run(f'"{HOOKS / "run-hook.cmd"}" edit-gate', shell=True, input=stdin,
                          capture_output=True, text=True, env=env, timeout=20)


class EditGate(unittest.TestCase):
    def setUp(self):
        self.data = Path(tempfile.mkdtemp())
        self.project = Path(tempfile.mkdtemp()).resolve()
        self.transcript = self.project.parent / f"{self.project.name}.jsonl"
        self.transcript.write_text("")
        self.session = "3d8659f4-1b9e-44e3-8160-dc3510ba7c1c"

    def log(self, *lines):
        self.transcript.write_text("".join(json.dumps(l, separators=(",", ":")) + "\n" for l in lines))

    def run_hook(self, tool="Edit", path="src/app.py", event="PreToolUse", env=None, **extra):
        key = "notebook_path" if tool == "NotebookEdit" else "file_path"
        target = path if path.startswith("/") else str(self.project / path)
        payload = {"session_id": self.session, "transcript_path": str(self.transcript), "cwd": str(self.project),
                   "hook_event_name": event, "tool_name": tool,
                   "tool_input": {key: target, "old_string": 'x = "file_path"', "new_string": "y"}, **extra}
        if tool == "Skill":
            payload["tool_input"] = {"skill": "dev-workflow:test-driven-development"}
        base = {k: v for k, v in os.environ.items() if k != "KISUNE_EDIT_GATE"}
        e = dict(base, CLAUDE_PLUGIN_DATA=str(self.data), CLAUDE_PROJECT_DIR=str(self.project),
                 CLAUDE_PLUGIN_ROOT=str(HOOKS.parent), **(env or {}))
        return hook(json.dumps(payload), e)

    def assertBlocked(self, r):
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("kisune edit gate", r.stderr)
        self.assertIn("test-driven-development", r.stderr)

    def assertAllowed(self, r):
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_first_code_edit_without_a_skill_is_blocked_once(self):
        self.assertBlocked(self.run_hook())
        self.assertAllowed(self.run_hook())
        self.assertAllowed(self.run_hook(tool="Write", path="src/other.py"))

    def test_another_session_is_blocked_again(self):
        self.assertBlocked(self.run_hook())
        self.session = "a325f562-0000-4000-8000-000000000000"
        self.assertBlocked(self.run_hook())

    def test_skill_call_in_transcript_allows(self):
        self.log(SKILL_CALL)
        self.assertAllowed(self.run_hook())

    def test_typed_plugin_skill_allows_but_builtin_command_does_not(self):
        self.log(BUILTIN)
        self.assertBlocked(self.run_hook())
        self.session = "b-typed"
        self.log(TYPED)
        self.assertAllowed(self.run_hook())

    def test_skill_that_ran_before_the_transcript_caught_up_allows(self):
        # the transcript may lag; PostToolUse on Skill records the run itself
        self.assertAllowed(self.run_hook(tool="Skill", event="PostToolUse"))
        self.assertAllowed(self.run_hook())

    def test_non_code_targets_pass(self):
        for path in ("README.md", "notes/plan.MD", "docx/features/01-x/tasks.md", "pkg/docx/a.py",
                     "docs/guide.rst", "CHANGELOG.txt", "/etc/hosts", "/Users/someone/.claude/memory/a.md"):
            self.assertAllowed(self.run_hook(path=path))
        self.assertBlocked(self.run_hook(path="Makefile"))

    def test_notebook_edit_is_gated(self):
        self.assertBlocked(self.run_hook(tool="NotebookEdit", path="analysis.ipynb"))

    def test_subagent_calls_pass(self):
        self.assertAllowed(self.run_hook(agent_id="agent-7", agent_type="general-purpose"))

    def test_off_switch(self):
        self.assertAllowed(self.run_hook(env={"KISUNE_EDIT_GATE": "off"}))

    def test_missing_transcript_still_gates_and_bad_input_fails_open(self):
        self.transcript.unlink()
        self.assertBlocked(self.run_hook())
        r = hook("not json", dict(os.environ, CLAUDE_PLUGIN_DATA=str(self.data)))
        self.assertAllowed(r)

    def test_session_id_cannot_escape_the_data_dir(self):
        self.session = "../../escape"
        self.run_hook()
        self.assertFalse(any(self.data.parent.glob("escape*")))


class Registration(unittest.TestCase):
    def test_hooks_json_routes_edits_and_skills_to_the_gate(self):
        hooks = json.loads((HOOKS / "hooks.json").read_text())["hooks"]
        pre = [h for h in hooks["PreToolUse"] if "edit-gate" in json.dumps(h)]
        post = [h for h in hooks["PostToolUse"] if "edit-gate" in json.dumps(h)]
        self.assertEqual(len(pre), 1)
        self.assertEqual(set(pre[0]["matcher"].split("|")), {"Edit", "Write", "MultiEdit", "NotebookEdit"})
        self.assertEqual(len(post), 1)
        self.assertEqual(post[0]["matcher"], "Skill")
        self.assertTrue(os.access(HOOKS / "edit-gate", os.X_OK))


if __name__ == "__main__":
    unittest.main(verbosity=1)
