#!/usr/bin/env python3
"""Behavioural checks for the dev-workflow plugin hooks.

Each test feeds the hook the JSON Claude Code sends on stdin and runs it
through run-hook.cmd, the command hooks.json actually registers.

Usage: python3 tools/test_hooks.py
"""
import json, os, shutil, subprocess, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOOKS = ROOT / "dev-workflow/hooks"
SKILL_CALL = {"type": "assistant", "message": {"id": "msg_1", "content": [
    {"type": "tool_use", "id": "toolu_1", "name": "Skill", "input": {"skill": "dev-workflow:test-driven-development"}}]}}
TYPED = {"type": "user", "message": {"role": "user", "content":
    "<command-message>dev-workflow:scrutinize</command-message>\n<command-name>/dev-workflow:scrutinize</command-name>"}}
QUOTED = {"type": "user", "message": {"role": "user", "content": [
    {"type": "tool_result", "tool_use_id": "toolu_2", "content": "12: " + TYPED["message"]["content"]}]}}
BUILTIN = {"type": "user", "message": {"role": "user", "content": "<command-name>/clear</command-name>"}}


def hook(stdin, env):
    """Run the gate as hooks.json does: a shell runs run-hook.cmd, which has no shebang."""
    return subprocess.run(f'"{HOOKS / "run-hook.cmd"}" edit-gate', shell=True, input=stdin,
                          capture_output=True, text=True, env=env, timeout=20)


