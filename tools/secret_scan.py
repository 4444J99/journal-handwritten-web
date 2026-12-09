#!/usr/bin/env python3
"""Scan tracked files for credentials, private keys and custody-separated paths (issue #756).

    python3 tools/secret_scan.py                  # scan every tracked file
    python3 tools/secret_scan.py --diff REF       # scan only the lines a change adds since REF's merge base
    python3 tools/secret_scan.py --rules          # list the rules
    python3 tools/secret_scan.py --root DIR       # scan another checkout (a test fixture)

The repository is public by design; safety comes from custody separation (docs/plan.md, 2026-11-25).
This scan is the automated half of that rule. It reads the text of every file `git ls-files` lists (binary
files are skipped) and reports each match as `RULE  path:line` and nothing else: the matched text is never
printed, so a finding in a log is not a second leak.

Rules: GitHub, Cloudflare, Anthropic, OpenAI and AWS credentials; generic bearer tokens; PEM and SSH
private keys; `.env`-style assignments to a secret-named variable with a literal value, and tracked `.env`
files; Cloudflare account, zone and D1 database ids; email addresses; and absolute paths into the private
custody areas (the Archive4T volume, a path inside the private capture repository).

Not findings, by rule: an address at a reserved domain (`.test`, `.invalid`, `.example`, `.localhost`,
example.com/.net/.org), which cannot be a real mailbox; `git@github.com` in a remote URL; and a
secret-named assignment whose value is a plain identifier or a placeholder (`SOME_KEY = "_timezone"`).

An accepted hit goes in tools/secret_scan_allow.json as {file, rule, reason, match}: `file` is a path, a
glob or a list of them, and `match` is a substring of the matched text. For private-path and email hits
`match` is required and names the exact path or domain accepted; never put secret content in it. An entry that nothing in the
scan uses is a finding, an entry without a reason is a finding, and `ceiling` is the most entries the
list may hold, so it can only shrink; raising it is a visible edit in review. The allow list itself is
not scanned, since it names what it accepts. A changed-lines scan
(`--diff`) cannot judge staleness and does not.

Exit status: 0 clean; 1 findings; 2 could not run.
"""
import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOW = "tools/secret_scan_allow.json"
MAX_BYTES = 8_000_000  # a larger tracked file is a media or data blob, never text a person pasted a secret into

# Pieces of the rule patterns that would match this file's own text are joined at import, so the scan
# does not flag the tool that defines it (the same applies to the tests, which build their samples).
_ARCHIVE = "/Volumes/" + "Archive4T"
_CAPTURE = "tool-notes-docs-" + "capture"
_PEM = "-----" + "BEGIN"

_PLACEHOLDER = re.compile(r"(?i)^(?:x{3,}|\*{3,}|\.{3,}|<.*>|\$.*|\{.*\}|%.*|your[-_ ]?.*|changeme|replace.*|example.*|placeholder.*|todo|none|null|true|false|test.*|dummy.*|fake.*)$")
_IDENTIFIER = re.compile(r"^[a-z_][a-z_.-]*$")  # a name or a dictionary key, not a secret
_RESERVED_HOST = re.compile(r"(?i)(?:^|\.)(?:test|invalid|example|localhost)$|(?:^|\.)example\.(?:com|net|org)$")
_REMOTE_USER = ("git",)


def _rule(name, pattern, flags=0):
    return name, re.compile(pattern, flags)


