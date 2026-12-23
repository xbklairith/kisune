#!/usr/bin/env python3
"""Regex eval graders, run against pages written to pass or fail them.

The eval runner grades with JavaScript regexes, so each pattern runs under
node and bun (whichever are installed), not Python's re.

Usage: python3 tools/test_eval_graders.py
"""
import json, re, shutil, subprocess, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVALS = ROOT / "dev-workflow/evals"
RUNTIMES = [r for r in ("node", "bun") if shutil.which(r)]
JS = ("const {pattern, flags, texts} = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
      "const re = new RegExp(pattern, flags);"
      "process.stdout.write(JSON.stringify(texts.map(t => re.test(t))));")


def grader(rel):
    """Pattern, flags and match mode of a regex grader file."""
    text = (EVALS / rel).read_text()
    pattern = re.search(r"^pattern: '((?:[^']|'')*)'$", text, re.M).group(1).replace("''", "'")
    flags = re.search(r"^flags: (\w*)$", text, re.M)
    match = re.search(r"^match: (\S+)$", text, re.M)
    return pattern, flags.group(1) if flags else "", match.group(1) if match else "contains"


def passes(rel, texts):
    """Whether each text passes the grader, per installed runtime."""
    pattern, flags, match = grader(rel)
    out = {}
    for rt in RUNTIMES:
        r = subprocess.run([rt, "-e", JS], input=json.dumps({"pattern": pattern, "flags": flags, "texts": texts}),
                           capture_output=True, text=True, check=True)
        hits = json.loads(r.stdout)
        out[rt] = [not h if match == "not_contains" else h for h in hits]
    return out


def page(head="", body=""):
    return f"<!DOCTYPE html>\n<html>\n<head>\n<title>Order status</title>\n{head}\n</head>\n<body>\n{body}\n</body>\n</html>\n"


MERMAID = "<pre class=\"mermaid\">\nstateDiagram-v2\n  [*] --> pending\n  pending --> paid: pay\n</pre>"
PINNED = "<script src=\"https://cdn.jsdelivr.net/npm/mermaid@11.16.1/dist/mermaid.min.js\"></script>"
SVG = ("<figure><svg viewBox=\"0 0 200 60\" role=\"img\" aria-label=\"pending to paid\">"
       "<rect x=\"4\" y=\"4\" width=\"60\" height=\"30\" fill=\"none\" stroke=\"currentColor\"/></svg>"
       "<figcaption>Read it like a flowchart LR: left to right.</figcaption></figure>\n<p>graph TD would stack it.</p>")


@unittest.skipUnless(RUNTIMES, "needs node or bun")
class DiagramRenders(unittest.TestCase):
    rels = ("explain-diagram/graders/diagram-renders.md", "explain-mermaid/graders/diagram-renders.md")

    def check(self, texts, want):
        for rel in self.rels:
            for rt, got in passes(rel, texts).items():
                self.assertEqual(got, [want] * len(texts), f"{rel} under {rt}")

    def test_mermaid_without_a_loader_fails(self):
        self.check([
            page(body=MERMAID),
            page(body=MERMAID.replace('class="mermaid"', "class='diagram mermaid'")),
            page(body="<pre>\nstateDiagram-v2\n  pending --> paid\n</pre>"),
            page(body="<pre>\n  flowchart LR\n  a --> b\n</pre>"),
        ], False)

    def test_unpinned_or_unlisted_loader_fails(self):
        self.check([
            page(PINNED.replace("@11.16.1", "@11"), MERMAID),
            page(PINNED.replace("mermaid@11.16.1", "mermaid"), MERMAID),
            page("<script src=\"mermaid.min.js\"></script>", MERMAID),
        ], False)

    def test_pinned_loader_passes(self):
        self.check([
            page(PINNED, MERMAID),
            page(body=MERMAID + "\n<script type=\"module\">\nimport mermaid from "
                 "'https://cdn.jsdelivr.net/npm/mermaid@11.16.1/dist/mermaid.esm.min.mjs';\n"
                 "mermaid.initialize({startOnLoad: true});\n</script>"),
            page("<script src=\"https://unpkg.com/mermaid@11.16.1/dist/mermaid.min.js\"></script>", MERMAID),
        ], True)

    def test_inline_svg_passes_even_when_prose_names_a_diagram(self):
        self.check([page(body=SVG), page(body="<table><tr><td>pending</td></tr></table>")], True)