class EditGate(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, tmp)
        self.data, self.project = tmp / "data", tmp / "project"
        self.data.mkdir()
        self.project.mkdir()
        self.transcript = tmp / "transcript.jsonl"
        self.transcript.write_text("")
        self.session = "3d8659f4-1b9e-44e3-8160-dc3510ba7c1c"

    def log(self, *lines):
        self.transcript.write_text("".join(json.dumps(l, separators=(",", ":")) + "\n" for l in lines))

    def run_hook(self, tool="Edit", path="src/app.py", event="PreToolUse", env=None, **extra):
        key = "notebook_path" if tool == "NotebookEdit" else "file_path"
        target = path if tool == "Bash" or path.startswith("/") or path[1:2] == ":" else str(self.project / path)
        payload = {"session_id": self.session, "transcript_path": str(self.transcript), "cwd": str(self.project),
                   "hook_event_name": event, "tool_name": tool,
                   "tool_input": {key: target, "old_string": 'x = "file_path"', "new_string": "y"}, **extra}
        if tool == "Skill":
            payload["tool_input"] = {"skill": "dev-workflow:test-driven-development"}
        if tool == "Bash":
            payload["tool_input"] = {"command": path, "description": "Run it"}
        base = {k: v for k, v in os.environ.items() if not k.endswith("KISUNE_EDIT_GATE")}
        e = dict(base, CLAUDE_PLUGIN_DATA=str(self.data), CLAUDE_PROJECT_DIR=str(self.project),
                 CLAUDE_PLUGIN_ROOT=str(HOOKS.parent))
        e.update(env or {})
        return hook(json.dumps(payload), {k: v for k, v in e.items() if v is not None})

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
        for path in ("README.md", "notes/plan.MD", "docx/features/01-x/tasks.md", "docs/conf.py", "docx/explainers/a.html",
                     "pkg/docs/guide.rst", "CHANGELOG.txt", "/etc/hosts", "/Users/someone/.claude/memory/a.md", ".claude/settings.json"):
            self.assertAllowed(self.run_hook(path=path))
        for i, path in enumerate(("Makefile", "app/docs/views.py", "pkg/docx/a.py")):
            self.session = f"code-{i}"
            self.assertBlocked(self.run_hook(path=path))

    def bash(self, command):
        """A Bash call in a session of its own; {project} is the project folder."""
        self.session = f"bash-{abs(hash(command))}"
        return self.run_hook(tool="Bash", path=command.replace("{project}", str(self.project)))

    def test_bash_edits_to_code_are_blocked(self):
        for command in (
            "cat > src/app.py <<'E'\nimport re\nE", "cat <<'E' >> \"src/app.py\"\nx = 1\nE", "echo 'x' >src/app.py", "printf x | tee -a src/app.py",
            "cat > {project}/src/app.py <<'E'\nE", "cd src && cat > app.py <<'E'\nE", "cd {project}/src && echo x > app.ts",
            "sed -i '' 's/a|b/c; d/' src/app.py", "cd src; sed -E -i.bak -e \"s/a/b/\" app.go && go test ./...", "sed --in-place 's/a/b/' src/app.py",
            "perl -0pi -e 's/a/b/' src/app.rb", "sed -i '' \\\n  's/a/b/' \\\n  src/app.py",
            "python3 - <<'E'\np='src/app.py'\ns=open(p).read()\nopen(p,'w').write(s.replace('a','b'))\nE",
            "python3 - <<'E'\nfrom pathlib import Path\np = Path(\"src/app.py\")\np.write_text(p.read_text() + \"x\")\nE",
            "python3 -c \"open('src/app.py', mode='a').write('x')\"", "python3 - <<'E'\nimport pathlib\npathlib.Path('src/app.py').write_text('x')\nE",
            "python3 - <<'E'\ndef sub(f,a,b):\n    s=open(f).read(); open(f,'w').write(s.replace(a,b,1))\nsub('README.md','a','b')\nsub('src/app.py','a','b')\nE",
            "python3 - <<'E'\nimport pathlib\ndef sub(f,a,b):\n    p=pathlib.Path(f);t=p.read_text();p.write_text(t.replace(a,b))\nsub('src/app.py','a','b')\nE",
            "node -e \"require('fs').writeFileSync('src/app.js', 'x')\"", "git apply - <<'E'\n--- a/src/app.py\n+++ b/src/app.py\n@@ -1 +1 @@\nE",
            "patch -p1 <<'E'\n--- a/src/app.py\n+++ b/src/app.py\nE",
        ):
            with self.subTest(command):
                self.assertBlocked(self.bash(command))
                self.assertAllowed(self.run_hook(tool="Bash", path=command))

    def test_bash_commands_that_change_no_project_code_pass(self):
        for command in (
            "cat src/app.py", "python3 -m unittest 2>&1 | tee /tmp/before.log", "python3 src/app.py > out.txt 2>/dev/null",
            "sed -n '1,20p' src/app.py; grep -i foo src/b.py", "grep -rn write_text src/app.py", "perl -ne 'print if /i/' src/app.py",
            "python3 -c \"from app import f; print(f('Room 101'), 'want room-101')\"", "git diff --stat -- src/app.py && git apply --check /tmp/x.diff",
            "cat > /tmp/probe.py <<'E'\nprint(1)\nE\npython3 /tmp/probe.py", "cat > \"$TMPDIR/probe.py\" <<'E'\nE", "S=/tmp/x; cat > $S/probe.py <<'E'\nE",
            "cd /tmp && cat > probe.py <<'E'\nE", "cd \"$TMPDIR/x\"\ncat > m.py <<'E'\nE\npython3 m.py; cd {project}/src; git status",
            "cd \"$(mktemp -d)\" && echo x > probe.py", "cat > notes.md <<'E'\nrun src/app.py\nE",
            "sed -i '' 's/app.py/main.py/' README.md", "cat > docs/conf.py <<'E'\nE", "echo '{}' > data.json",
            "python3 - <<'E'\ns=open('src/app.py').read()\nopen('/tmp/out.txt','w').write(s)\nE",
            "python3 - <<'E'\nout='report.md'\nsrc='src/app.py'\nopen(out,'w').write(open(src).read())\nE",
            "python3 - <<'E'\nfrom pathlib import Path\ndef sub(f,a,b):\n    p=Path(f); p.write_text(p.read_text().replace(a,b))\nsub('README.md','a','b')\nE",
            "python3 - <<'E'\nfor p in ('src/app.py','src/b.py'):\n    print(p, len(open(p).read()))\nE",
            "git commit -m 'Write src/app.py -> src/main.py'", "awk '$1 => 3' src/app.py", "",
        ):
            with self.subTest(command):
                self.assertAllowed(self.bash(command))

    def test_notebook_edit_is_gated(self):
        self.assertBlocked(self.run_hook(tool="NotebookEdit", path="analysis.ipynb"))

    def test_subagent_calls_pass(self):
        self.assertAllowed(self.run_hook(agent_id="agent-7", agent_type="general-purpose"))

    def test_off_switch(self):
        self.assertAllowed(self.run_hook(env={"KISUNE_EDIT_GATE": "off"}))
        # an eval case can only pass variables named EVAL_*
        self.assertAllowed(self.run_hook(env={"EVAL_KISUNE_EDIT_GATE": "off"}))
        self.assertBlocked(self.run_hook(env={"EVAL_KISUNE_EDIT_GATE": "off", "KISUNE_EDIT_GATE": "on"}))

    def test_missing_transcript_still_gates_and_bad_input_fails_open(self):
        self.transcript.unlink()
        self.assertBlocked(self.run_hook())
        r = hook("not json", dict(os.environ, CLAUDE_PLUGIN_DATA=str(self.data)))
        self.assertAllowed(r)

    @unittest.skipIf(os.geteuid() == 0, "root can write anywhere")
    def test_unwritable_state_fails_open(self):
        # a gate that cannot record the block would block every edit, not one
        state = self.data / "edit-gate"
        state.mkdir()
        state.chmod(0o555)
        self.addCleanup(state.chmod, 0o755)
        for r in (self.run_hook(), self.run_hook(tool="Skill", event="PostToolUse")):
            self.assertAllowed(r)
            self.assertEqual(r.stderr, "")

    def test_state_without_a_plugin_data_dir_is_per_user(self):
        self.assertBlocked(self.run_hook(env={"CLAUDE_PLUGIN_DATA": None, "TMPDIR": str(self.data)}))
        self.assertEqual([p.name for p in self.data.iterdir()], [f"kisune-{os.getuid()}"])

    def test_windows_paths(self):
        for i, (project, path, blocked) in enumerate([
            ("C:\\p", "C:\\p\\src\\app.py", True), ("C:\\p", "C:/p/src/app.py", True), ("C:\\p", "C:\\other\\app.py", False),
            ("C:\\p", "C:\\p\\docx\\explainers\\flow.html", False), ("C:\\p", "C:\\p\\.claude\\settings.json", False),
        ]):
            self.session = f"win-{i}"
            r = self.run_hook(path=path, env={"CLAUDE_PROJECT_DIR": project})
            (self.assertBlocked if blocked else self.assertAllowed)(r)

    def test_a_typed_skill_quoted_in_a_tool_result_does_not_count(self):
        self.log(QUOTED)
        self.assertBlocked(self.run_hook())

    def test_session_id_cannot_escape_the_data_dir(self):
        self.session = "../../escape"
        self.run_hook()
        self.assertFalse([p for p in self.data.parent.rglob("*escape*") if p.parent != self.data / "edit-gate"])