LINE_RULES = (
    _rule("github-token", r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{22,})"),
    _rule("anthropic-key", r"\bsk-ant-[A-Za-z0-9_-]{20,}"),
    _rule("openai-key", r"\bsk-(?!ant-)(?:proj-|svcacct-|admin-)?[A-Za-z0-9_-]{32,}"),
    _rule("aws-access-key", r"\b(?:AKIA|ASIA|AGPA|AIDA|AROA)[0-9A-Z]{16}\b"),
    _rule("aws-secret-key", r"(?i)aws_?secret_?access_?key[\"']?\s*[=:]\s*[\"']?[A-Za-z0-9/+=]{40}(?![A-Za-z0-9/+=])"),
    _rule("cloudflare-token",
          r"(?i)\b(?:cloudflare|cf)[_-]?(?:api[_-]?)?(?:token|key)[\"']?\s*[=:]\s*[\"']?[A-Za-z0-9_-]{37,}\b"),
    _rule("bearer-token", r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{24,}"),
    _rule("private-key", _PEM + r" (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----"),
    _rule("env-assignment",
          r"""^\s*(?:export\s+)?(?:[A-Za-z][A-Za-z0-9_]*)?(?:KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIALS?)\s*=\s*"""
          r"""(?P<value>"[^"]{8,}"|'[^']{8,}'|[^\s"'`$(){}\[\]<>#,;]{8,})(?:\s+#.*)?\s*$"""),
    _rule("cloudflare-id",
          r"(?i)\b(?:account_id|database_id|zone_id|cloudflare_account_id)[\"']?\s*[=:]\s*[\"']?"
          r"(?:[0-9a-f]{32}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\b"),
    _rule("email", r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z][A-Za-z0-9-]*(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b"),
    _rule("private-path", re.escape(_ARCHIVE) + r"(?![A-Za-z0-9])[^\s`'\")\]>]*"),
    _rule("private-path", re.escape(_CAPTURE) + r"[/\\][^\s`'\")\]>]+"),
)
RULE_NAMES = tuple(dict.fromkeys(n for n, _ in LINE_RULES)) + ("env-file",)
MATCH_REQUIRED = ("private-path", "email")  # an entry for these must pin the exact path or domain it accepts
ENV_FILE = re.compile(r"(?:^|/)\.env(?:\..+)?$")
ENV_TEMPLATE = re.compile(r"\.(?:example|sample|template|dist)$")


class Stop(Exception):
    """The scan could not run (not a git checkout, unreadable allow list)."""


class ConfigError(Stop):
    """The allow list is unreadable or malformed: a configuration fault, never a reason to pass."""


def _git(root, *args):
    try:
        r = subprocess.run(["git", "-C", str(root), *args], capture_output=True)
    except OSError as e:
        raise Stop(f"git unavailable: {e}")
    if r.returncode != 0:
        raise Stop(f"git {args[0]} failed: {r.stderr.decode('utf-8', 'replace').strip() or r.returncode}")
    return r.stdout


def tracked_paths(root):
    out = _git(root, "ls-files", "-z").decode("utf-8", "replace")
    return [p for p in out.split("\0") if p]


def read_text(path):
    """The text of a file, or None when it is binary, too large or unreadable."""
    try:
        if path.stat().st_size > MAX_BYTES:
            return None
        data = path.read_bytes()
    except OSError:
        return None
    if b"\0" in data[:8192]:
        return None
    return data.decode("utf-8", "replace")


def _not_a_mailbox(address):
    """An address at a reserved domain, or the user part of a remote URL: neither is a real mailbox."""
    user, _, host = address.rpartition("@")
    return bool(_RESERVED_HOST.search(host)) or (host.lower() == "github.com" and user.lower() in _REMOTE_USER)


def scan_line(line):
    """Yield (rule, matched_text) for every rule that fires on one line."""
    for name, rx in LINE_RULES:
        for m in rx.finditer(line):
            if name == "env-assignment":
                value = m.group("value").strip("\"'")
                if _PLACEHOLDER.match(value) or (_IDENTIFIER.match(value) and len(value) < 20):
                    continue
            elif name == "email" and _not_a_mailbox(m.group(0)):
                continue
            yield name, m.group(0)


def scan_text(rel, text):
    """Hits for one file's text: (rule, rel, line_number, matched_text)."""
    hits = []
    for n, line in enumerate(text.splitlines(), 1):
        for rule, matched in scan_line(line):
            hits.append((rule, rel, n, matched))
    return hits


def scan_tree(root):
    hits = []
    for rel in tracked_paths(root):
        if rel == ALLOW:  # it names the paths and domains it accepts, by design
            continue
        if ENV_FILE.search(rel) and not ENV_TEMPLATE.search(rel):
            hits.append(("env-file", rel, 0, rel))
        path = root / rel
        if path.is_symlink():  # git publishes the target string itself: scan it, never follow it
            try:
                hits += scan_text(rel, os.readlink(path))
            except OSError:
                pass
            continue
        if not path.is_file():
            continue
        text = read_text(path)
        if text is not None:
            hits += scan_text(rel, text)
    return hits


def _diff_path(spec):
    """The repository path named by a `+++` header's target, or None for /dev/null. Git wraps a name
    holding a quote, backslash or control character in double quotes with C escapes (octal bytes)."""
    spec = spec.rstrip("\t")
    if spec.startswith('"'):
        body = spec[1:-1] if spec.endswith('"') else spec[1:]
        spec = _decode_quoted(body)
    return spec[2:] if spec.startswith("b/") else None


_ESC = {"a": 7, "b": 8, "t": 9, "n": 10, "v": 11, "f": 12, "r": 13, '"': 34, "\\": 92}


def _decode_quoted(body):
    out, i = bytearray(), 0
    while i < len(body):
        c = body[i]
        if c == "\\" and i + 1 < len(body):
            m = re.match(r"[0-7]{3}", body[i + 1:i + 4])
            if m:
                out.append(int(m.group(0), 8))
                i += 4
                continue
            out.append(_ESC.get(body[i + 1], ord(body[i + 1]) & 0xFF))
            i += 2
            continue
        out += c.encode("utf-8")
        i += 1
    return bytes(out).decode("utf-8", "replace")


def changed_lines(root, ref):
    """{path: [(line_number, text)]} for the lines added since the merge base of HEAD and `ref`,
    committed or in the working tree."""
    base = _git(root, "merge-base", "HEAD", ref).decode().strip()
    diff = _git(root, "-c", "core.quotepath=false", "-c", "color.ui=false", "-c", "color.diff=false",
                "diff", "--no-color", "--no-ext-diff", "--no-textconv", "--src-prefix=a/", "--dst-prefix=b/",
                "--no-renames", "-U0", base).decode("utf-8", "replace")
    out, rel, n, in_hunk = {}, None, 0, False
    for line in diff.splitlines():
        if line.startswith("diff --git "):
            rel, in_hunk = None, False
        elif line.startswith("+++ ") and not in_hunk:  # inside a hunk a `+++ ` line is added content
            rel = _diff_path(line[4:])
        elif line.startswith("@@"):
            in_hunk = True
            m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", line)
            n = int(m.group(1)) if m else 0
        elif line.startswith("+") and rel:
            out.setdefault(rel, []).append((n, line[1:]))
            n += 1
    return out


def scan_diff(root, ref):
    hits = []
    for rel, lines in changed_lines(root, ref).items():
        if rel == ALLOW:
            continue
        if ENV_FILE.search(rel) and not ENV_TEMPLATE.search(rel):
            hits.append(("env-file", rel, 0, rel))
        for n, line in lines:
            hits += [(rule, rel, n, matched) for rule, matched in scan_line(line)]
    return hits


def load_allow(root):
    """(entries, ceiling, problems) from tools/secret_scan_allow.json."""
    path = Path(root) / ALLOW
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return [], 0, []
    except (OSError, ValueError) as e:
        raise ConfigError(f"cannot read {ALLOW}: {e}")
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        raise ConfigError(f"{ALLOW} must be an object with an `entries` list")
    entries, ceiling = data["entries"], data.get("ceiling")
    problems = []
    if not isinstance(ceiling, int) or isinstance(ceiling, bool) or ceiling < 0:
        problems.append("`ceiling` must be a non-negative integer")
        ceiling = len(entries)
    if len(entries) > ceiling:
        problems.append(f"{len(entries)} entries is over the ceiling of {ceiling} (the list may only shrink)")
    for i, e in enumerate(entries):
        tag = f"entry {i + 1}"
        if not isinstance(e, dict):
            problems.append(f"{tag} is not an object")
            continue
        files = _entry_files(e)
        rule = e.get("rule")
        label = f"{tag} ({', '.join(files) or 'no file'}, {rule})"
        if rule not in RULE_NAMES:
            problems.append(f"{tag} names an unknown rule {rule!r}")
        elif not files:
            problems.append(f"{label} has no file")
        elif not isinstance(e.get("reason"), str) or not e["reason"].strip():
            problems.append(f"{label} has no reason")
        elif "match" in e and (not isinstance(e["match"], str) or not e["match"]):
            problems.append(f"{label} has an empty match")
        elif rule in MATCH_REQUIRED and "match" not in e:
            problems.append(f"{label} needs a `match` naming the path or domain accepted")
    return entries, ceiling, problems


def _entry_files(entry):
    f = entry.get("file")
    if isinstance(f, str) and f:
        return [f]
    if isinstance(f, list) and f and all(isinstance(x, str) and x for x in f):
        return list(f)
    return []


def entry_covers(entry, hit):
    rule, rel, _n, matched = hit
    if entry.get("rule") != rule:
        return False
    if not any(rel == f or fnmatch.fnmatchcase(rel, f) for f in _entry_files(entry)):
        return False
    return entry.get("match", "") in matched


def apply_allow(hits, entries, judge_stale=True):
    """(remaining_hits, stale_entry_notes): hits no entry covers, and entries nothing used."""
    used = set()
    remaining = []
    for hit in hits:
        covered = [i for i, e in enumerate(entries) if isinstance(e, dict) and entry_covers(e, hit)]
        used.update(covered)
        if not covered:
            remaining.append(hit)
    stale = []
    if judge_stale:
        for i, e in enumerate(entries):
            if i not in used and isinstance(e, dict):
                stale.append(f"stale allow-list entry {i + 1} ({', '.join(_entry_files(e))}, {e.get('rule')}): nothing uses it")
    return remaining, stale


def format_hit(hit):
    rule, rel, n, _matched = hit
    return f"{rule}  {rel}" + (f":{n}" if n else "")


def run_check(root, diff_ref=None):
    """(problem_lines, hit_count) for check.py and the command line."""
    root = Path(root)
    entries, _ceiling, problems = load_allow(root)
    hits = scan_diff(root, diff_ref) if diff_ref else scan_tree(root)
    remaining, stale = apply_allow(hits, [e for e in entries if isinstance(e, dict)], judge_stale=not diff_ref)
    lines = [format_hit(h) for h in remaining] + stale + problems
    return lines, len(hits)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--diff", metavar="REF", help="scan only lines added since the merge base with REF")
    ap.add_argument("--rules", action="store_true", help="list the rule names")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 2
    if args.rules:
        print("\n".join(RULE_NAMES))
        return 0
    try:
        lines, total = run_check(args.root, args.diff)
    except Stop as e:
        print(f"secret scan could not run: {e}", file=sys.stderr)
        return 2
    for line in lines:
        print(f"SECRET-SCAN {line}")
    print(f"secret scan: {total} match(es), {len(lines)} problem(s)")
    return 1 if lines else 0


if __name__ == "__main__":
    sys.exit(main())
