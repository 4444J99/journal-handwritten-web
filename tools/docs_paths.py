#!/usr/bin/env python3
"""Docs stay true to the repository (journal-handwritten-web #522).

Every repository path documented in docs/**, TEST_INFRA.md, TEST_READY.md or
CLAUDE.md (backticked paths and link targets) names a file tracked in git or
present in this checkout, and every `python3 tools/<name>.py` /
`node tools/<name>.mjs` command documented there names a tracked tool whose
every documented flag is declared by that tool -- verified by argparse
introspection of its source (its add_argument calls) or, failing that, a plain
text search of the source; the method used is stated for each flag.

    python3 tools/docs_paths.py          # problems and a count, exit 1 on any problem

It is also run by tools/check.py as the "docs-paths" check.

The exclusion classes mirror tests/test_readme_paths.py: absolute and home
paths, URLs, other repositories (4444J99/...), placeholders (<piece>,
EXPORT_DIR, POSTS, DIR, <suite>, <venv>, ...), and bare file names without a
folder (bare code files excepted: they must exist somewhere in the repository).
A slashy token is only a repository-path candidate when its first segment is a
known repository root (any top-level tracked directory, plus the historical
roots app_build/, review_build/, review/, archive-bundle/ and .venv/ that the
recovery inventory names on purpose); timezone strings, MIME types, env
assignments and diff-style a//b/ tokens are not paths.

Historical paths a doc names on purpose although they are absent go in
DOCUMENTED_ABSENT with a reason; each entry is verified really absent from git,
so the list cannot hide a file that came back. Link checking itself
(tools/docs_links.py, issues #499/#510) is deliberately out of scope.
"""
import ast
import posixpath
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCANNED = ("docs", "TEST_INFRA.md", "TEST_READY.md", "CLAUDE.md")

# Historical folders and scripts the recovery inventory names on purpose as
# absent, plus .venv (created by the bootstrap tool, never committed).
HISTORICAL_ROOTS = ("app_build", "review_build", "review", "archive-bundle", ".venv")

CODE = re.compile(r"\.(py|mjs|cjs|js)$")
FILEISH = re.compile(r"\.(py|mjs|cjs|js|json|md|html|txt|sha256|pdf|csv|ya?ml|png|jpe?g|webp|woff2)$")

