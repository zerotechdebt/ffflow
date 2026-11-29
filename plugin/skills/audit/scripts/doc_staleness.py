#!/usr/bin/env python3
"""doc_staleness.py: the mechanical half of the claude-md audit (`just check-docs`).

For each CLAUDE.md registered in `.ffflow/audit.yaml` under `auditors.claude-md.files`,
count the commits since its stamped `commit` that touched its scope. Edits to CLAUDE.md
files themselves are not drift: drift is code moving under a doc. The doc is stale when either:

  * more than --max-commits commits touched the scope (default 5), or
  * the oldest such commit is more than --max-days days older than HEAD (default 30).

No drift means fresh, however old the stamp. Age without drift is the judgement
audit's `max_age_days` check, not this one. Time is measured against HEAD's commit
date, so a given commit always gives the same answer.

Scope: the entry's `scope` globs (git `:(glob)` pathspecs, relative to the project
root), else the directory holding the CLAUDE.md. A stamp naming a commit that does
not exist (lost to a squash or rebase) falls back to the entry's `date`: drift is
then the commits touching the scope since that date. With no usable `date`, the
entry is a warning (not stale, exit unaffected): re-stamp it.

Read-only: runs `git rev-parse`, `git cat-file` and `git log`, and reads files. Writes
nothing. stdlib only.

Exit codes: 0 all fresh or warnings only (or nothing registered), 1 stale docs found,
2 cannot run (unparseable audit.yaml, not a git repo, bad arguments).

Usage: python3 doc_staleness.py [--root DIR] [--audit-file PATH]
                                [--max-commits N] [--max-days N] [--json]
"""
import argparse
import datetime as _dt
import json
import os
import re
import subprocess
import sys

DEFAULT_MAX_COMMITS = 5
DEFAULT_MAX_DAYS = 30
IGNORED_DIRS = {".git", "node_modules", ".venv", "venv", "dist", "build", "__pycache__"}


class ParseError(Exception):
    pass


# --- minimal YAML subset -----------------------------------------------------
# audit.yaml uses: nested block mappings, block sequences (of scalars or of
# mappings), flow sequences of scalars (`["a", "b"]`), plain and quoted scalars,
# and comments. Anything else (anchors, tags, block scalars, flow mappings,
# multi-document) is a ParseError naming the line.

def _strip_comment(text):
    out, quote = [], None
    for i, ch in enumerate(text):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "#" and (i == 0 or text[i - 1] in " \t"):
            break
        out.append(ch)
    return "".join(out).rstrip()


def _scalar(tok, lineno):
    tok = tok.strip()
    if tok == "":
        return None
    if tok[0] in "&*!|>{%@`":
        raise ParseError(f"line {lineno}: unsupported YAML construct {tok[:20]!r}")
    if tok[0] in "\"'":
        if len(tok) < 2 or tok[-1] != tok[0]:
            raise ParseError(f"line {lineno}: unterminated quoted string {tok!r}")
        return tok[1:-1]
    if tok.startswith("["):
        if not tok.endswith("]"):
            raise ParseError(f"line {lineno}: unterminated flow sequence {tok!r}")
        inner = tok[1:-1].strip()
        if not inner:
            return []
        items = re.findall(r'\s*("[^"]*"|\'[^\']*\'|[^,]+)\s*(?:,|$)', inner)
        return [_scalar(i, lineno) for i in items]
    if tok in ("null", "~"):
        return None
    if tok in ("true", "false"):
        return tok == "true"
    if re.fullmatch(r"-?\d+", tok):
        return int(tok)
    return tok


def _split_key(text, lineno):
    m = re.match(r'^("[^"]*"|\'[^\']*\'|[^:#][^:]*?)\s*:(?:\s+(.*)|$)', text)
    if not m:
        raise ParseError(f"line {lineno}: expected 'key: value', got {text!r}")
    key = m.group(1)
    if key[0] in "\"'":
        key = key[1:-1]
    return key, (m.group(2) or "")


def parse_yaml(text):
    lines = []
    for n, raw in enumerate(text.splitlines(), 1):
        if "\t" in raw[: len(raw) - len(raw.lstrip())]:
            raise ParseError(f"line {n}: tab indentation is not supported")
        body = _strip_comment(raw)
        if not body.strip():
            continue
        if body.strip() in ("---", "..."):
            if lines:
                raise ParseError(f"line {n}: multiple YAML documents are not supported")
            continue
        lines.append((len(body) - len(body.lstrip(" ")), body.strip(), n))
    if not lines:
        return {}
    value, i = _parse_block(lines, 0, lines[0][0])
    if i != len(lines):
        raise ParseError(f"line {lines[i][2]}: unexpected indentation")
    return value


