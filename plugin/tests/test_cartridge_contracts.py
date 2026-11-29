"""Cartridge manifests and per-port contracts. Run from the repo root:

    python3 -m unittest discover -s plugin/tests -v

stdlib only. The same checks run on a project's own cartridges:

    python3 plugin/tests/test_cartridge_contracts.py --check <project>/.ffflow/cartridges
    python3 plugin/tests/test_cartridge_contracts.py --list <project>

The interface (ports, lookup rule, manifest) is defined in plugin/docs/cartridges.md.
"""
import argparse
import importlib.util
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
SKILLS = PLUGIN / "skills"

# port → (shipped directory under plugin/skills, globs naming its cartridges)
PORTS = {
    "tracker": ("plan-capture/cartridges", ("*.md",)),
    "audit": ("audit/cartridges", ("*.md",)),
    "stack": ("stack/cartridges", ("*.md",)),
    "justfile": ("justfile/cartridges", ("*.md", "tier-*/*.md")),
    "affected": ("justfile/cartridges/affected", ("*.md",)),
    "deploy-target": ("justfile/cartridges/tier-3-advanced/targets", ("*.md",)),
    "runtime": ("justfile/cartridges/tier-3-advanced/runtime", ("*.md",)),
}
RECIPE_PORTS = ("justfile", "affected", "deploy-target", "runtime")
REQUIRED_RECIPES = {"affected": ("affected",), "deploy-target": ("deploy",),
                    "runtime": ("dev-up", "dev-down")}
FIELDS = ("name", "port", "ffflow", "reads", "provides")
REQUIRED_FIELDS = ("name", "port", "ffflow")
LEVELS = ("L0", "L1", "L2", "L3")

LOOKUP_RULE = ("Look for `.ffflow/cartridges/<port>/<name>.md` in the project first, then the "
               "shipped cartridge; if the project's copy is used, print "
               "`cartridge <port>/<name>: project-local (.ffflow/cartridges/…)`.")
# Skills that load a cartridge, and so must state the lookup rule verbatim.
LOADERS = ("plan-capture", "work-issue", "work-epic", "work-fanout", "audit", "stack",
           "stack-init", "stack-assess", "justfile", "init-ffflow", "adopt-ffflow")

_NAME = re.compile(r"^[a-z0-9][a-z0-9-]*(/[a-z0-9][a-z0-9-]*)*$")
_TYPE = re.compile(r"^[a-z][a-z0-9-]*$")
_KEYPATH = re.compile(r"^[a-z_][a-z0-9_]*(\.[a-z_][a-z0-9_]*)*$")
_CMP = re.compile(r"^(>=|<=|>|<|=)?(\d+)\.(\d+)\.(\d+)$")
_RECIPE = re.compile(r"^@?([A-Za-z_][A-Za-z0-9_-]*)(?:\s+[^:]*?)?:(?!=)")