# path -> why a scanned doc names it although it is not tracked in this repository.
# Every key must still be named by a scanned doc, and every key must really be
# absent from git (verified by test_documented_absent_paths_are_absent).
DOCUMENTED_ABSENT = {
    # Historical rebuild folders and scripts, never recovered
    # (docs/plan.md, "Historical recovery inventory"):
    "app_build": "first build sessions' folder, never recovered",
    "app_build/assemble.py": "historical rebuild script, never recovered",
    "app_build/build.py": "historical rebuild script, never recovered",
    "app_build/ingest_version.py": "historical ingest script, never recovered",
    "review_build": "first build sessions' folder, never recovered",
    "review_build/apply_reviews.py": "historical rebuild script, never recovered",
    "review_build/build_data.py": "historical rebuild script, never recovered",
    # The same historical scripts referenced by their bare names
    "apply_reviews.py": "historical rebuild script, never recovered",
    "assemble.py": "historical rebuild script, never recovered",
    "ingest_fillin.py": "lost historical script, rebuilt as tools/fillin_font.py",
    # The older studio page, superseded by studio/index.html
    "review/index.html": "superseded by studio/index.html",
    # Git-ignored build output and not-yet-chosen public files
    "archive-bundle": "git-ignored output of tools/archive_bundle.py build",
    # Created by the bootstrap tool; never committed
    ".venv/bin/python": "created by tools/bootstrap_env.py; untracked",
    ".venv/bin/pip": "created by tools/bootstrap_env.py; untracked",
    # Generated sidecars, not generated in this checkout yet
    "source/witness_links.json": "written by tools/match_witnesses.py; not generated yet",
    "source/chronology.json": "written by tools/build_chronology.py; not generated yet",
    # Historical artifact-era build scripts, not recovered
    # (docs/chats/2026-11-29-archive-facsimile-card-reel-audio.md):
    "audio.py": "historical artifact-era build script, not recovered",
    "audio3.py": "historical artifact-era build script, not recovered",
    "build6.py": "historical artifact-era build script, not recovered",
    "midi.py": "historical artifact-era build script, not recovered",
    "reel2.py": "historical artifact-era build script, not recovered",
    "story.py": "historical artifact-era build script, not recovered",
    # Planned audio tooling that was never built
    "audio_build/score_compiler.py": "planned score compiler; never built",
    "audio.js": "planned client audio bridge; not built and not claimed delivered",
    # Voice-bank spec code parts, kept with the voice-bank spec
    "cut_diphones.py": "voice-bank spec code part; kept with the voice-bank spec",
    "pitchmarks.py": "voice-bank spec code part; kept with the voice-bank spec",
    # Session scratchpad and cross-repo scripts
    "pfp2.py": "session scratchpad script; not retained in this repository",
    "renderings.py": "lives in an external script repository, not this one",
    # Validation tooling that was planned but never built; its rules now live
    # in tools/validate_coord.py and run through tools/check.py
    "check_parts.py": "planned validation tool; never built, rules now in tools/validate_coord.py",
    "tools/check_parts.py": "planned validation tool; never built, rules now in tools/validate_coord.py",
    # Planned variorum build steps that never landed in main
    "tools/variorum_tokenizer.py": "planned variorum tokenizer; superseded by tools/variorum_ast.py",
    "tools/variorum_ast_builder.py": "planned builder name; the landed tool is tools/variorum_ast.py",
    "tools/ingest_captures.py": "planned capture-ingest step, never built",
    "tools/derive_post.py": "planned post-payload step, never built",
    "tools/harvest_macos_witnesses.py": "proposed harvester; capture stays in the private capture repo, none belongs here",
    "tools/variorum_social_projection.py": "recorded as not existing in the archival-civilization chat",
    # Historical / cross-repo paths
    "claude/review_studio_v2.html": "historical review-studio page from the artifact era",
    "source/external": "private author-supplied import store, outside this repository",
    "source/parts.json": "planned parts registry; superseded by validate_coord.py",
    "source/variorum-font-evidence.json": "author-prepared font evidence supplement, not in this repository",
    "source/variorum.json": "optional author-supplied supplement name; not part of this checkout",
    "studio-cf/import_export.scan": "studio-cf import/export scan interface; lives in the studio-cf repository",
    "site/shell.html": "belongs to the published 4444J99/versforms build",
    "site/broadside": "broadside output folder written by tools/broadside.py into a public build",
    # Planned documents never written
    "docs/schemas/variorum-ast-v1.schema.json": "planned schema; never written",
    "docs/committee/corpus-gaps.md": "planned committee document; worklist only, never written",
    "docs/verification/t04-t02-integration-2026-11-05.md": "T04 integration record kept in the T04 scratch checkout",
    "docs/research": "research reports folder; not in this repository",
    # Name patterns rather than committed files
    "docs/chats/D-release-day-run.md": "daily run record name pattern (D stands for the release day)",
    "docs/verification/phone-YYYY-MM-DD.md": "phone verification record name pattern (YYYY-MM-DD is the date)",
    # Notebook chat records whose branches were never pushed to main; marked
    # "not in the repository" in the provenance and stale-PR records
    "docs/notebook-chat-01-variorum-coordinates": "notebook chat plain name; externalized under docs/chats/2026-11-22-versforms-notebook-externalization/01-variorum-coordinates-and-schema.md",
    "docs/notebook-chat-02-post-metadata-ast-tei": "notebook chat plain name; branch never pushed, marked not in the repository",
    "docs/notebook-chat-03-generative-audio-scores": "notebook chat plain name; branch never pushed, marked not in the repository",
    "docs/notebook-chat-04-repo-ecosystem-map": "notebook chat plain name; branch never pushed, marked not in the repository",
    "docs/notebook-chat-05-archival-civilization-witnesses": "notebook chat plain name; branch never pushed, marked not in the repository",
    "docs/notebook-export-index-20261122": "notebook export index plain name; branch never pushed, marked not in the repository",
    # Notebook chat sub-records referenced as "not in the repository"
    "docs/chats/2026-11-22-versforms-notebook-externalization/02-post-metadata-captures-and-tei.md": "notebook chat sub-record; branch never pushed, marked not in the repository",
    "docs/chats/2026-11-22-versforms-notebook-externalization/03-generative-audio-from-variorum-metadata.md": "notebook chat sub-record; branch never pushed, marked not in the repository",
    "docs/chats/2026-11-22-versforms-notebook-externalization/04-cross-repo-ecosystem-map.md": "notebook chat sub-record; branch never pushed, marked not in the repository",
    "docs/chats/2026-11-22-versforms-notebook-externalization/05-archival-civilization-and-witness-pipeline.md": "notebook chat sub-record; branch never pushed, marked not in the repository",
    # Glob-style references; no single file by these names
    "studio/notes-.mjs": "glob-style reference (studio/notes-*.mjs) to the notes layer files",
    "tests/test_notes_.mjs": "glob-style reference (tests/test_notes_*.mjs) to the notes layer tests",
    # Suggested test from a build plan; never written
    "tests/public-reader.test.mjs": "suggested reader test from the variorum build plan; never written",
    # Copyright deposit path template
    "release/PIECE.json": "copyright deposit path template (PIECE.json stands for the piece's file)",
    # Author template, filled in by the author, never committed
    "release/profile/profile.json": "author's profile template; filled in by the author, never committed",
    # Git-ignored release output folders and files, documented by name but
    # produced by build tools and never committed (git check-ignore only
    # returns a subset when probed with hundreds of paths, so they are listed
    # here explicitly rather than relying on the ignored-set probe).
    "playground/dist": "git-ignored build output folder written by playground/build.py",
    "release/avatar": "git-ignored output folder for the avatar handoff tool",
    "release/caption-options": "git-ignored output folder for caption opening options",
    "release/copyright/out": "git-ignored output folder for copyright deposit PDFs",
    "release/deposits": "git-ignored output folder for deposit bundles",
    "release/posts": "git-ignored output folder for facsimile packages",
    "release/posts/dashboard.html": "git-ignored posting-log dashboard HTML",
    "release/press/press-packet.json": "git-ignored press packet filled in by the author",
    "release/review/flagged-pages-pack": "git-ignored flagged-pages review pack output folder",
    "release/review/flagged-pages.html": "git-ignored flagged-pages review sheet HTML",
}