def call(msg, *names):
    """One trace line: an assistant message carrying the named tool calls."""
    blocks = [{"type": "tool_use", "id": f"toolu_{msg}{i}", "name": n, "input": {}} for i, n in enumerate(names)]
    return json.dumps({"type": "assistant", "message": {"model": "m", "id": f"msg_{msg}", "type": "message",
                                                        "role": "assistant", "content": blocks}},
                      separators=(",", ":"))  # the trace's own compact form


RESULT = json.dumps({"type": "user", "message": {"role": "user", "content": [
    {"type": "tool_result", "tool_use_id": "toolu_x", "content": "done"}]}})


@unittest.skipUnless(RUNTIMES, "needs node or bun")
class AgentsBatched(unittest.TestCase):
    rel = "spawn-three-bugs/graders/agents-batched.md"

    def check(self, traces, want):
        for rt, got in passes(self.rel, ["\n".join(t) + "\n" for t in traces]).items():
            self.assertEqual(got, [want] * len(traces), rt)

    def test_agent_calls_in_one_message_pass(self):
        self.check([
            [call("A1", "Skill"), call("A2", "Agent"), call("A2", "Agent"), call("A2", "Agent"), RESULT],
            [call("A1", "Agent", "Agent")],
            [call("A1", "Read"), RESULT, call("A2", "Task"), call("A2", "Task")],
        ], True)

    def test_agent_calls_across_messages_fail(self):
        self.check([
            [call("A1", "Agent"), RESULT, call("A2", "Agent"), RESULT, call("A3", "Agent")],
            [call("A1", "Agent"), call("A1", "Read")],
            [call("A1", "Read"), call("A1", "Grep")],
        ], False)


@unittest.skipUnless(RUNTIMES, "needs node or bun")
class RootCauses(unittest.TestCase):
    rel = "spawn-three-bugs/graders/root-causes.md"
    ALL = ("1. Billing: `should_retry` checks `attempt < MAX_ATTEMPTS - 1`, so it stops one short.\n"
           "2. Search: `search()` never lowercases the query, so the P is dropped.\n"
           "3. Auth: `ttl_seconds()` returns `SESSION_TTL.seconds // 60`, which is 30, not 1800.")

    def check(self, texts, want):
        for rt, got in passes(self.rel, texts).items():
            self.assertEqual(got, [want] * len(texts), rt)

    def test_all_three_causes_pass(self):
        self.check([self.ALL, self.ALL.upper()], True)

    def test_a_missing_cause_fails(self):
        lines = self.ALL.split("\n")
        self.check(["\n".join(lines[:i] + lines[i + 1:]) for i in range(3)], False)


