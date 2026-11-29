#!/usr/bin/env python3
"""Same-file guard for work-fanout. stdlib only; reads JSON on stdin, writes JSON on stdout.

    same_file.py plan   < {"tasks": [{"id": "101", "body": "<issue body>", "depends_on": ["100"]}]}
    same_file.py actual < {"changed": {"101": ["src/a.py"], "102": ["src/a.py"]}}

`plan` pulls each task's planned files from its scope sections (plan-breakdown's
`## Behavioral scope` / `## Implementation scope`), finds pairs that overlap, and
returns the extra dependencies that serialize them plus the resulting waves.
`actual` finds collisions between the files each worktree really changed.
"""
import fnmatch
import json
import posixpath
import re
import sys

_HEADING = re.compile(r"^#{2,6}\s+(.*)$")
_SPAN = re.compile(r"`([^`\n]+)`")
_EXT = re.compile(r"\.[A-Za-z0-9]+$")
_GLOB = set("*?[")


def _clean(token):
    token = token.strip().rstrip(".,;:")
    token = token.split("::", 1)[0]
    token = re.sub(r":\d+(-\d+)?$", "", token)
    if token.startswith("./"):
        token = token[2:]
    return token


def _is_path(token):
    if not token or any(c.isspace() for c in token) or "://" in token:
        return False
    if token[0] in "@#-$<":
        return False
    return "/" in token or bool(_EXT.search(token))


def planned_files(body):
    """Paths in backticks under any heading naming a scope, except `Out of scope`."""
    files, in_scope, fenced = [], False, False
    for line in body.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        m = None if fenced else _HEADING.match(line)
        if m:
            title = m.group(1).lower()
            in_scope = "scope" in title and "out of scope" not in title
            continue
        if in_scope:
            for span in _SPAN.findall(line):
                token = _clean(span)
                if _is_path(token) and token not in files:
                    files.append(token)
    return files


def paths_overlap(p, q):
    if p == q:
        return True
    for a, b in ((p, q), (q, p)):
        if a.endswith("/") and b.startswith(a):
            return True
        if _GLOB & set(a) and fnmatch.fnmatchcase(b, a):
            return True
        if "/" not in a and not _GLOB & set(a) and posixpath.basename(b.rstrip("/")) == a:
            return True
    return False


def shared(files_a, files_b):
    out = []
    for p in files_a:
        for q in files_b:
            if paths_overlap(p, q):
                name = p if len(p) >= len(q) else q
                if name not in out:
                    out.append(name)
    return out


def _order(ids, deps):
    """Topological order with input order as the tie-break. Raises on a cycle."""
    order, done, visiting = [], set(), set()

    def visit(n):
        if n in done:
            return
        if n in visiting:
            raise ValueError("dependency cycle at %s" % n)
        visiting.add(n)
        for d in deps.get(n, ()):
            if d in deps:
                visit(d)
        visiting.discard(n)
        done.add(n)
        order.append(n)

    for n in ids:
        visit(n)
    return order


def _reaches(deps, start, target):
    stack, seen = [start], set()
    while stack:
        n = stack.pop()
        if n == target:
            return True
        if n not in seen:
            seen.add(n)
            stack.extend(d for d in deps.get(n, ()) if d in deps)
    return False


def plan(tasks):
    ids = [str(t["id"]) for t in tasks]
    deps = {str(t["id"]): [str(d) for d in t.get("depends_on", [])] for t in tasks}
    files = {str(t["id"]): planned_files(t.get("body", "")) for t in tasks}
    order = _order(ids, deps)
    overlaps, added = [], []
    for i, a in enumerate(order):
        for b in order[i + 1:]:
            common = shared(files[a], files[b])
            if not common:
                continue
            overlaps.append({"a": a, "b": b, "files": common})
            if not _reaches(deps, b, a):
                deps[b].append(a)
                added.append({"task": b, "after": a, "files": common})
    wave = {}
    for n in order:
        wave[n] = 1 + max((wave[d] for d in deps[n] if d in wave), default=0)
    waves = [[n for n in order if wave[n] == w] for w in range(1, max(wave.values(), default=0) + 1)]
    return {
        "files": files,
        "unscoped": [n for n in ids if not files[n]],
        "overlaps": overlaps,
        "added_deps": added,
        "waves": waves,
    }


def actual(changed):
    ids = list(changed)
    out = []
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            common = sorted(set(changed[a]) & set(changed[b]))
            if common:
                out.append({"a": a, "b": b, "files": common})
    return {"collisions": out}


def main(argv):
    if len(argv) != 2 or argv[1] not in ("plan", "actual"):
        sys.stderr.write(__doc__)
        return 2
    data = json.load(sys.stdin)
    try:
        result = plan(data["tasks"]) if argv[1] == "plan" else actual(data["changed"])
    except ValueError as e:
        sys.stderr.write("same_file: %s\n" % e)
        return 1
    json.dump(result, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