def is_placeholder(name: str) -> bool:
    first = name.split("/")[0]
    return any(c in name for c in "<>*{}…") or bool(re.fullmatch(r"[A-Z][A-Z0-9_]*", first))


def repo_roots(root: Path) -> set[str]:
    """Top-level directory names in the index and in HEAD (so a root whose last
    file was just deleted or renamed is still recognised, and its stale
    references are still flagged), plus the historical absent roots."""
    roots = set()
    for cmd in (["ls-files", "-z"], ["ls-tree", "-r", "-z", "--name-only", "HEAD"]):
        r = subprocess.run(["git", *cmd], cwd=root, capture_output=True)
        if r.returncode == 0:
            for p in r.stdout.split(b"\0"):
                if p:
                    roots.add(p.decode("utf-8", "replace").split("/", 1)[0])
    roots.update(HISTORICAL_ROOTS)
    return roots


def _resolve_link(target: str, base: str) -> str:
    """A markdown link target resolves relative to the doc that contains it;
    root-relative, home, URL and above-root targets are left as-is."""
    if target.startswith(("/", "~", "http:", "https:", "file:", "mailto:", "../")):
        return target
    if not base:
        return target
    resolved = posixpath.normpath((Path(base) / target).as_posix())
    if resolved.startswith(("../", "/")):
        return target
    return resolved


def candidates(text: str, roots: set[str], base: str = "") -> set[str]:
    """Repository-path candidates from backtick spans (root-relative, as docs
    write them) and link targets (relative to the doc that contains them).

    A slashy token qualifies only under a known repository root, so timezone
    strings (`America/New_York`), MIME types (`image/png`), environment
    assignments (`E2E_JHW_PYTHON=...`) and diff-style tokens (`a/`, `3/100`)
    are not mistaken for paths.
    """
    tokens = set()
    for m in re.finditer(r"`([^`\n]+)`", text):
        tokens.update(m.group(1).split())
    for m in re.finditer(r"\]\(([^)\s]+)\)", text):
        tokens.add(_resolve_link(m.group(1), base))
    out = set()
    for t in tokens:
        t = t.strip("(),;:'\"[]`").split("#")[0]
        if "::" in t:  # pytest node id or symbol reference (kit.py::ink_metrics), not a path
            t = t.split("::", 1)[0]
        if t.endswith("..."):  # prose ellipsis (tools/...), not a path
            t = t[:-3]
        had_slash = "/" in t
        t = t.rstrip("/")
        if not t or t.startswith(("/", "~", "-", "http:", "https:", "file:", "../", "4444J99/")):
            continue
        if is_placeholder(t):
            continue
        if had_slash:
            if t.split("/", 1)[0] not in roots:
                continue  # slashy, but not under a repository root
        elif not FILEISH.search(t) or t.startswith("."):
            continue  # bare name without an extension (or a bare extension): not a repository path
        out.add(t)
    return out


def tracked(root: Path) -> set[str]:
    r = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True)
    if r.returncode != 0:
        return set()
    return {p.decode("utf-8", "replace") for p in r.stdout.split(b"\0") if p}