def _load_tracker():
    spec = importlib.util.spec_from_file_location(
        "test_tracker_conformance", Path(__file__).resolve().parent / "test_tracker_conformance.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


tracker = _load_tracker()


# --- manifest ---------------------------------------------------------------

def _scalar(raw):
    raw = raw.strip()
    if raw[:1] in ("'", '"'):
        end = raw.find(raw[0], 1)
        return raw[1:end] if end > 0 else raw[1:]
    return raw.split(" #")[0].strip()


def parse_manifest(text):
    """Return (fields, body, problems). Fields are str or list of str."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text, ["no manifest: the file must start with a '---' frontmatter block"]
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        return {}, text, ["manifest is not closed with '---'"]
    fields, problems, key = {}, [], None
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        item = re.match(r"^\s+-\s+(.*)$", line)
        if item and key is not None and isinstance(fields.get(key), list):
            fields[key].append(_scalar(item.group(1)))
            continue
        m = re.match(r"^([a-z_]+):\s*(.*)$", line)
        if not m:
            problems.append(f"manifest line not understood: {line.strip()!r}")
            continue
        key, raw = m.group(1), m.group(2).strip()
        if raw.startswith("["):
            inner = raw[1:raw.rfind("]")] if "]" in raw else raw[1:]
            fields[key] = [_scalar(v) for v in inner.split(",") if v.strip()]
        elif raw == "" or raw.startswith("#"):
            fields[key] = []
        else:
            fields[key] = _scalar(raw)
    return fields, "\n".join(lines[end + 1:]), problems


def parse_range(spec):
    """Return a list of (op, (x, y, z)), or None if the range doesn't parse."""
    parts = spec.split()
    out = []
    for part in parts:
        m = _CMP.match(part)
        if not m:
            return None
        out.append((m.group(1) or "=", tuple(int(g) for g in m.groups()[1:])))
    return out or None


def in_range(version, spec):
    v = tuple(int(x) for x in version.split(".")[:3])
    ops = {">=": v.__ge__, "<=": v.__le__, ">": v.__gt__, "<": v.__lt__, "=": v.__eq__}
    return all(ops[op](bound) for op, bound in parse_range(spec))


def plugin_version():
    return json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())["version"]


# --- body helpers -----------------------------------------------------------

def recipe_headings(body):
    """Recipe names defined in ```just (or unlabelled) code blocks."""
    names, fence = set(), None
    for line in body.splitlines():
        s = line.strip()
        if s.startswith("```"):
            fence = None if fence is not None else s[3:].strip()
            continue
        if fence in ("just", "") and line[:1] not in (" ", "\t"):
            m = _RECIPE.match(line)
            if m:
                names.add(m.group(1))
    return names


def _sections(body):
    return tracker._sections(body)


def _dimensions(body):
    """The top-level `key: value` pairs of the ## Dimensions YAML block."""
    out, inblock = {}, False
    for line in _sections(body).get("Dimensions", []):
        if line.strip().startswith("```"):
            if inblock:
                break
            inblock = True
            continue
        m = re.match(r"^([a-z_]+):\s*(\S.*)?$", line) if inblock else None
        if m and m.group(2):
            out[m.group(1)] = _scalar(m.group(2))
    return out


# --- checks -----------------------------------------------------------------

def check_file(path, port, name, version=None, strict=False, known_stacks=()):
    """Return (problems, warnings) for one cartridge.

    `port` and `name` are what its location says. `version`, when given, is the running fff
    version to test the `ffflow` range against (a warning, never a problem). `strict` is for
    shipped cartridges: unknown manifest fields are problems instead of warnings.
    """
    text = Path(path).read_text()
    fields, body, problems = parse_manifest(text)
    warnings = []
    if not fields and problems:
        return problems, warnings
    for f in REQUIRED_FIELDS:
        if f not in fields or fields[f] in ("", []):
            problems.append(f"manifest lacks '{f}'")
    for f in fields:
        if f not in FIELDS:
            (problems if strict else warnings).append(
                f"unknown manifest field '{f}' (fields: {', '.join(FIELDS)})")
    for f in ("name", "port", "ffflow"):
        if isinstance(fields.get(f), list) and fields[f]:
            problems.append(f"'{f}' must be a single value, not a list")
    for f in ("reads", "provides"):
        if f in fields and not isinstance(fields[f], list):
            fields[f] = [fields[f]]
    if fields.get("port") and fields["port"] != port:
        problems.append(f"port is '{fields['port']}' but the file is under '{port}'")
    if fields.get("name") and fields["name"] != name:
        problems.append(f"name is '{fields['name']}' but the file is named '{name}'")
    if not _NAME.match(name):
        problems.append(f"name '{name}' must be lowercase letters, digits and hyphens")
    rng = fields.get("ffflow")
    if isinstance(rng, str) and rng:
        if parse_range(rng) is None:
            problems.append(f"ffflow range '{rng}' doesn't parse (e.g. '>=0.5.0' or '>=0.5.0 <1.0.0')")
        elif version and not in_range(version, rng):
            warnings.append(f"ffflow range '{rng}' excludes fff {version}; skills warn and use it anyway")
    for key in fields.get("reads", []):
        if not _KEYPATH.match(key):
            problems.append(f"reads: '{key}' is not a dotted config key")
        elif key not in body and key.split(".")[-1] not in body:
            problems.append(f"reads: '{key}' is never mentioned in the cartridge")
    problems += _port_contract(port, name, fields, body, path, known_stacks)
    return problems, warnings


