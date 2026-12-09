#!/usr/bin/env python3
"""Report known advisories and version drift in the build dependencies (issue #757). Report only; changes nothing.

    python3 tools/dependency_audit.py [--root DIR] [--osv-response FILE] [--json FILE]

Reads requirements.txt, studio-cf/requirements-build.txt, studio-cf/package.json and any package-lock.json
beside it, and the python-version / node-version every workflow sets. It reports:
  1. a package version with an advisory in the OSV database (batch API, https://api.osv.dev/v1/querybatch).
     A pinned version (==) is checked as pinned; a range (>=) is checked at its lowest allowed version,
     the version a resolver may pick first. Lockfile entries are checked as locked.
  2. workflows that set different Python or different Node versions.
  3. a pin in studio-cf/requirements-build.txt that requirements.txt does not allow (see #584).
--osv-response FILE reads a recorded batch response instead of the network (tests, offline runs).
Exit codes: 0 nothing found; 2 findings; 3 cannot assess (OSV unreachable or its answer unreadable: never
reported as clean). The issue text is kept by tools/dependency_audit_issue.py; see docs/check.md.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OSV_URL = "https://api.osv.dev/v1/querybatch"
REQ_NAME = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?\s*(.*)$")
REQ_CLAUSE = re.compile(r"(==|>=|<=|~=|!=|>|<)\s*([A-Za-z0-9.*+!-]+)")


def norm(name):
    return re.sub(r"[-_.]+", "-", name).lower()


PLAIN = re.compile(r"\d+(?:\.\d+)*(?:\.\*)?\Z")


def vtuple(text):
    if not PLAIN.match(text):
        raise ValueError(f"unsupported version form {text!r} (pre-release, post-release, local or epoch)")
    parts = []
    for p in text.split("+")[0].split("."):
        m = re.match(r"\d+", p)
        parts.append(int(m.group()) if m else 0)
    return tuple(parts)


def _pad(a, b):
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)), b + (0,) * (n - len(b))


def parse_requirements(text):
    """-> {normalised name: [(op, version), ...]}; every clause of a compound specifier is kept."""
    out = {}
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if ";" in line:
            # an environment marker: whether it applies here is not evaluated, so the line is never audited as if it did
            out.setdefault(norm(re.split(r"[\s;=<>!~\[]", line, 1)[0]) or line, []).append(("?", line))
            continue
        if line.startswith("-"):
            out[line] = [("?", line)]  # an include or option: its packages are not read, so the scan is incomplete
            continue
        m = REQ_NAME.match(line)
        if m:
            clauses = REQ_CLAUSE.findall(m.group(2))
            if re.sub(r"[\s,]", "", REQ_CLAUSE.sub("", m.group(2))):
                clauses.append(("?", m.group(2).strip()))  # text not fully parsed: never audited as if it were
            out.setdefault(norm(m.group(1)), []).extend(clauses)
    return out


def allows(op, spec, version):
    if spec.endswith(".*") and op in ("==", "!="):
        prefix = vtuple(spec[:-2])
        inside = _pad(vtuple(version), prefix)[0][:len(prefix)] == prefix
        return inside if op == "==" else not inside
    raw_b = vtuple(spec)
    a, b = _pad(vtuple(version), raw_b)
    n = max(len(raw_b) - 1, 1)
    return {"==": a == b, "!=": a != b, ">=": a >= b, "<=": a <= b, ">": a > b, "<": a < b,
            "~=": a >= b and a[:n] == b[:n]}[op]


def lowest(clauses):
    """-> (version, op): the lowest version that satisfies every clause among those the lower bounds name.
    (None, None) when no clause names one; (None, "unsatisfiable") when no named version satisfies all clauses."""
    if any(op == "?" for op, _v in clauses):
        return None, "unsupported"
    pins = [v for op, v in clauses if op == "==" and not v.endswith(".*")]
    lows = [v for op, v in clauses if op in (">=", "~=")]
    if pins:
        cand, op = pins[0], "=="
    elif lows:
        try:
            cand, op = max(lows, key=vtuple), ">="
        except ValueError:
            return None, "unsupported"
    else:
        return None, None
    try:
        if not all(allows(o, v, cand) for o, v in clauses):
            return None, "unsatisfiable"
    except ValueError:
        return None, "unsupported"
    return cand, op


def read(path):
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError:
        return None


def covered_by_lockfile(root, pdir):
    """True when a lockfile beside the manifest, or one in an ancestor that lists this directory as a workspace
    member, covers it. A nested project the ancestor lockfile does not list is audited on its own."""
    root = Path(root)
    for d in [pdir, *pdir.parents]:
        if d != root and root not in d.parents:
            break
        lock = d / "package-lock.json"
        if not lock.exists():
            continue
        if d == pdir:
            return True
        try:
            packages = json.loads(lock.read_text(encoding="utf-8")).get("packages") or {}
        except (OSError, ValueError, AttributeError):
            return False
        if pdir.relative_to(d).as_posix() in packages:
            return True
    return False


def collect(root):
    """-> (packages [(ecosystem, name, version, how, source)], notes)."""
    root = Path(root)
    pkgs, notes = [], []
    for rel in ("requirements.txt", "studio-cf/requirements-build.txt"):
        text = read(root / rel)
        if text is None:
            notes.append(f"{rel}: not found")
            continue
        for name, clauses in sorted(parse_requirements(text).items()):
            v, op = lowest(clauses)
            if op in ("unsatisfiable", "unsupported"):
                notes.append(f"{rel}: {name} has no checkable version ({op}: "
                             f"{', '.join(o + x for o, x in clauses)})")
            elif not v:
                notes.append(f"{rel}: {name} names no version that can be checked ({', '.join(o + x for o, x in clauses) or 'unversioned'})")
            else:
                pkgs.append(("PyPI", name, v, "pinned" if op == "==" else "lowest allowed", rel))
    for lock in sorted(root.glob("**/package-lock.json")):
        if "node_modules" in lock.parts:
            continue
        try:
            doc = json.loads(lock.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            notes.append(f"{lock.relative_to(root)}: unreadable")
            continue
        if not isinstance(doc.get("packages"), dict):
            notes.append(f"{lock.relative_to(root)}: lockfile layout not supported (lockfileVersion {doc.get('lockfileVersion')!r}); "
                         "regenerate it with npm 7 or later")
            continue
        for key, info in sorted(doc["packages"].items()):
            if "node_modules/" in key and isinstance(info, dict) and info.get("version") and not info.get("link"):
                pkgs.append(("npm", info.get("name") or key.rsplit("node_modules/", 1)[-1], info["version"], "locked", str(lock.relative_to(root))))
    for pj in sorted(root.glob("**/package.json")):
        if "node_modules" in pj.parts:
            continue
        if covered_by_lockfile(root, pj.parent):
            continue
        try:
            doc = json.loads(pj.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            notes.append(f"{pj.relative_to(root)}: unreadable")
            continue
        merged = {}
        optional_peers = {n for n, m in (doc.get("peerDependenciesMeta") or {}).items()
                          if isinstance(m, dict) and m.get("optional")}
        merged.update({n: v for n, v in (doc.get("peerDependencies") or {}).items() if n not in optional_peers})
        for sect in ("dependencies", "optionalDependencies", "devDependencies"):  # later sections override, as npm does
            merged.update(doc.get(sect) or {})
        if merged is not None:
            for name, spec in sorted(merged.items()):
                m = re.match(r"^(?:\^|~|>=|=)?\s*(\d+(?:\.\d+){0,2})\s*$", str(spec))
                if m:
                    pkgs.append(("npm", name, m.group(1), "lowest allowed", str(pj.relative_to(root))))
                else:
                    notes.append(f"{pj.relative_to(root)}: {name} {spec!r} has no checkable version")
    return pkgs, notes


def runtime_versions(root):
    """-> {'python': {version: [workflow, ...]}, 'node': {...}}."""
    found = {"python": {}, "node": {}}
    for wf in sorted((Path(root) / ".github/workflows").glob("*.yml")):
        for key, kind in (("python-version", "python"), ("node-version", "node")):
            for m in re.finditer(rf"^\s*{key}:\s*[\"']?([^\"'\s#]+)", wf.read_text(encoding="utf-8"), re.M):
                files = found[kind].setdefault(m.group(1), [])
                if wf.name not in files:
                    files.append(wf.name)
    return found


def drift(root, notes=None):
    out = []
    notes = [] if notes is None else notes
    for kind, versions in runtime_versions(root).items():
        if len(versions) > 1:
            detail = "; ".join(f"{v} in {', '.join(f)}" for v, f in sorted(versions.items()))
            out.append(f"workflows disagree on the {kind} version: {detail}")
    a = parse_requirements(read(Path(root) / "requirements.txt") or "")
    b = parse_requirements(read(Path(root) / "studio-cf/requirements-build.txt") or "")
    for name, clauses in sorted(b.items()):
        ver, op = lowest(clauses)
        if name in a and op == "==":
            try:
                bad = [f"{rop}{rver}" for rop, rver in a[name] if not allows(rop, rver, ver)]
            except ValueError as e:
                notes.append(f"{name}: pins cannot be compared: {e}")
                continue
            if bad:
                out.append(f"{name}: studio-cf/requirements-build.txt pins {ver}, requirements.txt requires {','.join(bad)}")
    return out


def query_osv(pkgs, fixture=None):
    """-> (list of advisory-id lists parallel to pkgs, None) or (None, reason)."""
    if not pkgs:
        return [], None
    try:
        if fixture:
            raw = Path(fixture).read_text(encoding="utf-8")
        else:
            body = json.dumps({"queries": [{"package": {"name": n, "ecosystem": e}, "version": v}
                                           for e, n, v, _h, _s in pkgs]}).encode()
            req = urllib.request.Request(OSV_URL, data=body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read().decode("utf-8")
        results = json.loads(raw)["results"]
        if not isinstance(results, list) or len(results) != len(pkgs):
            return None, "the OSV answer does not match the queries"
        return [[v["id"] for v in (r.get("vulns") or [])] for r in results], None
    except Exception as e:  # network, HTTP, JSON, shape: all mean the same thing
        return None, f"OSV could not be read ({type(e).__name__})"


def audit(root, fixture=None):
    """-> report dict: findings, cannot_assess (reason or None), exit."""
    pkgs, notes = collect(root)
    ids, reason = query_osv(pkgs, fixture)
    findings = []
    if ids is not None:
        for (eco, name, ver, how, src), adv in zip(pkgs, ids):
            if adv:
                findings.append(f"{eco} {name} {ver} ({how}, {src}) has advisory: {', '.join(sorted(adv))}")
    findings += drift(root, notes)
    if notes and not reason:
        reason = "a dependency input could not be read: " + "; ".join(notes)
    if reason:
        status = 3
    else:
        status = 2 if findings else 0
    return {"tool": "dependency_audit", "exit": status, "cannot_assess": reason, "notes": notes,
            "packages": len(pkgs), "findings": findings}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--osv-response")
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    rep = audit(a.root, a.osv_response)
    if a.json:
        Path(a.json).write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
    for f in rep["findings"]:
        print(f"DEPENDENCY-AUDIT {f}")
    for n in rep["notes"]:
        print(f"DEPENDENCY-AUDIT note: {n}")
    if rep["cannot_assess"]:
        print(f"DEPENDENCY-AUDIT cannot assess: {rep['cannot_assess']}")
    print(f"dependency audit: {rep['packages']} package(s), {len(rep['findings'])} finding(s)"
          + (", cannot assess" if rep["cannot_assess"] else ""))
    return rep["exit"]


if __name__ == "__main__":
    sys.exit(main())
