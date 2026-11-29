"""Tests for plugin/skills/audit/scripts/doc_staleness.py. Run from the repo root:

    python3 -m unittest discover -s plugin/tests -v

stdlib only. Each test builds a throwaway git repo with a fixed author and fixed dates.
"""
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "audit" / "scripts" / "doc_staleness.py"
DAY = 86400
T0 = 1_700_000_000  # fixed epoch for the first commit


class Repo:
    def __init__(self):
        self.path = tempfile.mkdtemp(prefix="doc-staleness-")
        self.clock = T0
        self._git("init", "-q")

    def _git(self, *args, when=None):
        when = self.clock if when is None else when
        env = dict(os.environ)
        for k in list(env):
            if k.startswith("GIT_"):
                del env[k]
        env.update(
            GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="test@example.com",
            GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="test@example.com",
            GIT_AUTHOR_DATE=f"{when} +0000", GIT_COMMITTER_DATE=f"{when} +0000",
            GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
        )
        out = subprocess.run(["git", *args], cwd=self.path, env=env, check=True,
                             capture_output=True, text=True)
        return out.stdout.strip()

    def write(self, rel, text="x\n"):
        p = Path(self.path, rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def commit(self, msg, advance_days=1, **files):
        self.clock += advance_days * DAY
        for rel, text in files.items():
            self.write(rel.replace("__", "/"), text)
        self._git("add", "-A")
        self._git("commit", "-q", "--allow-empty", "-m", msg)
        return self._git("rev-parse", "HEAD")

    def audit(self, text):
        self.write(".ffflow/audit.yaml", text)

    def run(self, *args):
        proc = subprocess.run([sys.executable, str(SCRIPT), "--root", self.path, *args],
                              capture_output=True, text=True)
        return proc.returncode, proc.stdout, proc.stderr

    def run_json(self, *args):
        rc, out, err = self.run("--json", *args)
        return rc, json.loads(out)

    def cleanup(self):
        shutil.rmtree(self.path, ignore_errors=True)


def registry(**docs):
    lines = ["version: 1", "max_age_days: 90", "ignore:", "  - node_modules/**", "", "auditors:",
             "  claude-md:", "    files:"]
    for path, (commit, scope) in docs.items():
        lines += [f"      {path}:", f"        commit: {commit}",
                  "        date: 2026-05-15T10:30:00Z  # comment"]
        if scope is not None:
            lines.append("        scope: [" + ", ".join(f'"{s}"' for s in scope) + "]")
    lines += ["  tech-debt:", "    findings:", "      - file: src/a.py", "        line: 42",
              "        status: open"]
    return "\n".join(lines) + "\n"


class DocStalenessTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.cleanup)
        self.stamp = self.repo.commit("init", **{
            "CLAUDE.md": "# root\n", "src__auth__CLAUDE.md": "# auth\n",
            "src__auth__login.py": "a\n", "src__billing__pay.py": "b\n"})

    def register(self, root_scope=("src/auth/**/*",)):
        self.repo.audit(registry(**{
            "src/auth/CLAUDE.md": (self.stamp, None),
            "CLAUDE.md": (self.stamp, list(root_scope)),
        }))

    def test_fresh_when_nothing_changed(self):
        self.register()
        self.repo.commit("unrelated", **{"README.md": "hi\n"})
        rc, out = self.repo.run_json()
        self.assertEqual(rc, 0)
        self.assertEqual(out["status"], "pass")
        self.assertEqual({d["file"]: d["status"] for d in out["docs"]},
                         {"CLAUDE.md": "fresh", "src/auth/CLAUDE.md": "fresh"})

    def test_small_recent_drift_is_fresh(self):
        self.register()
        self.repo.commit("touch auth", **{"src__auth__login.py": "a2\n"})
        rc, out = self.repo.run_json()
        self.assertEqual(rc, 0)
        auth = next(d for d in out["docs"] if d["file"] == "src/auth/CLAUDE.md")
        self.assertEqual((auth["status"], auth["commits"]), ("fresh", 1))

    def test_stale_by_commit_count(self):
        self.register()
        for i in range(6):
            self.repo.commit(f"auth {i}", **{"src__auth__login.py": f"a{i}\n"})
        rc, out = self.repo.run_json()
        self.assertEqual(rc, 1)
        self.assertEqual(out["status"], "fail")
        stale = {d["file"] for d in out["docs"] if d["status"] == "stale"}
        self.assertEqual(stale, {"src/auth/CLAUDE.md", "CLAUDE.md"})
        rc, text, _ = self.repo.run()
        self.assertEqual(rc, 1)
        self.assertIn("STALE src/auth/CLAUDE.md: 6 commits touched scope (limit 5)", text)

    def test_stale_by_age_of_drift(self):
        self.register()
        self.repo.commit("auth once", **{"src__auth__login.py": "a2\n"})
        self.repo.commit("later, elsewhere", advance_days=40, **{"README.md": "hi\n"})
        rc, out = self.repo.run_json()
        self.assertEqual(rc, 1)
        auth = next(d for d in out["docs"] if d["file"] == "src/auth/CLAUDE.md")
        self.assertEqual(auth["status"], "stale")
        self.assertIn("40 days", auth["reason"])
        # thresholds are configurable
        rc, _ = self.repo.run_json("--max-days", "60")
        self.assertEqual(rc, 0)

    def test_editing_the_doc_itself_is_not_drift(self):
        self.register()
        for i in range(6):
            self.repo.commit(f"doc {i}", **{"src__auth__CLAUDE.md": f"# auth {i}\n"})
        rc, out = self.repo.run_json()
        self.assertEqual(rc, 0, out)

    def test_changes_outside_registered_scopes_do_not_count(self):
        self.register()
        for i in range(10):
            self.repo.commit(f"billing {i}", **{"src__billing__pay.py": f"b{i}\n"})
        rc, out = self.repo.run_json()
        self.assertEqual(rc, 0, out)

    def test_unregistered_claude_md_is_noted_not_failed(self):
        self.repo.commit("billing doc", **{"src__billing__CLAUDE.md": "# billing\n"})
        self.register()
        for i in range(10):
            self.repo.commit(f"billing {i}", **{"src__billing__pay.py": f"b{i}\n"})
        rc, out = self.repo.run_json()
        self.assertEqual(rc, 0)
        self.assertEqual(out["unregistered"], ["src/billing/CLAUDE.md"])
        rc, text, _ = self.repo.run()
        self.assertIn("note: src/billing/CLAUDE.md is not registered", text)

    def _lost_stamp(self, date_line):
        self.repo.audit("auditors:\n  claude-md:\n    files:\n      src/auth/CLAUDE.md:\n"
                        f"        commit: {'deadbeef' * 5}\n" + date_line)

    def test_lost_stamp_commit_falls_back_to_date(self):
        # A squash merge dropped the stamped commit; the entry's date still bounds the drift.
        stamp_day = self.repo.clock + DAY // 2
        for i in range(6):
            self.repo.commit(f"auth {i}", **{"src__auth__login.py": f"a{i}\n"})
        when = datetime.datetime.fromtimestamp(stamp_day, datetime.timezone.utc)
        self._lost_stamp(f"        date: {when.strftime('%Y-%m-%dT%H:%M:%SZ')}  # comment\n")
        rc, out = self.repo.run_json()
        self.assertEqual(rc, 1)
        doc = out["docs"][0]
        self.assertEqual((doc["status"], doc["commits"], doc["basis"]), ("stale", 6, "date"))
        self.assertIn("counted since date", doc["reason"])
        # A date after all the scope commits: no drift, so fresh.
        later = datetime.datetime.fromtimestamp(self.repo.clock + DAY, datetime.timezone.utc)
        self._lost_stamp(f"        date: {later.strftime('%Y-%m-%d')}\n")
        rc, out = self.repo.run_json()
        self.assertEqual(rc, 0, out)
        self.assertEqual(out["docs"][0]["status"], "fresh")

    def test_lost_stamp_commit_without_date_warns_and_passes(self):
        self._lost_stamp("")
        rc, out = self.repo.run_json()
        self.assertEqual(rc, 0)
        self.assertEqual(out["status"], "pass")
        self.assertEqual(out["docs"][0]["status"], "warning")
        self.assertIn("not found", out["docs"][0]["reason"])
        rc, text, _ = self.repo.run()
        self.assertEqual(rc, 0)
        self.assertIn("WARN src/auth/CLAUDE.md", text)
        self.assertIn("1 warning", text)

    def test_malformed_audit_yaml_exits_2(self):
        self.repo.audit("auditors:\n  claude-md:\n    files:\n      CLAUDE.md: &anchor\n        commit: x\n")
        rc, out, err = self.repo.run()
        self.assertEqual(rc, 2)
        self.assertIn("cannot parse", err)
        self.assertIn("line 4", err)
        rc, out, _ = self.repo.run("--json")
        self.assertEqual(rc, 2)
        self.assertEqual(json.loads(out)["status"], "error")

    def test_entry_without_commit_exits_2(self):
        self.repo.audit("auditors:\n  claude-md:\n    files:\n      CLAUDE.md:\n        scope: [\"**/*\"]\n")
        rc, _, err = self.repo.run()
        self.assertEqual(rc, 2)
        self.assertIn("needs a 'commit'", err)

    def test_no_audit_yaml_passes(self):
        rc, text, _ = self.repo.run()
        self.assertEqual(rc, 0)
        self.assertIn("nothing registered", text)

    def test_not_a_git_repo_exits_2(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        proc = subprocess.run([sys.executable, str(SCRIPT), "--root", d], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)

    def test_read_only(self):
        self.register()
        self.repo.commit("auth", **{"src__auth__login.py": "a2\n"})
        before = self.repo._git("status", "--porcelain")
        audit_before = Path(self.repo.path, ".ffflow/audit.yaml").read_bytes()
        self.repo.run()
        self.assertEqual(self.repo._git("status", "--porcelain"), before)
        self.assertEqual(Path(self.repo.path, ".ffflow/audit.yaml").read_bytes(), audit_before)


if __name__ == "__main__":
    unittest.main()