def _port_contract(port, name, fields, body, path, known_stacks):
    problems = []
    provides = fields.get("provides", [])
    if port == "tracker":
        problems += tracker.check_cartridge(path)
        if provides:
            bodies = tracker._verb_bodies(_sections(body).get("Verbs", []))
            for verb in provides:
                if verb not in tracker.VERBS:
                    problems.append(f"provides: '{verb}' is not a tracker verb")
                elif bodies.get(verb) and "Unsupported:" in bodies[verb][0]:
                    problems.append(f"provides: '{verb}' but its heading says Unsupported")
            for verb in tracker.VERBS:
                if verb not in provides and bodies.get(verb) and "Unsupported:" not in bodies[verb][0]:
                    problems.append(f"'{verb}' is defined but missing from provides:")
        return problems
    if port in RECIPE_PORTS and not provides:
        problems.append("provides: must list the recipes this cartridge defines")
    if provides:
        defined = recipe_headings(body)
        for recipe in provides:
            if recipe not in defined:
                problems.append(f"provides: '{recipe}' has no recipe heading in a ```just block")
    for recipe in REQUIRED_RECIPES.get(port, ()):
        if recipe not in provides:
            problems.append(f"a {port} cartridge must provide '{recipe}'")
    if port == "audit":
        if not _TYPE.match(name):
            problems.append(f"audit name '{name}' is its --type value: lowercase, hyphens, no '/'")
        if "Purpose" not in _sections(body):
            problems.append("missing '## Purpose' (says what it audits and when it applies)")
    if port == "stack":
        dims = _dimensions(body)
        if not dims:
            problems.append("missing '## Dimensions' YAML block")
        else:
            if dims.get("stack") != name:
                problems.append(f"## Dimensions says stack: {dims.get('stack')!r}, expected '{name}'")
            if "max_level" in dims and dims["max_level"] not in LEVELS:
                problems.append(f"max_level '{dims['max_level']}' is not one of {', '.join(LEVELS)}")
            if "extends" in dims and dims["extends"] not in known_stacks:
                problems.append(f"extends: '{dims['extends']}' is not a known stack")
    return problems


def shipped(port):
    """{name: path} of the shipped cartridges for one port."""
    base = SKILLS / PORTS[port][0]
    found = {}
    for pattern in PORTS[port][1]:
        for path in base.glob(pattern):
            found[path.relative_to(base).with_suffix("").as_posix()] = path
    return found


def local(root):
    """{(port, name): path} for every .md under a project's .ffflow/cartridges."""
    root = Path(root)
    found = {}
    for path in sorted(root.rglob("*.md")):
        rel = path.relative_to(root)
        if len(rel.parts) < 2:
            found[("", rel.with_suffix("").as_posix())] = path
            continue
        found[(rel.parts[0], Path(*rel.parts[1:]).with_suffix("").as_posix())] = path
    return found


def check_dir(root, version=None):
    """Check a project's .ffflow/cartridges. Returns {relative path: (problems, warnings)}."""
    root = Path(root)
    entries = local(root)
    stacks = set(shipped("stack")) | {n for (p, n) in entries if p == "stack"}
    results = {}
    for (port, name), path in entries.items():
        rel = path.relative_to(root).as_posix()
        if port not in PORTS:
            where = f"'{port}'" if port else "the top level"
            results[rel] = ([f"{where} is not a port (ports: {', '.join(PORTS)}); "
                             "use .ffflow/cartridges/<port>/<name>.md"], [])
            continue
        results[rel] = check_file(path, port, name, version=version, known_stacks=stacks)
    return results


