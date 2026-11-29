"""The work skills agree with each other about config keys and flags. Run from the repo root:

    python3 -m unittest discover -s plugin/tests -v

- Every `review.*` key any skill mentions is a row in self-review's config table;
  every `fanout.*` key is a row in work-fanout's.
- `--followup` is on the usage lines of both work-issue and work-epic.
- Every reviewer name has its own heading in self-review.
"""
import re
import unittest
from pathlib import Path

SKILLS = Path(__file__).resolve().parent.parent / "skills"
OWNERS = {"review": "self-review", "fanout": "work-fanout"}
REVIEWERS = ("self", "blind", "adversarial", "refuter")

_SPAN = re.compile(r"`([^`\n]+)`")
_KEY = re.compile(r"(?<![\w-])((?:review|fanout)(?:\.[a-z_]+)+)")


def _skill(name):
    return (SKILLS / name / "SKILL.md").read_text()


def mentioned_keys():
    keys = {}
    for path in SKILLS.rglob("*.md"):
        for span in _SPAN.findall(path.read_text()):
            for key in _KEY.findall(span):
                if not key.endswith(".md"):
                    keys.setdefault(key, set()).add(path.parent.name)
    return keys


def table_keys(text):
    return {k for line in text.splitlines() if line.startswith("|")
            for span in _SPAN.findall(line) for k in _KEY.findall(span)}


def usage_lines(text):
    m = re.search(r"^## Usage\n(.*?)(?=^## )", text, re.S | re.M)
    return m.group(1).splitlines() if m else []


class ConfigKeys(unittest.TestCase):
    def test_keys_documented_by_owner(self):
        keys = mentioned_keys()
        self.assertTrue(keys, "no review.* or fanout.* keys found")
        documented = {p: table_keys(_skill(s)) for p, s in OWNERS.items()}
        for key, where in sorted(keys.items()):
            prefix = key.split(".")[0]
            with self.subTest(key=key):
                self.assertIn(key, documented[prefix],
                              "%s (used in %s) is not in %s's config table"
                              % (key, ", ".join(sorted(where)), OWNERS[prefix]))


class Followup(unittest.TestCase):
    def test_usage_lines(self):
        for skill in ("work-issue", "work-epic"):
            with self.subTest(skill=skill):
                lines = usage_lines(_skill(skill))
                self.assertTrue(any("/fff:%s" % skill in l and "--followup" in l for l in lines),
                                "%s has no --followup usage line" % skill)


class Reviewers(unittest.TestCase):
    def test_each_reviewer_has_a_heading(self):
        text = _skill("self-review")
        for name in REVIEWERS:
            with self.subTest(reviewer=name):
                self.assertRegex(text, r"(?m)^#{3,4} %s$" % name)


if __name__ == "__main__":
    unittest.main()