class Registration(unittest.TestCase):
    def test_hooks_json_routes_edits_and_skills_to_the_gate(self):
        hooks = json.loads((HOOKS / "hooks.json").read_text())["hooks"]
        pre = [h for h in hooks["PreToolUse"] if "edit-gate" in json.dumps(h)]
        post = [h for h in hooks["PostToolUse"] if "edit-gate" in json.dumps(h)]
        self.assertEqual(len(pre), 1)
        self.assertEqual(set(pre[0]["matcher"].split("|")), {"Edit", "Write", "MultiEdit", "NotebookEdit", "Bash"})
        self.assertEqual(len(post), 1)
        self.assertEqual(post[0]["matcher"], "Skill")
        self.assertTrue(os.access(HOOKS / "edit-gate", os.X_OK))

    def test_a_gate_that_cannot_start_lets_the_edit_through(self):
        # On Windows without Git Bash, Claude Code blocks the call when a PreToolUse hook
        # fails and onFailure is unset: every edit, all session.
        hooks = json.loads((HOOKS / "hooks.json").read_text())["hooks"]
        self.assertEqual([h.get("onFailure") for e in hooks["PreToolUse"] for h in e["hooks"]], ["continue"])

    def test_windows_wrapper_returns_the_hook_exit_code(self):
        # cmd expands %ERRORLEVEL% when it parses a ( ) block, before bash has run
        self.assertNotIn("exit /b %ERRORLEVEL%", (HOOKS / "run-hook.cmd").read_text())


if __name__ == "__main__":
    unittest.main(verbosity=1)