def _parse_block(lines, i, indent):
    if lines[i][1].startswith("- ") or lines[i][1] == "-":
        return _parse_seq(lines, i, indent)
    return _parse_map(lines, i, indent)


def _parse_value(lines, i, indent, rest, lineno):
    """Value after 'key:' or '- '. Returns (value, next index)."""
    if rest != "":
        return _scalar(rest, lineno), i
    if i < len(lines) and lines[i][0] > indent:
        return _parse_block(lines, i, lines[i][0])
    # A block sequence may sit at the same indent as its parent key.
    if i < len(lines) and lines[i][0] == indent and lines[i][1].startswith("-"):
        return _parse_seq(lines, i, indent)
    return None, i


def _parse_map(lines, i, indent):
    out = {}
    while i < len(lines):
        ind, text, n = lines[i]
        if ind < indent:
            break
        if ind > indent:
            raise ParseError(f"line {n}: unexpected indentation")
        if text.startswith("-"):
            break
        key, rest = _split_key(text, n)
        if key in out:
            raise ParseError(f"line {n}: duplicate key {key!r}")
        out[key], i = _parse_value(lines, i + 1, indent, rest, n)
    return out, i


def _parse_seq(lines, i, indent):
    out = []
    while i < len(lines):
        ind, text, n = lines[i]
        if ind != indent or not (text.startswith("- ") or text == "-"):
            if ind > indent:
                raise ParseError(f"line {n}: unexpected indentation")
            break
        item = text[1:].lstrip()
        if item and not item.startswith(("[", '"', "'")) and re.match(r"^[^:]+:(\s|$)", item):
            # "- key: value" starts a mapping item; its keys align after "- ".
            child_indent = ind + (len(text) - len(item))
            sub = [(child_indent, item, n)]
            j = i + 1
            while j < len(lines) and lines[j][0] > ind:
                sub.append(lines[j])
                j += 1
            value, k = _parse_map(sub, 0, child_indent)
            if k != len(sub):
                raise ParseError(f"line {sub[k][2]}: unexpected indentation")
            out.append(value)
            i = j
        else:
            value, i = _parse_value(lines, i + 1, indent, item, n)
            out.append(value)
    return out, i


# --- git ------------------------------------------------------------------------

def git(root, *args):
    proc = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True)
    return proc.returncode, proc.stdout


def load_registry(audit_path):
    with open(audit_path, encoding="utf-8") as fh:
        data = parse_yaml(fh.read())
    if not isinstance(data, dict):
        raise ParseError("top level must be a mapping")
    auditors = data.get("auditors") or {}
    if not isinstance(auditors, dict):
        raise ParseError("'auditors' must be a mapping")
    cmd = auditors.get("claude-md") or {}
    if not isinstance(cmd, dict):
        raise ParseError("'auditors.claude-md' must be a mapping")
    files = cmd.get("files") or {}
    if not isinstance(files, dict):
        raise ParseError("'auditors.claude-md.files' must be a mapping")
    for path, entry in files.items():
        if not isinstance(entry, dict) or not entry.get("commit"):
            raise ParseError(f"auditors.claude-md.files[{path!r}] needs a 'commit'")
        scope = entry.get("scope")
        if scope is not None and not (
            isinstance(scope, list) and all(isinstance(s, str) for s in scope)
        ):
            raise ParseError(f"auditors.claude-md.files[{path!r}].scope must be a list of globs")
    return files


def scope_pathspecs(doc, entry):
    scope = entry.get("scope")
    if scope:
        specs = [f":(glob){s}" for s in scope]
    else:
        d = os.path.dirname(doc)
        specs = [f"{d}/" if d else "."]
    return specs + [":(exclude,glob)**/CLAUDE.md"]


def parse_stamp_date(value):
    """Epoch seconds for an audit.yaml `date` (YYYY-MM-DD or ISO 8601; naive means UTC), else None."""
    if value is None:
        return None
    text = str(value).strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        when = _dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=_dt.timezone.utc)
    return int(when.timestamp())


