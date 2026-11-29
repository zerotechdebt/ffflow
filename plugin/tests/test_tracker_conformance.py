"""Tracker-protocol conformance for capture cartridges. Run from the repo root:

    python3 -m unittest discover -s plugin/tests -v

stdlib only. `check_cartridge(path)` takes any cartridge file, so project-local
cartridges can reuse it. The protocol itself is defined in
plugin/skills/plan-capture/SKILL.md ("Tracker protocol").
"""
import re
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
CARTRIDGES = PLUGIN / "skills" / "plan-capture" / "cartridges"
WORK_SKILLS = ("work-issue", "work-epic", "work-fanout")

VERBS = ("create-epic", "create-task", "link", "view",
         "list-children", "comment", "transition", "close")
CAPABILITIES = ("sub_issues", "project_fields", "closes_keyword", "issue_ref", "transports")

_KEY = re.compile(r"^\s*(?:[-*]\s+)?`?([a-z_]+)`?\s*:\s*(.*)$")


def _sections(text):
    """Map each `## ` heading to its body lines, ignoring headings inside code fences."""
    sections, current, fenced = {}, None, False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif not fenced and line.startswith("## "):
            current = line[3:].strip()
            sections[current] = []
            continue
        if current is not None:
            sections[current].append(line)
    return sections


def _verb_bodies(lines):
    """Map each `### <verb>` heading under ## Verbs to its non-blank body lines."""
    bodies, current, fenced = {}, None, False
    for line in lines:
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif not fenced and line.startswith("### "):
            words = line[4:].strip().strip("`").split()
            current = words[0].strip("`") if words else ""
            bodies[current] = []
            continue
        if current is not None and line.strip():
            bodies[current].append(line)
    return bodies


def _unquote(value):
    value = value.strip()
    if value[:1] in ("'", '"', "`"):
        end = value.find(value[0], 1)
        return value[1:end] if end > 0 else value[1:]
    return value.split(" #")[0].strip()


def capabilities(path):
    """Return the {key: raw value} pairs found in a cartridge's ## Capabilities section."""
    found = {}
    for line in _sections(Path(path).read_text()).get("Capabilities", []):
        m = _KEY.match(line)
        if m and m.group(1) in CAPABILITIES and m.group(1) not in found:
            found[m.group(1)] = m.group(2)
    return found


def check_cartridge(path):
    """Return a list of conformance problems for one cartridge file; empty means it conforms."""
    sections = _sections(Path(path).read_text())
    problems = []
    if "Verbs" not in sections:
        problems.append("missing '## Verbs' section")
    else:
        bodies = _verb_bodies(sections["Verbs"])
        for verb in VERBS:
            if verb not in bodies:
                problems.append(f"missing '### {verb}' under ## Verbs")
            elif not bodies[verb]:
                problems.append(f"'### {verb}' is empty; define it or write 'Unsupported: <reason>'")
    if "Capabilities" not in sections:
        problems.append("missing '## Capabilities' section")
    else:
        caps = capabilities(path)
        for key in CAPABILITIES:
            if key not in caps:
                problems.append(f"## Capabilities lacks '{key}'")
        if "issue_ref" in caps:
            try:
                re.compile(_unquote(caps["issue_ref"]))
            except re.error as e:
                problems.append(f"issue_ref is not a valid regex: {e}")
    return problems


def issue_ref_pattern(path):
    return re.compile(_unquote(capabilities(path)["issue_ref"]))


class ShippedCartridgesConform(unittest.TestCase):
    def test_every_cartridge_defines_every_verb_and_capability(self):
        paths = sorted(CARTRIDGES.glob("*.md"))
        self.assertTrue(paths, f"no cartridges found under {CARTRIDGES}")
        for path in paths:
            with self.subTest(cartridge=path.name):
                self.assertEqual(check_cartridge(path), [])

    def test_issue_refs_match_their_backend(self):
        cases = {
            "github-issues.md": (["#42", "42"], ["PROJ-123", "docs/tasks/a/task-1.md"]),
            "jira.md": (["PROJ-123"], ["#42", "42"]),
            "linear.md": (["ENG-7"], ["#42", "eng-7"]),
            "markdown.md": (["docs/tasks/mvp/phase-2/task-1.md"], ["#42", "ENG-7"]),
        }
        for name, (good, bad) in cases.items():
            pattern = issue_ref_pattern(CARTRIDGES / name)
            for ref in good:
                with self.subTest(cartridge=name, ref=ref):
                    self.assertTrue(pattern.search(ref))
            for ref in bad:
                with self.subTest(cartridge=name, ref=ref):
                    self.assertFalse(pattern.search(ref))


class CheckerCatchesProblems(unittest.TestCase):
    def _write(self, text):
        f = tempfile.NamedTemporaryFile("w", suffix=".md", delete=False)
        f.write(text)
        f.close()
        self.addCleanup(Path(f.name).unlink)
        return f.name

    def _full(self):
        verbs = "\n".join(f"### {v}\n\nDo it.\n" for v in VERBS)
        caps = "\n".join(f"{k}: x" for k in CAPABILITIES if k != "issue_ref")
        return (f"# C\n\n## Capabilities\n\n```yaml\n{caps}\nissue_ref: '^#?[0-9]+$'\n```\n\n"
                f"## Verbs\n\n{verbs}")

    def test_conforming_cartridge_passes(self):
        self.assertEqual(check_cartridge(self._write(self._full())), [])

    def test_missing_verb_is_reported(self):
        text = self._full().replace("### close\n\nDo it.\n", "")
        self.assertIn("missing '### close' under ## Verbs", check_cartridge(self._write(text)))

    def test_silent_verb_is_reported(self):
        text = self._full().replace("### link\n\nDo it.\n", "### link\n\n")
        self.assertTrue(any("'### link' is empty" in p for p in check_cartridge(self._write(text))))

    def test_unsupported_verb_counts_as_defined(self):
        text = self._full().replace("### link\n\nDo it.\n", "### link\n\nUnsupported: no links here.\n")
        self.assertEqual(check_cartridge(self._write(text)), [])

    def test_missing_capability_is_reported(self):
        text = self._full().replace("transports: x\n", "")
        self.assertIn("## Capabilities lacks 'transports'", check_cartridge(self._write(text)))

    def test_headings_inside_code_fences_are_ignored(self):
        text = self._full().replace("### view\n\nDo it.\n", "```\n### view\n```\n")
        self.assertIn("missing '### view' under ## Verbs", check_cartridge(self._write(text)))


class WorkSkillsUseVerbs(unittest.TestCase):
    def test_no_direct_gh_issue_calls(self):
        for skill in WORK_SKILLS:
            path = PLUGIN / "skills" / skill / "SKILL.md"
            with self.subTest(skill=skill):
                hits = [f"{n}: {line.strip()}" for n, line in
                        enumerate(path.read_text().splitlines(), 1) if "gh issue " in line]
                self.assertEqual(hits, [], f"{skill} calls gh issue directly; use a cartridge verb")


if __name__ == "__main__":
    unittest.main()