def listing(project):
    """Lines describing every port's shipped and project-local cartridges."""
    root = Path(project) / ".ffflow" / "cartridges"
    entries = local(root) if root.is_dir() else {}
    lines = []
    for port in PORTS:
        ship = shipped(port)
        mine = {n: p for (pt, n), p in entries.items() if pt == port}
        lines.append(f"{port}:")
        for name in sorted(set(ship) | set(mine)):
            if name in mine and name in ship:
                src = "project-local, overrides shipped"
            elif name in mine:
                src = "project-local"
            else:
                src = "shipped"
            lines.append(f"  {name:<28} {src}")
    for (port, name), path in entries.items():
        if port not in PORTS:
            lines.append(f"not a port: {path.relative_to(root).as_posix()}")
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check or list FFFlow cartridges (plugin/docs/cartridges.md).")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", metavar="DIR", help="a project's .ffflow/cartridges directory")
    g.add_argument("--list", metavar="PROJECT", help="a project root; lists shipped and local cartridges")
    args = ap.parse_args(argv)
    if args.list:
        print("\n".join(listing(args.list)))
        return 0
    root = Path(args.check)
    if not root.is_dir():
        print(f"cartridges: {root} is not a directory", file=sys.stderr)
        return 2
    version = plugin_version()
    results = check_dir(root, version)
    if not results:
        print(f"cartridges: no cartridges under {root}")
        return 0
    failed = 0
    for rel, (problems, warnings) in sorted(results.items()):
        print(f"{'FAIL' if problems else 'ok  '} {rel}")
        for p in problems:
            print(f"     ✗ {p}")
        for w in warnings:
            print(f"     ! {w}")
        failed += bool(problems)
    print(f"{len(results) - failed} passed, {failed} failed (fff {version})")
    return 1 if failed else 0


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
            "---\nname: x\nport: audit\nffflow: \">=0.5.0\"\nreads: [a.b, c]\nprovides:\n  - one\n  - two\n---\n# X\n")
        self.assertEqual(problems, [])
        self.assertEqual(fields["reads"], ["a.b", "c"])
        self.assertEqual(fields["provides"], ["one", "two"])
        self.assertEqual(fields["ffflow"], ">=0.5.0")
        self.assertEqual(body.strip(), "# X")

    def test_ranges(self):
        self.assertTrue(in_range("0.5.0", ">=0.5.0"))
        self.assertFalse(in_range("0.4.4", ">=0.5.0"))
        self.assertTrue(in_range("0.9.1", ">=0.5.0 <1.0.0"))
        self.assertFalse(in_range("1.0.0", ">=0.5.0 <1.0.0"))
        self.assertIsNone(parse_range("^0.5"))

    def test_recipe_headings(self):
        body = ("```just\n# c\ndeploy ENV: (_guard ENV)\n    x\npromote VERSION='':\n"
                "alias lic := licenses\nv := \"1\"\n```\n```yaml\nnotarecipe: 1\n```\n")
        self.assertEqual(recipe_headings(body), {"deploy", "promote"})


TRACKER = ("---\nname: youtrack\nport: tracker\nffflow: \">=0.5.0\"\n---\n# YouTrack\n\n"
           "## Capabilities\n\n```yaml\nsub_issues: false\nproject_fields: false\n"
           "closes_keyword: never\nissue_ref: '^[A-Z]+-[0-9]+$'\ntransports: [rest]\n```\n\n## Verbs\n\n"
           + "".join(f"### {v}\n\nCall the REST API.\n\n" for v in tracker.VERBS))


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
    if len(sys.argv) > 1 and sys.argv[1] in ("--check", "--list", "-h", "--help"):
        sys.exit(main())
    unittest.main()