def check_doc(root, doc, entry, head_time, max_commits, max_days):
    commit = str(entry["commit"])
    result = {"file": doc, "commit": commit, "scope": entry.get("scope")}
    specs = scope_pathspecs(doc, entry)
    rc, _ = git(root, "cat-file", "-e", f"{commit}^{{commit}}")
    if rc == 0:
        rc, out = git(root, "log", "--format=%H %ct", f"{commit}..HEAD", "--", *specs)
        if rc != 0:
            raise RuntimeError(f"git log failed for {doc}")
        times = [int(line.split()[1]) for line in out.splitlines() if line.strip()]
    else:
        since = parse_stamp_date(entry.get("date"))
        if since is None:
            result.update(status="warning", commits=None, days=None,
                          reason="stamped commit not found and no usable date; re-stamp after squash or rebase")
            return result
        rc, out = git(root, "log", "--format=%H %ct", "HEAD", "--", *specs)
        if rc != 0:
            raise RuntimeError(f"git log failed for {doc}")
        times = [int(line.split()[1]) for line in out.splitlines() if line.strip()]
        times = [t for t in times if t > since]
        result["basis"] = "date"
    days = (head_time - min(times)) // 86400 if times else 0
    result.update(commits=len(times), days=days)
    reasons = []
    if len(times) > max_commits:
        reasons.append(f"{len(times)} commits touched scope (limit {max_commits})")
    if times and days > max_days:
        reasons.append(f"drift unvalidated for {days} days (limit {max_days})")
    if reasons and result.get("basis") == "date":
        reasons.append(f"stamped commit not found, so counted since date {entry.get('date')}")
    result["status"] = "stale" if reasons else "fresh"
    result["reason"] = "; ".join(reasons) if reasons else None
    return result


def find_unregistered(root, registered):
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
        if "CLAUDE.md" in filenames:
            rel = os.path.relpath(os.path.join(dirpath, "CLAUDE.md"), root).replace(os.sep, "/")
            if rel not in registered:
                found.append(rel)
    return sorted(found)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check registered CLAUDE.md files for staleness (read-only).")
    ap.add_argument("--root", default=".", help="project root (default: cwd)")
    ap.add_argument("--audit-file", default=None, help="audit state file (default: <root>/.ffflow/audit.yaml)")
    ap.add_argument("--max-commits", type=int, default=DEFAULT_MAX_COMMITS)
    ap.add_argument("--max-days", type=int, default=DEFAULT_MAX_DAYS)
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    args = ap.parse_args(argv)

    root = os.path.abspath(args.root)
    audit_path = args.audit_file or os.path.join(root, ".ffflow", "audit.yaml")

    def fail(msg):
        if args.json:
            print(json.dumps({"status": "error", "error": msg}))
        else:
            print(f"check-docs: error: {msg}", file=sys.stderr)
        return 2

    rc, _ = git(root, "rev-parse", "--git-dir")
    if rc != 0:
        return fail(f"{root} is not a git repository")
    if not os.path.exists(audit_path):
        if args.json:
            print(json.dumps({"status": "pass", "docs": [], "unregistered": [], "note": "no audit.yaml"}))
        else:
            print(f"check-docs: no {os.path.relpath(audit_path, root)}; nothing registered")
        return 0
    try:
        files = load_registry(audit_path)
    except ParseError as e:
        return fail(f"cannot parse {audit_path}: {e}")
    rc, out = git(root, "log", "-1", "--format=%ct", "HEAD")
    if rc != 0 or not out.strip():
        return fail("cannot read HEAD (no commits?)")
    head_time = int(out.strip())

    try:
        docs = [check_doc(root, d, files[d], head_time, args.max_commits, args.max_days) for d in sorted(files)]
    except RuntimeError as e:
        return fail(str(e))
    unregistered = find_unregistered(root, set(files))
    stale = [d for d in docs if d["status"] == "stale"]
    warned = [d for d in docs if d["status"] == "warning"]

    if args.json:
        print(json.dumps({
            "status": "fail" if stale else "pass",
            "max_commits": args.max_commits,
            "max_days": args.max_days,
            "docs": docs,
            "unregistered": unregistered,
        }, indent=2))
    else:
        for d in stale:
            print(f"STALE {d['file']}: {d['reason']}")
        for d in warned:
            print(f"WARN {d['file']}: {d['reason']}")
        for u in unregistered:
            print(f"note: {u} is not registered in audit.yaml (run /fff:audit --type claude-md)")
        fresh = len(docs) - len(stale) - len(warned)
        print(f"check-docs: {len(stale)} stale, {fresh} fresh, {len(warned)} warning, {len(unregistered)} unregistered")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