CMD = re.compile(r"(?:python3|node) tools/([A-Za-z0-9_.-]+\.(?:py|mjs))\b")


def documented_commands(text: str) -> list[tuple[str, str, set[str]]]:
    """(runner, tool, flags) for every documented python3 tools/X.py /
    node tools/X.mjs command; flags are the -/-prefixed tokens on that line."""
    out = []
    for m in CMD.finditer(text):
        # A command inside backticks is bounded by the closing backtick; a
        # plain-text command runs to the end of its line. This keeps flags
        # from a later command on the same line from being blamed on the
        # earlier one, and keeps the closing backtick out of the flag token.
        start_span = text.rfind("`", 0, m.start())
        end_span = text.find("`", m.end())
        if start_span != -1 and end_span != -1 and start_span < m.start() < end_span:
            region_end = end_span
        else:
            line_end = text.find("\n", m.end())
            region_end = len(text) if line_end == -1 else line_end
        # Follow `\` line continuations so flags on the next line still
        # belong to this command.
        pos = m.end()
        while True:
            nl = text.find("\n", pos)
            if nl == -1 or nl >= region_end:
                break
            if text[nl - 1] != "\\":
                region_end = nl
                break
            pos = nl + 1
        tail = text[m.end():region_end]
        flags = set()
        for tok in tail.split():
            if "`" in tok:  # a new code span starts: the command's flags end here
                break
            if tok in ("&&", "||", ";", "|", "&"):
                break  # a shell separator ends this command; later flags belong to the next one
            last = tok.endswith(";")  # `--flag;` is the command's last token
            tok = tok.strip("[]()<>,;:'\"`").rstrip(".,;:)]}")
            if tok.startswith("--") and "=" in tok:
                tok = tok.split("=", 1)[0]  # --option=value: the flag is the part before "="
            if tok.startswith("-") and len(tok) > 1 and any(ch.isalnum() for ch in tok):
                flags.add(tok)
            if last:
                break
        parts = m.group(0).split()
        out.append((parts[0], parts[1], flags))
    return out


def argparse_flags(source: str) -> set[str]:
    """Option strings declared by add_argument calls (static introspection of
    the tool's argparse use; the tool itself is never imported)."""
    flags = {"-h", "--help"}  # argparse adds them to every parser
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return flags
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "add_argument"):
            continue
        for arg in node.args:
            if (isinstance(arg, ast.Constant) and isinstance(arg.value, str)
                    and arg.value.startswith("-") and len(arg.value) > 1):
                flags.add(arg.value)
    return flags


FLAG_IN_SOURCE = re.compile(r"(?<![\w-])(-[A-Za-z0-9]|--[A-Za-z0-9][A-Za-z0-9_-]*)(?![\w-])")


def flag_method(tool: str, flag: str, source: str):
    """(method, found): "argparse", "source text", or None when the flag is
    declared nowhere in the tool."""
    if flag in argparse_flags(source):
        return "argparse", True
    if FLAG_IN_SOURCE.fullmatch(flag) and re.search(
        r"(?<![\w-])" + re.escape(flag) + r"(?![\w-])", source
    ):
        return "source text", True
    return None, False


def ignored(root: Path, paths: list[str]) -> set[str]:
    """Paths git deliberately leaves untracked (git-ignored). Documenting them
    is not a stale reference, whether or not the output has been built yet.
    Directory patterns in .gitignore end with "/", so both forms are probed."""
    probes = []
    for p in paths:
        probes.append(p)
        if "/" in p:
            probes.append(p + "/")
    r = subprocess.run(["git", "check-ignore", "--no-index", "-z", "--stdin"], cwd=root,
                       input="\0".join(probes).encode(), capture_output=True)
    return {p.decode("utf-8", "replace").rstrip("/") for p in r.stdout.split(b"\0") if p}


def present(root: Path, p: str, tracked_files: set[str], ignored_set: set[str]) -> bool:
    """True when path p exists in this checkout: tracked in git, below a
    tracked folder, present on disk (local outputs and builds count), or
    deliberately git-ignored. Docs also reference multiword file names by their
    first word (`claude/Business ...`), a folder's extension continuation
    (`docs/chats/...research` for the `.md` record), so those prefixes count."""
    if p in tracked_files or p in ignored_set:
        return True
    if (root / p).exists():
        return True
    for t in tracked_files:
        if t == p or t.startswith(p + "/") or t.startswith(p + " "):
            return True
        # Extension completion is for extensionless shorthand only; a fully
        # named file (docs/guide.md) is not satisfied by docs/guide.md.bak.
        if "." not in p.rsplit("/", 1)[-1] and t.startswith(p + "."):
            return True
    return False


