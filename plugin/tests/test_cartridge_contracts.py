"""Cartridge manifests and per-port contracts. Run from the repo root:

    python3 -m unittest discover -s plugin/tests -v

stdlib only. Tests the checker in plugin/skills/cartridges/contracts.py, which projects
run on their own cartridges (--check / --list). The interface (ports, lookup rule,
manifest) is defined in plugin/docs/cartridges.md.
"""
import importlib.util
import re
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
SKILLS = PLUGIN / "skills"
_spec = importlib.util.spec_from_file_location("contracts", SKILLS / "cartridges" / "contracts.py")
contracts = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(contracts)

PORTS, RECIPE_PORTS, VERBS = contracts.PORTS, contracts.RECIPE_PORTS, contracts.VERBS
check_file, check_dir, listing = contracts.check_file, contracts.check_dir, contracts.listing
shipped, parse_manifest, plugin_version = contracts.shipped, contracts.parse_manifest, contracts.plugin_version
in_range, parse_range, recipe_headings = contracts.in_range, contracts.parse_range, contracts.recipe_headings

LOOKUP_RULE = ("Look for `.ffflow/cartridges/<port>/<name>.md` in the project first, then the "
               "shipped cartridge; if the project's copy is used, print "
               "`cartridge <port>/<name>: project-local (.ffflow/cartridges/…)`.")
# Skills that load a cartridge, and so must state the lookup rule verbatim.
LOADERS = ("plan-capture", "work-issue", "work-epic", "work-fanout", "audit", "stack",
           "stack-init", "stack-assess", "justfile", "init-ffflow", "adopt-ffflow")


# --- tests ------------------------------------------------------------------

class ShippedCartridges(unittest.TestCase):
    def test_every_cartridge_file_belongs_to_exactly_one_port(self):
        claimed = {}
        for port in PORTS:
            for path in shipped(port).values():
                claimed.setdefault(path, []).append(port)
        for path in SKILLS.glob("*/cartridges/**/*.md"):
            with self.subTest(path=str(path.relative_to(PLUGIN))):
                self.assertEqual(len(claimed.get(path, [])), 1, claimed.get(path))

    def test_manifest_and_port_contract(self):
        version = plugin_version()
        stacks = set(shipped("stack"))
        for port in PORTS:
            found = shipped(port)
            self.assertTrue(found, f"no shipped cartridges for {port}")
            for name, path in found.items():
                with self.subTest(cartridge=f"{port}/{name}"):
                    problems, warnings = check_file(path, port, name, version=version,
                                                    strict=True, known_stacks=stacks)
                    self.assertEqual(problems + warnings, [])

    def test_tracker_and_recipe_ports_declare_provides(self):
        for port in ("tracker",) + RECIPE_PORTS:
            for name, path in shipped(port).items():
                with self.subTest(cartridge=f"{port}/{name}"):
                    self.assertTrue(parse_manifest(path.read_text())[0].get("provides"))


class LoadingSkillsStateTheRule(unittest.TestCase):
    def test_lookup_rule_is_verbatim(self):
        for skill in LOADERS:
            with self.subTest(skill=skill):
                self.assertIn(LOOKUP_RULE, (SKILLS / skill / "SKILL.md").read_text())

    def test_every_skill_naming_a_cartridge_path_is_a_loader(self):
        for path in SKILLS.glob("*/SKILL.md"):
            text = path.read_text()
            if re.search(r"cartridges/(<|\w[\w-]*\.md)", text) and "../audit/cartridges/" not in text:
                with self.subTest(skill=path.parent.name):
                    self.assertIn(path.parent.name, LOADERS)


class Manifest(unittest.TestCase):
    def test_flow_and_block_lists(self):
        fields, body, problems = parse_manifest(
            "---\nname: x\nport: audit\nffflow: \">=0.5.0\"\nprovides:\n  - one\n  - two\n---\n# X\n")
        self.assertEqual(problems, [])
        self.assertEqual(fields["provides"], ["one", "two"])
        flow = parse_manifest("---\nname: x\nprovides: [a-b, c]\n---\n")[0]
        self.assertEqual(flow["provides"], ["a-b", "c"])
        self.assertEqual(fields["ffflow"], ">=0.5.0")
        self.assertEqual(body.strip(), "# X")

    def test_ranges(self):
        self.assertTrue(in_range("0.5.0", ">=0.5.0"))
        self.assertFalse(in_range("0.4.4", ">=0.5.0"))
        self.assertTrue(in_range("0.9.1", ">=0.5.0 <1.0.0"))
        self.assertFalse(in_range("1.0.0", ">=0.5.0 <1.0.0"))
        self.assertIsNone(parse_range("^0.5"))

    def test_prerelease_ranges(self):
        self.assertIsNotNone(parse_range(">=0.5.0-rc1"))
        self.assertIsNotNone(parse_range(">=0.5.0-rc.1 <1.0.0-0"))
        self.assertTrue(in_range("0.5.0-rc2", ">=0.5.0-rc1"))
        self.assertTrue(in_range("0.5.0", ">=0.5.0-rc1"))
        self.assertFalse(in_range("0.5.0-rc1", ">=0.5.0"))
        self.assertFalse(in_range("0.5.0-alpha", ">=0.5.0-rc1"))
        self.assertTrue(in_range("0.5.0-rc.10", ">0.5.0-rc.9"))   # numeric identifiers compare as numbers
        self.assertTrue(in_range("0.5.0-rc.1", ">0.5.0-1"))       # numeric before alphanumeric
        self.assertTrue(in_range("0.5.0+build.7", "=0.5.0"))      # build metadata ignored
        self.assertIsNone(parse_range(">=0.5.0-"))

    def test_recipe_headings(self):
        body = ("```just\n# c\ndeploy ENV: (_guard ENV)\n    x\npromote VERSION='':\n"
                "alias lic := licenses\nv := \"1\"\n```\n```yaml\nnotarecipe: 1\n```\n")
        self.assertEqual(recipe_headings(body), {"deploy", "promote"})


