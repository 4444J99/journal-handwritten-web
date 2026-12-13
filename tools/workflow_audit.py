#!/usr/bin/env python3
"""Audit GitHub Actions workflows for least privilege and safe action use (issue #755).

Usage: python3 tools/workflow_audit.py [WORKFLOW ...]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml


class WorkflowLoader(yaml.SafeLoader):
    """Safe loader that keeps `on`/`off`/`yes`/`no` as strings.

    GitHub reads workflow YAML with YAML 1.2 rules; PyYAML's 1.1 resolver would
    turn unquoted keys such as `ON: enabled` into booleans and break sorting.
    """


WorkflowLoader.yaml_implicit_resolvers = {
    key: [(tag, rx) for tag, rx in resolvers if tag != "tag:yaml.org,2002:bool"]
    for key, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
WorkflowLoader.yaml_implicit_resolvers = {
    key: [(tag, rx) for tag, rx in resolvers if tag != "tag:yaml.org,2002:timestamp"]
    for key, resolvers in WorkflowLoader.yaml_implicit_resolvers.items()
}
WorkflowLoader.add_implicit_resolver(
    "tag:yaml.org,2002:bool", re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"), list("tTfF"))

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github/workflows"
ALLOW = ROOT / "tools/workflow_audit_allow.json"
SHA = re.compile(r"[0-9a-fA-F]{40}\Z")
MAJOR = re.compile(r"v[1-9][0-9]*\Z")
PERMISSION_VALUES = {"read", "write", "none"}
# Actions strings use single quotes, doubled for a literal quote. A closing
# delimiter inside such a string belongs to the expression.
ACTIONS_STRING = r"'(?:[^']|'')*+'"
ACTIONS_EXPR = re.compile(r"\$\{\{((?:" + ACTIONS_STRING + r"|[^'}]|\}(?!\}))*+)\}\}")
ACTIONS_TOKEN = re.compile(ACTIONS_STRING + r"|[\w-]+|\S")
# Head-side (contributor) references only; base.sha / base.ref are the trusted side.
PR_HEAD = re.compile(
    r"pull_request[.\w]*\.head\b|pull_request['\"\]\[\s]*head\b|\[\s*['\"]head['\"]\s*\]|\bhead\.(?:sha|ref|repo)|head_ref|merge_commit_sha|refs/pull/|\bpull/", re.I)
# A checkout of PR code done from a shell step instead of actions/checkout.
PR_RUN_CHECKOUT = re.compile(
    r"gh\s+pr\s+checkout|git\s+(?:fetch|pull|checkout|switch)\b[^\n]*(?:\bpull/|refs/pull/|head_ref|pull_request[.\w]*\.head)", re.I)
GITHUB_TOKEN_EXPR = re.compile(r"\$\{\{(?:(?!\}\}).)*?\bgithub\s*(?:\.\s*token|\[\s*['\"]token['\"]\s*\])(?:(?!\}\}).)*\}\}", re.I | re.S)
# A shell presence test (builtin, so the value never reaches a process's argv): `[ -n "$T" ]`, `[[ ... ]]`,
# `test -n "$T"`. Command substitutions inside a test still execute and are never exempted.
CMD_SUBST = ("$(", "`", "<(", ">(")
PRESENCE_TEST = re.compile(r"^(?:\[\s.*\s\]|\[\[\s.*\s\]\]|test\s[^|]+)\Z")
COMPOUND_START = re.compile(r"\s*(?:if|elif|else|case|while|until|for|select|then|do|\{|\(|function\b|[A-Za-z_]\w*\s*\(\))")
SHELL_LEAD_KW = re.compile(r"^(?:(?:then|do|else|if|elif|while|until|!)\s+)+")
DECL_PREFIX = re.compile(r"^(?:export|local|readonly|declare|typeset)\b(?:\s+-[A-Za-z-]+|\s+--)*(?:\s+|\Z)")
ASSIGN_LHS = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)\+?=")
BARE_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?=\s|\Z)")
DOCKER_DIGEST = re.compile(r"docker://\S+@sha256:[0-9a-fA-F]{64}\Z")
WORKFLOW_GLOBS = ("*.yml", "*.yaml")


def _redirects_to_file(text: str) -> bool:
    """True when `text` redirects stdout to a file (`> path` or `>> path`) outside quotes.

    Used to distinguish writing secret text to a file from merely echoing it to the
    step's stdout log. Quoted spans are blanked so a `>` inside quoted text is not
    mistaken for a redirect, and `>&` / `2>&1` style fd duplicates are not file writes.
    """
    out: list[str] = []
    in_double = False
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n:
            out.append(ch)
            i += 2
            continue
        if ch == '"':
            in_double = not in_double
            i += 1
            continue
        if in_double:
            i += 1
            continue
        out.append(ch)
        i += 1
    flat = "".join(out)
    return bool(re.search(r">>\s*\S+|>\s*(?!&)\S+", flat))


def _checkout_targets_pr_code(with_: dict, env: dict) -> bool:
    """True when a `actions/checkout` under `pull_request_target` resolves to PR code.

    A literal `ref`/`repository` that names the head branch/sha is caught directly.
    An input of the form `${{ env.X }}` is resolved one level against the workflow,
    job and step environment, and the resolved value is checked the same way.
    """
    for key in ("ref", "repository"):
        value = str(with_.get(key, "") or "")
        if PR_HEAD.search(value):
            return True
        m = re.match(r"\$\{\{\s*env(?:\.\s*([A-Za-z_][A-Za-z0-9_]*)|\s*\[\s*(?:'([A-Za-z_][A-Za-z0-9_]*)'|\"([A-Za-z_][A-Za-z0-9_]*)\")\s*\])\s*\}\}\s*$", value)
        if m:
            name = m.group(1) or m.group(2) or m.group(3)
            resolved = str(env.get(name, "") or "")
            if PR_HEAD.search(resolved):
                return True
    return False


def _advance_shell_state(text: str, i: int, in_single: bool, stack: list[str]) -> tuple[int, bool]:
    """Advance one shell token at index `i`, updating quote and substitution state."""
    ch = text[i]
    if in_single:
        return i + 1, ch != "'"
    if ch == "\\" and i + 1 < len(text):
        return i + 2, False
    if text.startswith("$'", i) and (not stack or stack[-1] in ("cmd", "bt", "bracket")):
        # ANSI-C quoting: backslash escapes (including \') stay inside the string.
        j = i + 2
        while j < len(text) and text[j] != "'":
            j += 2 if text[j] == "\\" else 1
        return min(j + 1, len(text)), False
    if ch == "'" and (not stack or stack[-1] in ("cmd", "bt", "bracket")):
        return i + 1, True
    if ch == '"':
        if stack and stack[-1] == "dq":
            stack.pop()
        else:
            stack.append("dq")
        return i + 1, False
    if ch == "`":
        if stack and stack[-1] == "bt":
            stack.pop()
        else:
            stack.append("bt")
        return i + 1, False
    if text.startswith("$(", i):
        stack.append("cmd")
        return i + 2, False
    if ch == "(" and stack and stack[-1] in ("cmd", "paren"):
        stack.append("paren")
        return i + 1, False
    if ch == ")" and stack and stack[-1] in ("cmd", "paren"):
        stack.pop()
        return i + 1, False
    if text.startswith("[[", i) and (not stack or stack[-1] in ("cmd", "bt")) and (
        i == 0 or text[i - 1].isspace() or text[i - 1] in ";|&("
    ):
        stack.append("bracket")
        return i + 2, False
    if text.startswith("]]", i) and stack and stack[-1] == "bracket":
        stack.pop()
        return i + 2, False
    return i + 1, False


# A line ending in one of these makes the next line part of a block or an and/or list, so an
# assignment there may never run.
CONTINUES = re.compile(r"(?:\{|\(|&&|\|\||\|)\s*(?:#.*)?$")


def _ends_open(line: str) -> bool:
    """True when `line` ends inside a quote or substitution, so later lines may be string text."""
    in_single, stack, i = False, [], 0
    while i < len(line):
        i, in_single = _advance_shell_state(line, i, in_single, stack)
    return in_single or bool(stack)


def split_shell_segments(line: str) -> list[str]:
    """Split a shell line on top-level `&&`, `||`, `&` and `;`, stopping at comments."""
    return [seg for seg, _ in split_shell_segments_ex(line)]


def split_shell_segments_ex(line: str) -> list[tuple[str, str]]:
    """Like split_shell_segments, but pair each segment with the separator that follows it."""
    segments: list[tuple[str, str]] = []
    buf: list[str] = []
    in_single = False
    stack: list[str] = []
    i = 0
    n = len(line)
    while i < n:
        if not in_single and not stack:
            if line[i] == "#" and (i == 0 or line[i - 1].isspace()):
                break
            if line.startswith("&&", i) or line.startswith("||", i):
                segments.append(("".join(buf), line[i:i + 2]))
                buf.clear()
                i += 2
                continue
            if line[i] == "&" and (i == 0 or line[i - 1] not in "<>&|") and line[i + 1:i + 2] not in (">", "&"):
                # A lone `&` backgrounds the command before it; `>&`, `<&`, `&>` and `|&` are redirections.
                segments.append(("".join(buf), "&"))
                buf.clear()
                i += 1
                continue
            if line[i] == ";":
                segments.append(("".join(buf), ";"))
                buf.clear()
                i += 1
                continue
        nxt, in_single = _advance_shell_state(line, i, in_single, stack)
        buf.append(line[i:nxt])
        i = nxt
    segments.append(("".join(buf), ""))
    return segments


def split_assignments(segment: str) -> tuple[list[tuple[str, str]], str]:
    """Extract leading shell variable assignments from `segment` and return the rest."""
    seg = segment.lstrip()
    decl = DECL_PREFIX.match(seg)
    is_decl = bool(decl)
    pos = decl.end() if decl else 0
    assignments: list[tuple[str, str]] = []
    n = len(seg)
    while pos < n:
        while pos < n and seg[pos].isspace():
            pos += 1
        if pos >= n:
            break
        m = ASSIGN_LHS.match(seg, pos)
        if m:
            lhs = m.group(1)
            j = m.end()
            in_single = False
            stack: list[str] = []
            while j < n:
                if not in_single and not stack and seg[j].isspace():
                    break
                j, in_single = _advance_shell_state(seg, j, in_single, stack)
            assignments.append((lhs, seg[m.end():j]))
            pos = j
            continue
        if is_decl:
            bm = BARE_IDENT.match(seg, pos)
            if bm:
                pos = bm.end()
                continue
        break
    return assignments, seg[pos:].strip()


def mask_literals(text: str) -> str:
    """Blank out single-quoted and ANSI-C quoted text, where `$NAME` is not expanded."""
    out: list[str] = []
    in_double = False
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n:
            out.append("  " if text[i + 1] == "$" else text[i:i + 2])
            i += 2
        elif ch == '"':
            in_double = not in_double
            out.append(ch)
            i += 1
        elif not in_double and (ch == "'" or text.startswith("$'", i)):
            ansi = ch == "$"
            j = i + (2 if ansi else 1)
            while j < n and text[j] != "'":
                j += 2 if (ansi and text[j] == "\\") else 1
            end = min(j + 1, n)
            out.append(" " * (end - i))
            i = end
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def find_secret_refs(text: str, secret_vars: set[str], expr_vars: frozenset[str] = frozenset()) -> list[str]:
    """Return sorted secret-backed variable names expanded in `text`."""
    refs: list[str] = []
    shell_text = mask_literals(text)
    for name in sorted(secret_vars | set(expr_vars)):
        esc = re.escape(name)
        shell = rf"\$(?:env:{esc}\b|\{{{esc}(?:\}}|:(?!\+)|[#%/^,\-=?@])|{esc}\b)"
        # GitHub expressions are evaluated before the shell, so quoting does not hide them.
        expr = rf"\$\{{\{{\s*env(?:\.\s*{esc}\b|\[\s*['\"]{esc}['\"]\s*\])\s*\}}\}}"
        if (name in secret_vars and re.search(shell, shell_text)) or re.search(expr, text):
            refs.append(name)
    return refs


def load_allow(path: Path) -> tuple[dict[str, str], list[str]]:
    problems: list[str] = []
    try:
        raw = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        return {}, [f"{path}: allow-list cannot be read: {exc}"]
    if not isinstance(raw, dict):
        return {}, [f"{path}: allow-list must be an object mapping action references to reasons"]
    clean = {}
    for ref, reason in raw.items():
        if not isinstance(ref, str) or not isinstance(reason, str) or not reason.strip():
            problems.append(f"{path}: every allow-list entry needs a reference and a non-empty reason")
        else:
            clean[ref] = reason
    return clean, problems


def permission_needs(job: dict) -> dict[str, str]:
    """Return the conservative minimum permissions visible in one job."""
    text = json.dumps(job, sort_keys=True)
    needs: dict[str, str] = {}

    def need(name: str, level: str = "read") -> None:
        if level == "write" or name not in needs:
            needs[name] = level

    if "actions/checkout@" in text:
        need("contents")
    if "actions/deploy-pages@" in text or "actions/configure-pages@" in text:
        need("pages", "write")
        need("id-token", "write")
    if re.search(r"git push|repos/.*/pulls|pulls\.create|pullRequests", text, re.I):
        need("contents", "write")
        need("pull-requests", "write")
    if re.search(r"issues\.(?:create|update|createComment|updateComment|deleteComment)|/issues", text, re.I):
        need("issues", "write")
    if re.search(r"issues\.(?:list|search)|search\.issuesAndPullRequests", text, re.I):
        need("issues")
    if re.search(r"/actions/runs|actions\.list", text, re.I):
        need("actions")
    if re.search(r"checks\.|/check-runs", text, re.I):
        need("checks")
    return needs


def effective_permissions(workflow: dict, job: dict):
    return job.get("permissions", workflow.get("permissions"))


def check_permissions(path: Path, workflow: dict, jobs: dict,
                      allowed: dict[str, str], used_allow: set[str]) -> list[str]:
    found = []
    for name, job in jobs.items():
        if not isinstance(job, dict):
            continue
        perms = effective_permissions(workflow, job)
        prefix = f"{path}: job {name!r}"
        if perms is None:
            found.append(f"{prefix} has no top-level or per-job permissions block")
            continue
        if not isinstance(perms, dict):
            found.append(f"{prefix} permissions must be an explicit mapping, not {perms!r}")
            continue
        needs = permission_needs(job)
        for scope, level in perms.items():
            if level not in PERMISSION_VALUES:
                found.append(f"{prefix} has invalid {scope} permission {level!r}")
            # A write grant must be visible in the job (contents/pages/issues/... below) or be
            # named in the allow-list with a reason, because a repository helper script can use a
            # scope that static inspection cannot see.
            if level == "write" and needs.get(scope) != "write":
                key = f"permission:{path.name}:{name}:{scope}"
                if key in allowed:
                    used_allow.add(key)
                else:
                    found.append(f"{prefix} grants unneeded write permission: {scope} "
                                 f"(justify it with allow-list entry {key!r})")
    return found


def iter_steps(jobs: dict, workflow_env: dict | None = None):
    for job_name, job in jobs.items():
        if not isinstance(job, dict):
            continue
        inherited = dict(workflow_env or {})
        if isinstance(job.get("env"), dict):
            inherited.update(job["env"])
        for number, step in enumerate(job.get("steps", []) or [], 1):
            if isinstance(step, dict):
                yield job_name, number, inherited, step


def check_reference(where: str, uses: str, allowed: dict[str, str], used_allow: set[str], problems: list[str]) -> None:
    if uses.startswith("./"):
        return
    if uses.startswith("docker://"):
        if DOCKER_DIGEST.match(uses):
            return
        if uses in allowed:
            used_allow.add(uses)
        else:
            problems.append(f"{where} uses unpinned or unlisted action {uses!r} (container images need an @sha256 digest)")
        return
    action, sep, ref = uses.rpartition("@")
    valid = bool(sep and ref and (SHA.fullmatch(ref) or (action.startswith("actions/") and MAJOR.fullmatch(ref))))
    if valid:
        return
    if uses in allowed:
        used_allow.add(uses)
    else:
        problems.append(f"{where} uses unpinned or unlisted action {uses!r}")


def reads_secrets_context(text: str) -> bool:
    """Find a whole or indexed secrets context outside expression string literals."""
    for expression in ACTIONS_EXPR.finditer(text):
        previous = ""
        for token in ACTIONS_TOKEN.findall(expression[1]):
            if token.lower() == "secrets" and previous != ".":
                return True
            previous = token
    return False


def audit_file(path: Path, allowed: dict[str, str]) -> tuple[list[str], set[str]]:
    try:
        workflow = yaml.load(path.read_text(), Loader=WorkflowLoader)
    except (OSError, yaml.YAMLError) as exc:
        return [f"{path}: invalid YAML: {exc}"], set()
    if not isinstance(workflow, dict):
        return [f"{path}: workflow must be a mapping"], set()
    jobs = workflow.get("jobs", {})
    if not isinstance(jobs, dict):
        return [f"{path}: jobs must be a mapping"], set()
    used_allow: set[str] = set()
    problems = check_permissions(path, workflow, jobs, allowed, used_allow)

    # WorkflowLoader keeps the unquoted key `on` as a string.
    triggers = workflow.get("on", {})
    pr_target = triggers == "pull_request_target" or (
        isinstance(triggers, dict) and "pull_request_target" in triggers
    ) or (isinstance(triggers, list) and "pull_request_target" in triggers)

    top_env = workflow.get("env") if isinstance(workflow.get("env"), dict) else {}
    for job_name, job in jobs.items():
        uses = job.get("uses") if isinstance(job, dict) else None
        if isinstance(uses, str):
            check_reference(f"{path}: job {job_name!r}", uses, allowed, used_allow, problems)

    for job_name, number, inherited_env, step in iter_steps(jobs, top_env):
        where = f"{path}: job {job_name!r}, step {number}"
        env = dict(inherited_env)
        if isinstance(step.get("env"), dict):
            env.update(step["env"])
        uses = step.get("uses")
        if isinstance(uses, str):
            check_reference(where, uses, allowed, used_allow, problems)
        if pr_target and isinstance(uses, str) and uses.startswith("actions/checkout@"):
            with_ = step.get("with") or {}
            if _checkout_targets_pr_code(with_, env):
                problems.append(f"{where} checks out pull-request code under pull_request_target")

        run = step.get("run")
        if not isinstance(run, str):
            continue
        if pr_target and PR_RUN_CHECKOUT.search(run):
            problems.append(f"{where} checks out pull-request code under pull_request_target")
        if reads_secrets_context(run) or GITHUB_TOKEN_EXPR.search(run):
            problems.append(f"{where} puts a secrets expression directly in a command")
        secret_vars = {name for name, value in env.items()
                       if reads_secrets_context(str(value)) or GITHUB_TOKEN_EXPR.search(str(value)) or re.search(r"\bgithub\.token\b", str(value))}
        expr_vars = frozenset(secret_vars)  # `${{ env.NAME }}` is expanded before the shell can overwrite it
        conditional = False  # once a compound command has started, later assignments may not run
        for line_no, line in enumerate(run.splitlines(), 1):
            if COMPOUND_START.match(line) or "<<" in line or line.rstrip().endswith("\\") or _ends_open(line) or CONTINUES.search(line):
                conditional = True
            for seg_no, (segment, sep_after) in enumerate(split_shell_segments_ex(line)):
                stripped = segment.strip()
                seg = SHELL_LEAD_KW.sub("", stripped).strip()
                definite = seg_no == 0 and seg == stripped and not conditional and sep_after != "&"
                if not seg:
                    continue
                if PRESENCE_TEST.match(seg) and not any(tok in seg for tok in CMD_SUBST):
                    continue
                assignments, rest = split_assignments(seg)
                for lhs, rhs in assignments:
                    rhs_secrets = find_secret_refs(rhs, secret_vars, expr_vars)
                    if rhs_secrets and any(tok in rhs for tok in CMD_SUBST):
                        problems.append(f"{where}, run line {line_no} passes secret environment variable {rhs_secrets[0]} on a command line")
                    if not rest and rhs_secrets:
                        secret_vars.add(lhs)
                    elif (not rest and definite and not rhs_secrets and f"{lhs}+=" not in seg
                          and not reads_secrets_context(rhs) and not GITHUB_TOKEN_EXPR.search(rhs)):
                        secret_vars.discard(lhs)
                if not rest:
                    continue
                if PRESENCE_TEST.match(rest) and not any(tok in rest for tok in CMD_SUBST):
                    continue
                mentioned = find_secret_refs(rest, secret_vars, expr_vars)
                if not mentioned:
                    continue
                if re.match(r"(?:echo|printf)\b", rest):
                    if _redirects_to_file(rest):
                        problems.append(f"{where}, run line {line_no} writes secret environment variable {mentioned[0]} to a file")
                    else:
                        problems.append(f"{where}, run line {line_no} echoes secret environment variable {mentioned[0]}")
                else:
                    problems.append(f"{where}, run line {line_no} passes secret environment variable {mentioned[0]} on a command line")
    return problems, used_allow


def discover(directory: Path) -> list[Path]:
    """Every workflow GitHub runs from `directory`: both .yml and .yaml."""
    return sorted(p for pattern in WORKFLOW_GLOBS for p in directory.glob(pattern))


def audit(paths: list[Path], allow_path: Path = ALLOW, check_stale: bool = True,
          all_paths: list[Path] | None = None) -> list[str]:
    """Audit `paths`; `all_paths` scopes the stale allow-list check.

    When only a subset of workflows is audited, an allow-list entry used in another
    workflow must not be reported as stale. `all_paths` defaults to every workflow
    in `.github/workflows`, so a full-repo audit is unchanged.
    """
    allowed, problems = load_allow(allow_path)
    used: set[str] = set()
    for path in paths:
        file_problems, file_used = audit_file(path, allowed)
        problems.extend(file_problems)
        used.update(file_used)
    if check_stale:
        scope = all_paths if all_paths is not None else discover(WORKFLOWS)
        all_used: set[str] = set(used)
        for path in scope:
            if path in paths:
                continue
            _, file_used = audit_file(path, allowed)
            all_used.update(file_used)
        for ref in sorted(set(allowed) - all_used):
            problems.append(f"{allow_path}: stale action allow-list entry {ref!r}")
    return problems


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workflows", nargs="*", type=Path)
    parser.add_argument("--allow", type=Path, default=ALLOW)
    args = parser.parse_args(argv)
    paths = args.workflows or discover(WORKFLOWS)
    problems = audit(paths, args.allow, check_stale=not args.workflows)
    for problem in problems:
        print(f"WORKFLOW-AUDIT {problem}")
    print(f"workflow-audit: {len(paths)} workflow(s), {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