def touches_documented_path(root: Path, changed: list[str]) -> bool:
    """True when any changed (edited, deleted or renamed) path is one the docs
    reference, by the same prefix rules present() accepts."""
    _, all_paths, _ = scan(root)
    for c in changed:
        for p in all_paths:
            if c == p or c.startswith(p + "/") or c.startswith(p + " ") or (
                    "." not in p.rsplit("/", 1)[-1] and c.startswith(p + ".")):
                return True
    return False


def check_path(root: Path, p: str, tracked_files: set[str], ignored_set: set[str],
               problems: list[str]):
    if p in DOCUMENTED_ABSENT:
        return
    if "/" not in p:
        if CODE.search(p):
            found = [q for q in root.rglob(p)
                     if ".venv" not in q.parts and "node_modules" not in q.parts]
            if not found:
                problems.append(f"MISSING PATH  {p}  (named in docs, nowhere in the repository)")
        return  # a bare non-code name: not a repository path
    if not present(root, p, tracked_files, ignored_set):
        problems.append(f"MISSING PATH  {p}  (named in docs, not in git and not on disk)")


def read_texts(root: Path = ROOT) -> dict[str, tuple[str, str]]:
    """Read every scanned doc, keyed by relative path with its link base
    (the doc's folder, so relative link targets resolve correctly)."""
    texts: dict[str, tuple[str, str]] = {}
    for name in SCANNED:
        path = root / name
        if path.is_dir():
            for f in sorted(path.rglob("*.md")):
                rel = f.relative_to(root).as_posix()
                base = str(Path(rel).parent)
                if base == ".":
                    base = ""
                texts[rel] = (f.read_text(encoding="utf-8", errors="replace"), base)
        elif path.is_file():
            texts[name] = (path.read_text(encoding="utf-8", errors="replace"), "")
    return texts


def collect(texts: dict[str, tuple[str, str]], roots: set[str]
            ) -> tuple[set[str], dict[tuple[str, str], set[str]]]:
    """Path candidates and documented commands from an in-memory doc set."""
    all_paths: set[str] = set()
    commands: dict[tuple[str, str], set[str]] = {}
    for text, base in texts.values():
        all_paths |= candidates(text, roots, base)
        for runner, tool, flags in documented_commands(text):
            commands.setdefault((runner, tool), set()).update(flags)
    return all_paths, commands


def check(root: Path = ROOT) -> list[str]:
    """Problems: documented paths that are absent, documented commands whose
    tool is absent, and documented flags the tool does not declare."""
    return evaluate(read_texts(root), tracked(root), ignored(root, []), repo_roots(root), root)


def evaluate(texts: dict[str, tuple[str, str]], tracked_files: set[str],
             ignored_set: set[str], roots: set[str], root: Path = ROOT) -> list[str]:
    """Core check over an in-memory doc set (also used by tests)."""
    problems: list[str] = []
    all_paths, commands = collect(texts, roots)
    ignored_set = ignored_set or ignored(root, sorted(all_paths))

    for p in sorted(all_paths):
        check_path(root, p, tracked_files, ignored_set, problems)

    sources: dict[str, str] = {}
    for (runner, tool) in sorted(commands):
        tool_rel = f"tools/{tool}" if not tool.startswith("tools/") else tool
        if tool_rel not in tracked_files:
            problems.append(f"MISSING TOOL  {tool_rel}  ({runner} {tool_rel} is documented, not tracked in git)")
            continue
        if tool not in sources:
            sources[tool] = (root / tool_rel).read_text(encoding="utf-8", errors="replace")
        source = sources[tool]
        for flag in sorted(commands[(runner, tool)]):
            method, found = flag_method(tool, flag, source)
            if not found:
                problems.append(f"UNDECLARED FLAG  {flag}  ({runner} {tool_rel}: documented in docs, "
                                f"declared nowhere in the tool's argparse or source text)")

    return problems


def scan(root: Path = ROOT) -> tuple[dict[str, str], set[str], dict[tuple[str, str], set[str]]]:
    """Read every scanned doc, and collect its path candidates and commands."""
    texts = read_texts(root)
    all_paths, commands = collect(texts, repo_roots(root))
    return texts, all_paths, commands


def main(argv=None) -> int:
    _, all_paths, commands = scan(ROOT)
    problems = check(ROOT)
    for p in problems:
        print(p)
    print(f"docs paths: {len(all_paths) + len(commands)} referenced paths and commands checked, "
          f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