TRACKER = ("---\nname: youtrack\nport: tracker\nffflow: \">=0.5.0\"\n---\n# YouTrack\n\n"
           "## Capabilities\n\n```yaml\nsub_issues: false\nproject_fields: false\n"
           "closes_keyword: never\nissue_ref: '^[A-Z]+-[0-9]+$'\ntransports: [rest]\n```\n\n## Verbs\n\n"
           + "".join(f"### {v}\n\nCall the REST API.\n\n" for v in VERBS))


class ProjectCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="cartridges-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp))

    def _put(self, rel, text):
        p = self.tmp / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def test_valid_new_tracker_passes(self):
        self._put("tracker/youtrack.md", TRACKER)
        self.assertEqual(check_dir(self.tmp, "0.5.0"), {"tracker/youtrack.md": ([], [])})

    def test_override_by_name_and_nested_justfile_part(self):
        self._put("affected/git-diff.md", "---\nname: git-diff\nport: affected\nffflow: \">=0.5.0\"\n"
                  "provides: [affected]\n---\n```just\naffected:\n    git diff --name-only\n```\n")
        self._put("justfile/tier-1-quality/go.md", "---\nname: tier-1-quality/go\nport: justfile\n"
                  "ffflow: \">=0.5.0\"\nprovides: [loc]\n---\n```just\nloc:\n    gocloc .\n```\n")
        self.assertEqual({k: v[0] for k, v in check_dir(self.tmp, "0.5.0").items()},
                         {"affected/git-diff.md": [], "justfile/tier-1-quality/go.md": []})

    def test_broken_cartridges_say_why(self):
        self._put("tracker/broken.md", "---\nname: brokn\nport: tracker\n---\n# B\n")
        self._put("deploy/fly.md", TRACKER)
        self._put("runtime/podman.md", "# no manifest\n")
        res = check_dir(self.tmp, "0.5.0")
        broken = res["tracker/broken.md"][0]
        self.assertIn("manifest lacks 'ffflow'", broken)
        self.assertIn("name is 'brokn' but the file is named 'broken'", broken)
        self.assertIn("missing '## Verbs' section", broken)
        self.assertTrue(res["deploy/fly.md"][0][0].startswith("'deploy' is not a port"))
        self.assertTrue(res["runtime/podman.md"][0][0].startswith("no manifest"))

    def test_version_outside_range_only_warns(self):
        self._put("tracker/youtrack.md", TRACKER.replace(">=0.5.0", ">=9.0.0"))
        problems, warnings = check_dir(self.tmp, "0.5.0")["tracker/youtrack.md"]
        self.assertEqual(problems, [])
        self.assertTrue(warnings and "excludes fff 0.5.0" in warnings[0])

    def test_reads_field_is_unknown(self):
        self._put("tracker/youtrack.md", TRACKER.replace("ffflow: \">=0.5.0\"\n",
                                                         "ffflow: \">=0.5.0\"\nreads: [tracker.transport]\n"))
        problems, warnings = check_dir(self.tmp, "0.5.0")["tracker/youtrack.md"]
        self.assertEqual(problems, [])
        self.assertTrue(any("unknown manifest field 'reads'" in w for w in warnings), warnings)

    def test_recipe_port_needs_its_recipes(self):
        self._put("runtime/podman.md", "---\nname: podman\nport: runtime\nffflow: \">=0.5.0\"\n"
                  "provides: [dev-up]\n---\n```just\ndev-up:\n    podman compose up -d\n```\n")
        self.assertIn("a runtime cartridge must provide 'dev-down'",
                      check_dir(self.tmp, "0.5.0")["runtime/podman.md"][0])

    def test_listing_marks_overrides(self):
        self._put(".ffflow/cartridges/tracker/youtrack.md", TRACKER)
        self._put(".ffflow/cartridges/tracker/jira.md", TRACKER)
        lines = listing(self.tmp)
        self.assertIn("  youtrack                     project-local", lines)
        self.assertIn("  jira                         project-local, overrides shipped", lines)
        self.assertIn("  github-issues                shipped", lines)


if __name__ == "__main__":
    unittest.main()
