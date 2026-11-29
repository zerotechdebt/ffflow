"""Check or list FFFlow cartridges: manifests, per-port contracts and the tracker protocol.

    python3 plugin/skills/cartridges/contracts.py --check <project>/.ffflow/cartridges
    python3 plugin/skills/cartridges/contracts.py --list <project>

stdlib only. The interface (ports, lookup rule, manifest, contracts) is defined in
plugin/docs/cartridges.md; the tracker protocol in plugin/skills/plan-capture/SKILL.md.
Tests: plugin/tests/test_cartridge_contracts.py and test_tracker_conformance.py.
"""
import argparse
import json
import re
import sys
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent.parent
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
FIELDS = ("name", "port", "ffflow", "provides")
REQUIRED_FIELDS = ("name", "port", "ffflow")
LEVELS = ("L0", "L1", "L2", "L3")

# --- tracker protocol ---------------------------------------------------------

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


_NAME = re.compile(r"^[a-z0-9][a-z0-9-]*(/[a-z0-9][a-z0-9-]*)*$")
_TYPE = re.compile(r"^[a-z][a-z0-9-]*$")
_SEMVER = r"(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?(?:\+[0-9A-Za-z.-]+)?"
_CMP = re.compile(r"^(>=|<=|>|<|=)?" + _SEMVER + "$")
_VERSION = re.compile("^" + _SEMVER + "$")
_RECIPE = re.compile(r"^@?([A-Za-z_][A-Za-z0-9_-]*)(?:\s+[^:]*?)?:(?!=)")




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


def _key(x, y, z, pre):
    """Semver precedence: a pre-release sorts before its release; identifiers compare numerically
    when numeric, else lexically, numeric before alphanumeric; build metadata is ignored."""
    ids = tuple((0, int(i), "") if i.isdigit() else (1, 0, i) for i in pre.split(".")) if pre else ()
    return (int(x), int(y), int(z), 0 if pre else 1, ids)


def parse_range(spec):
    """Return a list of (op, version key), or None if the range doesn't parse. Bounds may carry
    a semver pre-release (`>=0.5.0-rc1`)."""
    parts = spec.split()
    out = []
    for part in parts:
        m = _CMP.match(part)
        if not m:
            return None
        out.append((m.group(1) or "=", _key(*m.groups()[1:])))
    return out or None


def in_range(version, spec):
    m = _VERSION.match(version.strip())
    if not m:
        raise ValueError(f"not a semver version: {version!r}")
    v = _key(*m.groups())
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
    if "provides" in fields and not isinstance(fields["provides"], list):
        fields["provides"] = [fields["provides"]]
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
    problems += _port_contract(port, name, fields, body, path, known_stacks)
    return problems, warnings


def _port_contract(port, name, fields, body, path, known_stacks):
    problems = []
    provides = fields.get("provides", [])
    if port == "tracker":
        problems += check_cartridge(path)
        if provides:
            bodies = _verb_bodies(_sections(body).get("Verbs", []))
            for verb in provides:
                if verb not in VERBS:
                    problems.append(f"provides: '{verb}' is not a tracker verb")
                elif bodies.get(verb) and "Unsupported:" in bodies[verb][0]:
                    problems.append(f"provides: '{verb}' but its heading says Unsupported")
            for verb in VERBS:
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


if __name__ == "__main__":
    sys.exit(main())
