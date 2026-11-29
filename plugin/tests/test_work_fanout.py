"""Tests for skills/work-fanout/same_file.py. Run from the repo root:

    python3 -m unittest discover -s plugin/tests -v
"""
import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "work-fanout" / "same_file.py"
_spec = importlib.util.spec_from_file_location("same_file", SCRIPT)
sf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sf)

L0_BODY = """# Task 1: Add password complexity validator

## Behavioral scope
Spec: `docs/specs/auth.md` §"Password complexity" (new section to be written).

## Implementation scope
- New module: `src/auth/password_validator.py`
- Modified: `src/auth/signup.py` — call validator before persisting.
- Test: `tests/auth/test_password_validator.py`.

## Out of scope
- UI error messaging changes in `src/ui/signup_form.tsx`

## Acceptance
- [ ] `src/other.py` mentioned outside scope
"""


def task(id_, files, deps=()):
    body = "## Implementation scope\n" + "\n".join("- `%s`" % f for f in files)
    return {"id": id_, "body": body, "depends_on": list(deps)}


class PlannedFiles(unittest.TestCase):
    def test_reads_scope_sections_only(self):
        self.assertEqual(sf.planned_files(L0_BODY), [
            "docs/specs/auth.md",
            "src/auth/password_validator.py",
            "src/auth/signup.py",
            "tests/auth/test_password_validator.py",
        ])

    def test_ignores_non_paths(self):
        body = "## Implementation scope\n- `PasswordPolicy` `Given a user` `@RID-1` `https://x.io/a` `src/a.py:42` `t/x.py::test_y`"
        self.assertEqual(sf.planned_files(body), ["src/a.py", "t/x.py"])

    def test_no_scope_section(self):
        self.assertEqual(sf.planned_files("# Task\n\nTouches `src/a.py`."), [])


class Overlap(unittest.TestCase):
    def test_kinds(self):
        self.assertTrue(sf.paths_overlap("src/a.py", "src/a.py"))
        self.assertTrue(sf.paths_overlap("src/auth/", "src/auth/x.py"))
        self.assertTrue(sf.paths_overlap("src/*.py", "src/a.py"))
        self.assertTrue(sf.paths_overlap("signup.py", "src/auth/signup.py"))
        self.assertFalse(sf.paths_overlap("src/a.py", "src/ab.py"))
        self.assertFalse(sf.paths_overlap("src/auth/", "src/authz/x.py"))


class Plan(unittest.TestCase):
    def test_disjoint_tasks_share_a_wave(self):
        r = sf.plan([task("1", ["a.py"]), task("2", ["b.py"])])
        self.assertEqual(r["added_deps"], [])
        self.assertEqual(r["waves"], [["1", "2"]])

    def test_overlap_serializes_later_task(self):
        r = sf.plan([task("1", ["src/a.py"]), task("2", ["src/a.py", "src/b.py"]), task("3", ["c.py"])])
        self.assertEqual(r["added_deps"], [{"task": "2", "after": "1", "files": ["src/a.py"]}])
        self.assertEqual(r["waves"], [["1", "3"], ["2"]])

    def test_existing_dependency_needs_no_edge(self):
        r = sf.plan([task("1", ["a.py"]), task("2", ["a.py"], deps=["1"])])
        self.assertEqual(len(r["overlaps"]), 1)
        self.assertEqual(r["added_deps"], [])

    def test_order_follows_dependencies_not_input(self):
        r = sf.plan([task("2", ["a.py"], deps=["1"]), task("1", ["b.py"]), task("3", ["a.py"])])
        # 1 runs first, then 2 (dep); 3 shares a.py with 2 and comes later in order.
        self.assertEqual(r["added_deps"], [{"task": "3", "after": "2", "files": ["a.py"]}])
        self.assertEqual(r["waves"], [["1"], ["2"], ["3"]])

    def test_unscoped_reported(self):
        r = sf.plan([{"id": "9", "body": "no scope here"}])
        self.assertEqual(r["unscoped"], ["9"])

    def test_cycle_raises(self):
        with self.assertRaises(ValueError):
            sf.plan([task("1", [], deps=["2"]), task("2", [], deps=["1"])])


class Actual(unittest.TestCase):
    def test_collisions(self):
        r = sf.actual({"1": ["a.py", "b.py"], "2": ["b.py"], "3": ["c.py"]})
        self.assertEqual(r["collisions"], [{"a": "1", "b": "2", "files": ["b.py"]}])


if __name__ == "__main__":
    unittest.main()