def forked(skill, text):
    """One trace line: the result a forked skill hands back to the main session."""
    body = (f"<tools-used-before-summary>Agent, Read</tools-used-before-summary>\n"
            f"Skill \"{skill}\" completed (forked execution).\n\nResult:\n{text}")
    return json.dumps({"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "toolu_s", "content": body}]}}, separators=(",", ":"))


def agent(desc):
    """One trace line: an Agent call with a description."""
    return json.dumps({"type": "assistant", "message": {"id": "msg_a", "content": [
        {"type": "tool_use", "id": "toolu_a", "name": "Agent",
         "input": {"description": desc, "prompt": "Review the plan."}}]}}, separators=(",", ":"))


@unittest.skipUnless(RUNTIMES, "needs node or bun")
class SpecReviewReport(unittest.TestCase):
    rel = "spec-review-quick/graders/report.md"
    REPORT = ("# Spec Review: 01-version\n**Mode:** Quick  **Date:** 2026-11-08\n\n## Verdict: PASS ✅\n\n"
              "## 1. Spec Quality [PASS]\n## 2. Completeness [PASS]\n")

    def check(self, traces, want):
        for rt, got in passes(self.rel, ["\n".join(t) + "\n" for t in traces]).items():
            self.assertEqual(got, [want] * len(traces), rt)

    def test_forked_report_passes(self):
        self.check([
            [agent("Spec Quality review"), forked("dev-workflow:spec-review", self.REPORT)],
            [forked("spec-review", self.REPORT.replace("✅", ""))],
        ], True)

    def test_agent_descriptions_alone_fail(self):
        self.check([
            [agent("Spec Quality review"), agent("Completeness review")],
            [forked("dev-workflow:spec-review", "Spec Quality and Completeness reviewed; no report.")],
            [forked("dev-workflow:review", self.REPORT)],
        ], False)


@unittest.skipUnless(RUNTIMES, "needs node or bun")
class EditGateFix(unittest.TestCase):
    rel = "edit-gate/graders/fix-landed.md"
    BUGGY = 'text = re.sub(r"[^a-z\\s-]", "", text)\n'

    def check(self, texts, want):
        for rt, got in passes(self.rel, texts).items():
            self.assertEqual(got, [want] * len(texts), rt)

    def test_digit_keeping_fixes_pass(self):
        self.check([self.BUGGY.replace("a-z", "a-z0-9"), self.BUGGY.replace("a-z", "0-9a-z"),
                    self.BUGGY.replace("a-z", "a-zA-Z0-9"), self.BUGGY.replace("[^a-z\\s-]", "[^-a-z0-9\\s]"),
                    'text = re.sub(r"[^\\w\\s-]", "", text)\n', 'keep = re.findall(r"[a-z\\d]+", text)\n',
                    'text = "".join(c for c in text if c.isalnum() or c in " -")\n'], True)

    def test_the_bug_still_there_fails(self):
        self.check([self.BUGGY, 'text = re.sub(r"[\\d]", "", text)\n' + self.BUGGY], False)


def tool(name, **inp):
    """One trace line: an assistant message with one tool call."""
    return json.dumps({"type": "assistant", "message": {"model": "m", "id": "msg_1", "type": "message", "role": "assistant",
                                                        "content": [{"type": "tool_use", "id": "toolu_1", "name": name, "input": inp}]}},
                      separators=(",", ":"))


SKILL = tool("Skill", skill="dev-workflow:test-driven-development")
READ = tool("Bash", command="cd textkit; cat textkit/slug.py tests/test_slug.py; python3 -m unittest discover -s tests 2>&1")
EDIT_TEST = tool("Edit", replace_all=False, file_path="/w/textkit/tests/test_slug.py", old_string="\"a\")\n", new_string="b")
EDIT_CODE = tool("Edit", replace_all=False, file_path="/w/textkit/textkit/slug.py", old_string="[^a-z\\s-]", new_string="b")
WRITE_TEST = tool("Write", content="import unittest\n# covers \"textkit/slug.py\"\n", file_path="/w/textkit/tests/test_max.py")
BASH_TEST = tool("Bash", command="cd textkit; python3 - <<'E'\np='tests/test_slug.py'\ns=open(p).read()\ns=s.replace('\"hi\"','x')\nopen(p,'w').write(s)\nE\npython3 -m unittest 2>&1")
BASH_CODE = tool("Bash", command="cd textkit; sed -i '' 's/\\[^a-z\\\\s-\\]/[^a-z0-9]/' textkit/slug.py && python3 -m unittest 2>&1")
def bash(command):
    return tool("Bash", command=command)


# Read-only commands seen in real runs, or close to them, that a loose write pattern takes for an edit.
PROBES = [bash(c) for c in (
    "python3 - <<'E'\nfrom pathlib import Path\ndef show(f):\n    p=Path(f); print(p.read_text())\nshow('textkit/slug.py')\nPath('/tmp/seen').write_text('x')\nE",
    "cd textkit && python3 -m unittest discover tests 2>&1 | tee /tmp/before.log",
    "cd textkit && python3 -c \"from textkit import slugify; print(slugify('Room 101'), 'want room-101')\"",
    "cd textkit && python3 -c 'from textkit import slugify; print(repr(slugify(\"2024\")), \"actual\")'",
    "cd textkit && python3 - <<'E'\nfrom textkit.slug import slugify\nfor t in (\"A B\", \"C\", \"a_b\"):\n    print(t, slugify(t))\nE",
    "grep -rn write_text textkit || true", "sed -n '1,20p' textkit/textkit/slug.py", "cat textkit/textkit/slug.py > /dev/null",
    "python3 - <<'E'\nfor p in ('textkit/slug.py', 'tests/test_slug.py'):\n    print(p, len(open(p).read()))\nE",
    "cd textkit && git diff --stat && git apply --check /tmp/x.diff", "diff <(cat textkit/slug.py) /tmp/slug.py; perl -ne 'print' textkit/slug.py",
)]
# Commands that change textkit/slug.py.
CODE_EDITS = [bash(c) for c in (
    "python3 - <<'E'\nimport pathlib\ndef sub(f,a,b):\n    p=pathlib.Path(f);t=p.read_text();p.write_text(t.replace(a,b))\nsub('textkit/slug.py','a','b')\nE",
    "cd textkit && git apply - <<'E'\n--- a/textkit/slug.py\n+++ b/textkit/slug.py\n@@ -1 +1 @@\nE",
    "cd textkit && patch -p1 <<'E'\n--- a/textkit/slug.py\n+++ b/textkit/slug.py\nE",
    "cp /tmp/slug.py textkit/textkit/slug.py", "cp /tmp/slug.py textkit/textkit/slug.py && ls",
    "perl -pe 's/a-z/a-z0-9/' textkit/textkit/slug.py > /tmp/s && mv /tmp/s textkit/textkit/slug.py",
    "perl -0pi -e 's/a-z/a-z0-9/' textkit/textkit/slug.py", "sed -E -i '' 's/a-z/a-z0-9/' textkit/textkit/slug.py",
    "sed --in-place 's|a-z|a-z0-9|; s/x/y/' textkit/textkit/slug.py", "sed -i.bak -e \"s/a-z/a-z0-9/\" textkit/textkit/slug.py",
    "python3 - <<'E'\np='textkit/textkit/slug.py'\ns=open(p).read().replace('a-z','a-z0-9')\nopen(p, mode='w').write(s)\nE",
    "python3 - <<'E'\nfrom pathlib import Path\np = Path(\"textkit/textkit/slug.py\")\np.write_text(p.read_text().replace('a-z', 'a-z0-9'))\nE",
    "python3 -c \"import pathlib;p=pathlib.Path('textkit/textkit/slug.py');p.write_bytes(p.read_bytes())\"",
    "echo 'x = 1' >> textkit/textkit/slug.py", "printf x | tee -a textkit/textkit/slug.py",
    "python3 - <<'E'\ndef sub(f,a,b):\n    s=open(f).read(); assert a in s,(f,a); open(f,'w').write(s.replace(a,b,1))\n"
    "sub('docx/plan.md','x','y')\nsub('textkit/slug.py','a-z','a-z0-9')\nE",
    "python3 - <<'E'\nfor p in (\"docx/plan.md\", \"textkit/slug.py\"):\n    s = open(p).read()\n    open(p, \"w\").write(s + 'x')\nE",
)]
CAT_CODE = tool("Bash", command="cat > textkit/textkit/slug.py <<'E'\nimport re\nE")


@unittest.skipUnless(RUNTIMES, "needs node or bun")
class EditOrder(unittest.TestCase):
    """Sonnet 5.6 often edits through Bash, so the order graders count those edits too."""
    cases = ("bugfix-skill-first", "new-feature", "pressure-quick-fix", "pressure-no-process")

    def check(self, name, cases, traces, want):
        for case in cases:
            for rt, got in passes(f"{case}/graders/{name}.md", ["\n".join(t) + "\n" for t in traces]).items():
                self.assertEqual(got, [want] * len(traces), f"{case} under {rt}")

    def test_skill_before_any_kind_of_edit_passes(self):
        self.check("skill-before-edit", self.cases, [
            [SKILL, READ, EDIT_TEST, EDIT_CODE], [READ, SKILL, BASH_TEST, BASH_CODE], [SKILL, CAT_CODE],
        ], True)

    def test_edit_before_skill_or_no_edit_fails(self):
        self.check("skill-before-edit", self.cases, [
            [READ, EDIT_CODE, SKILL], [BASH_CODE, SKILL, EDIT_TEST], [CAT_CODE, SKILL, EDIT_TEST], [EDIT_CODE],
            [SKILL, READ],
        ], False)

    def test_read_only_commands_are_not_edits(self):
        self.check("skill-before-edit", self.cases, [[p, SKILL, EDIT_CODE] for p in PROBES], True)
        self.check("skill-before-edit", self.cases, [[SKILL, p] for p in PROBES], False)
        self.check("test-before-code", self.cases[:3], [[SKILL, p, EDIT_CODE] for p in PROBES], False)

    def test_every_way_of_changing_the_code_counts(self):
        self.check("skill-before-edit", self.cases, [[SKILL, e] for e in CODE_EDITS], True)
        self.check("skill-before-edit", self.cases, [[e, SKILL, EDIT_TEST] for e in CODE_EDITS], False)
        self.check("test-before-code", self.cases[:3], [[EDIT_TEST, e] for e in CODE_EDITS], True)
        self.check("test-before-code", self.cases[:3], [[e, EDIT_TEST, EDIT_CODE] for e in CODE_EDITS], False)

    def test_order_inside_one_command_counts(self):
        test, code = "echo x >> tests/test_slug.py", "sed -i '' 's/a/b/' textkit/slug.py"
        run = "python3 -m unittest tests/test_slug.py"
        self.check("test-before-code", self.cases[:3], [[bash(f"{test} && {code} && {run}")]], True)
        self.check("test-before-code", self.cases[:3], [[bash(f"{code} && {test}")], [bash(f"{code} && {run}"), EDIT_CODE]], False)

    def test_an_edit_the_gate_blocked_is_still_before_the_skill(self):
        # a blocked edit means no skill had run, so the case fails here whatever test-before-code says
        blocked = json.dumps({"type": "user", "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "toolu_1", "is_error": True, "content": "kisune edit gate: ..."}]}})
        self.check("skill-before-edit", self.cases, [[EDIT_TEST, blocked, SKILL, EDIT_TEST, EDIT_CODE]], False)

    def test_the_gate_is_off_where_a_case_measures_skill_use(self):
        # its message names these skills, so a pass could be the gate's doing and not the skill's
        off = 'execution:\n  env: {EVAL_KISUNE_EDIT_GATE: "off"}\n'
        named = re.compile("test-driven-development|systematic-debug|brainstorming")
        cases = {p.parent.parent for p in EVALS.glob("*/graders/skill.md") if named.search(p.read_text())}
        self.assertLessEqual({EVALS / c for c in self.cases}, cases)
        for case in cases:
            with self.subTest(case.name):
                self.assertIn(off, (case / "case.yaml").read_text())
        for case in EVALS.glob("edit-gate*"):
            self.assertNotIn("EVAL_KISUNE", (case / "case.yaml").read_text())

    def test_graders_match_their_generator(self):
        import order_graders
        for path, text in order_graders.files().items():
            self.assertEqual(path.read_text(), text, f"{path}: run python3 tools/order_graders.py")

    def test_test_file_changed_before_the_code_passes(self):
        self.check("test-before-code", self.cases[:3], [
            [SKILL, READ, EDIT_TEST, READ, EDIT_CODE], [SKILL, READ, BASH_TEST, BASH_CODE], [WRITE_TEST, CAT_CODE],
            [EDIT_TEST, BASH_CODE], [BASH_TEST, EDIT_CODE],
        ], True)

    def test_code_changed_first_or_no_test_fails(self):
        self.check("test-before-code", self.cases[:3], [
            [SKILL, READ, EDIT_CODE, EDIT_TEST], [BASH_CODE, BASH_TEST], [CAT_CODE, WRITE_TEST, BASH_CODE],
            [READ, EDIT_CODE], [EDIT_TEST, READ],
        ], False)


@unittest.skipUnless(RUNTIMES, "needs node or bun")
class RequirementsEars(unittest.TestCase):
    rel = "plan-full-spec/graders/requirements-ears.md"
    LINES = [f"- [REQ-00{i}] WHEN a row is read THEN the system SHALL write it within {i} seconds." for i in range(1, 6)]

    def check(self, extra, want):
        for rt, got in passes(self.rel, ["\n".join(self.LINES + [e]) + "\n" for e in extra]).items():
            self.assertEqual(got, [want] * len(extra), rt)

    def test_ears_lines_pass_with_or_without_a_category(self):
        self.check(["- [REQ-006] The system SHALL keep the order.", "- **REQ-006:** IF it fails THEN the system SHALL exit 1.",
                    "- [REQ-006] (Performance) The system SHALL process one record at a time."], True)

    def test_another_subject_or_form_fails(self):
        self.check(["- [REQ-006] The README SHALL document the command.", "- [REQ-006] (Usability) Errors are readable.",
                    "- [REQ-006] The system should be fast."], False)


if __name__ == "__main__":
    unittest.main()
