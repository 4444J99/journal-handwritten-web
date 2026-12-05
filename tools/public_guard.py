#!/usr/bin/env python3
"""Public-content guard: fail a change that adds what this public repository must not carry (#299).

    python3 tools/public_guard.py                  # the change: merge-base with origin/main .. working tree
    python3 tools/public_guard.py --base REF       # the change: REF .. working tree (and commits REF..HEAD)
    python3 tools/public_guard.py --root PATH      # another checkout

This is the gate form of the public-content audit (tools/public_audit.py audits what a reader
sees; this guard checks what a change adds to the repository). It reads only what the change adds:
the files added or modified since the base (committed, staged, unstaged and untracked-but-not-ignored),
the lines each adds, and the messages of the commits base..HEAD. Rules:

  image-metadata   an added or changed image carries metadata. JPEG: the segments
                   facsimile_gate.jpeg_metadata_segments names (Exif/XMP, ICC, IPTC, comments,
                   other APPn). PNG: eXIf, iCCP, tEXt, zTXt, iTXt or tIME chunks. WebP: EXIF,
                   XMP or ICCP chunks. GIF: comment or application extensions other than looping.
  raw-photo        an added camera original: a raw or HEIC/TIFF file (RAW_PHOTO_EXTS), or an image
                   still carrying a camera's file name (IMG_1234, DSC_1234, PXL_20240101_...).
  private-export   an added notes export, OCR dump or raw intake file: the intake files
                   tools/match_witnesses.py reads (match_witnesses.INTAKE_FILES), a notes backup
                   envelope (tools/notes_backup.mjs format), an Evernote/hOCR export, or a JSON line
                   adding a key from match_witnesses.FORBIDDEN_PUBLIC_KEYS (less the ordinary record
                   field names title, text, lines and keywords, which the corpus itself uses).
  local-path       an added line names a local filesystem path (a macOS volume or home folder, a
                   Linux home folder, a scratch workspace, a Windows user folder, a file:// URL).
                   A path already present in the base tree is not new and passes.
  unreleased-text  an added line outside the corpus data folders (TEXT_HOMES), or a commit message,
                   carries a line of a piece that is not released or that sits on a flagged page.
                   Released: release/public.json (pieces, all_versions) or the page is in
                   release/facsimile/posted.json. Flagged: studio/data/review.json "flagged".
                   Lines are those of source/canonical.json (machine and reader text, and the
                   author's corrections), compared case- and punctuation-blind; a line shorter than
                   MIN_WORDS words or MIN_CHARS characters is too common to attribute and is not
                   compared.
  personal-name    an added line or commit message carries a personal name outside the author's own
                   recorded credit (the Studio's credit field, studio/notes.html #credit): an e-mail
                   address (no-reply addresses excepted), the credit's surname anywhere but inside the
                   full credit, or an author/credit/creator/artist/copyright/owner field or a © line
                   whose value is not the recorded credit.

A line that already exists, unchanged, in the base version of the same file is not new (a move or
reflow) and is not checked. Each failure is one line:  <file>:<line>: <rule>: <what>
where line 0 means the whole file and commit messages are named commit:<sha12>. Findings never quote
the offending text (it may be poem text, a path or a name): they name the rule, the piece or the key.
Output is sorted, so the same input gives the same bytes.

Exit codes: 0 clean; 1 findings; 3 the inputs cannot be read; 64 usage.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))
import facsimile_gate  # noqa: E402
import match_witnesses  # noqa: E402

EXIT_OK, EXIT_FINDINGS, EXIT_STOP, EXIT_USAGE = 0, 1, 3, 64
RULES = ("image-metadata", "raw-photo", "private-export", "local-path", "unreleased-text", "personal-name")

# Folders that hold the corpus by design (the source of record, the built sites, Studio data and
# exports, preserved release packets). Poem text added there is content, not a leak.
TEXT_HOMES = ("source/", "site/", "studio/", "studio-cf/", "exports/", "playground/", "proto/",
              "release/packets/", "release/posts/")
MIN_WORDS, MIN_CHARS = 4, 20

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
RAW_PHOTO_EXTS = {".heic", ".heif", ".dng", ".cr2", ".cr3", ".nef", ".arw", ".raf", ".orf", ".rw2", ".srw",
                  ".pef", ".raw", ".tif", ".tiff"}
CAMERA_NAME_RE = re.compile(r"^(?:IMG|DSC|DSCN|DSCF|PXL|MVIMG|DJI|GOPR)[_-]?\d{4,}", re.I)
EXPORT_EXTS = {".enex", ".hocr", ".notesairdropdocument"}
# match_witnesses' forbidden keys, less the plain record field names the corpus data uses everywhere.
PRIVATE_KEYS = tuple(sorted(match_witnesses.FORBIDDEN_PUBLIC_KEYS - {"title", "text", "lines", "keywords"}))
PRIVATE_KEY_RE = re.compile(r'"(' + "|".join(map(re.escape, PRIVATE_KEYS)) + r')"\s*:', re.I)
NOTES_BACKUP_RE = re.compile(r'"format"\s*:\s*"versforms-notes-backup"')

# Written so that this file never matches its own patterns.
LOCAL_PATH_RE = re.compile(
    r"(?:/Volume[s]/(?=[A-Za-z0-9])|/User[s]/[A-Za-z0-9._-]+|/hom[e]/[A-Za-z0-9._-]+/|/private/va[r]/|/va[r]/folders/"
    r"|/workspac[e]/(?=[A-Za-z0-9])"
    r"|\b[A-Za-z]:(?:\\\\|\\)User[s](?:\\\\|\\)|file:/{2,3}(?=[A-Za-z/]))[^\s\"'`<>)\]]*")
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
# no-reply and documentation addresses name no one
NOREPLY_RE = re.compile(r"(?:^|[.+])no-?reply@|@users\.noreply\.github\.com$|@example\.(?:com|org|net)$", re.I)
CREDIT_FIELD_RE = re.compile(
    r'"(?:author|credit|creator|artist|copyright|owner)"\s*:\s*"([^"]*)"'
    r'|<meta\s+name="(?:author|copyright)"\s+content="([^"]*)"'
    r'|(?:©|\bCopyright\s+(?=\d))\s*(?:\d{4}(?:[-–]\d{4})?,?\s*)?([A-Z][^\n.;,"<]*)')
CREDIT_INPUT_RE = re.compile(r'<input[^>]*\bid="credit"[^>]*\bvalue="([^"]+)"')
WORD_RE = re.compile(r"[a-z0-9']+")


class Stop(Exception):
    """Inputs that cannot be read."""


# ------------------------------------------------------------------ git

def git(root, *args, binary=False, check=True):
    p = subprocess.run(["git", "-C", str(root), *args], capture_output=True)
    if check and p.returncode:
        raise Stop(f"git {' '.join(args[:2])} failed: {p.stderr.decode('utf-8', 'replace').strip()}")
    return p.stdout if binary else p.stdout.decode("utf-8", "replace")


def resolve_base(root, base=None):
    """-> (commit sha, label). Default: the merge-base with origin/main, else main, else HEAD."""
    if base:
        sha = git(root, "rev-parse", "--verify", "--quiet", base + "^{commit}", check=False).strip()
        if not sha:
            raise Stop(f"base {base!r} is not a commit")
        return sha, base
    for ref in ("origin/main", "main"):
        sha = git(root, "merge-base", "HEAD", ref, check=False).strip()
        if sha:
            return sha, f"merge-base with {ref}"
    sha = git(root, "rev-parse", "--verify", "--quiet", "HEAD", check=False).strip()
    if not sha:
        raise Stop("no HEAD commit")
    return sha, "HEAD (no main branch found)"


def changed_files(root, base):
    """-> sorted [(path, old path or None)] for files added or modified since base, plus untracked files."""
    out = git(root, "diff", "--name-status", "-z", "-M", "--diff-filter=ACMRT", base)
    parts = [p for p in out.split("\0")]
    files, i = {}, 0
    while i < len(parts) and parts[i]:
        status = parts[i]
        if status[0] in "RC":
            old, new = parts[i + 1], parts[i + 2]
            files[new] = old
            i += 3
        else:
            files[parts[i + 1]] = parts[i + 1] if status[0] in "MT" else None
            i += 2
    for p in git(root, "ls-files", "--others", "--exclude-standard", "-z").split("\0"):
        if p:
            files.setdefault(p, None)
    return sorted(files.items())


def base_blob(root, base, path):
    if path is None:
        return None
    p = subprocess.run(["git", "-C", str(root), "show", f"{base}:{path}"], capture_output=True)
    return p.stdout if p.returncode == 0 else None


def previous_text(root, rev, path, old_path):
    """The text at rev that path's lines are compared with (None: every line
    is new). A rename changes the policy context, so all destination text is
    rechecked when its basename or corpus exemption changed."""
    if old_path and old_path != path and (Path(old_path).name != Path(path).name
                                          or old_path.startswith(TEXT_HOMES) != path.startswith(TEXT_HOMES)):
        return None
    return as_text(base_blob(root, rev, old_path))


def changed_files_in_commit(root, sha):
    """-> [(path, old path or None)] added or modified by one commit against its first parent."""
    out = git(root, "diff-tree", "--root", "--no-commit-id", "-r", "-M", "-z", "--name-status",
              "--diff-filter=ACMRT", sha)
    parts = out.split("\0")
    files, i = [], 0
    while i < len(parts) and parts[i]:
        status = parts[i]
        if status[0] in "RC":
            files.append((parts[i + 2], parts[i + 1]))
            i += 3
        else:
            files.append((parts[i + 1], parts[i + 1] if status[0] in "MT" else None))
            i += 2
    return files


def as_text(data):
    if data is None or b"\0" in data[:8192]:
        return None
    return data.decode("utf-8", "replace")


def commit_messages(root, base):
    out = git(root, "log", "--format=%H%x00%B%x1e", f"{base}..HEAD")
    msgs = []
    for rec in out.split("\x1e"):
        rec = rec.strip("\n")
        if "\0" in rec:
            sha, body = rec.split("\0", 1)
            msgs.append((sha.strip()[:12], body))
    return msgs


def base_local_paths(root, base):
    """Every local path token already in the base tree: those are not new."""
    p = subprocess.run(["git", "-C", str(root), "grep", "-I", "-h", "-o", "-P", LOCAL_PATH_RE.pattern, base],
                       capture_output=True)
    if p.returncode not in (0, 1):  # no -P support: fall back to reading every text blob
        found = set()
        for path in git(root, "ls-tree", "-r", "--name-only", "-z", base).split("\0"):
            text = as_text(base_blob(root, base, path)) if path else None
            if text:
                found.update(m.group(0) for m in LOCAL_PATH_RE.finditer(text))
        return found
    return set(p.stdout.decode("utf-8", "replace").splitlines())


# ------------------------------------------------------------------ the corpus

def norm_words(s):
    return tuple(WORD_RE.findall(s.casefold()))


def published_version_ids(pc):
    """The version(s) of a released piece that post_poem publishes without
    --include-versions: the top of the reader's stack (reader.top, an index
    into versionIds; post_poem.select_versions uses the same index). An author
    decision that picks another final lives in Studio data, not in this
    repository, so text from that version still reads as unreleased here; the
    guard errs toward a finding."""
    vids = list(pc.get("versionIds") or [])
    top = (pc.get("reader") or {}).get("top", pc.get("top", 0))
    if not isinstance(top, int) or isinstance(top, bool) or not 0 <= top < len(vids):
        top = 0
    return vids[top:top + 1]


class Corpus:
    """The lines a change must not add outside TEXT_HOMES: unreleased pieces and flagged pages."""

    def __init__(self, root):
        root = Path(root)
        try:
            canon = json.loads((root / "source" / "canonical.json").read_text(encoding="utf-8"))
            review = json.loads((root / "studio" / "data" / "review.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise Stop(f"cannot read source/canonical.json or studio/data/review.json: {e}")
        rel = _read_json(root / "release" / "public.json", {"pieces": []})
        try:
            import release_list
            _pj = root / "release" / "facsimile" / "posted.json"
            posted = release_list.read(_pj) if _pj.is_file() else {"posted": {}}
        except (OSError, ValueError) as e:
            raise Stop(f"release/facsimile/posted.json cannot be read: {e}")
        if not isinstance(rel, dict) or not isinstance(posted, dict):
            raise Stop("release/public.json or release/facsimile/posted.json is not an object")
        released = set(rel.get("pieces") or [])
        all_versions = set(rel.get("all_versions") or [])
        posted_pages = set((posted.get("posted") or {}))
        flagged = {f.get("page") for f in review.get("flagged") or [] if isinstance(f, dict)}

        versions = {v["id"]: v for v in canon.get("versions") or []}
        block_pieces, piece_flagged, released_blocks = {}, {}, set()
        for pc in canon.get("pieces") or []:
            vids = list(pc.get("versionIds") or [])
            public_vids = vids if pc.get("id") in all_versions else published_version_ids(pc)
            for vid in vids:
                for m in (versions.get(vid) or {}).get("members") or []:
                    if m.get("pageId") in flagged:
                        piece_flagged[pc["id"]] = True
                    for bid in m.get("blockIds") or []:
                        block_pieces.setdefault(bid, set()).add(pc["id"])
                        if pc.get("id") in released and vid in public_vids:
                            released_blocks.add(bid)
        reviews = (canon.get("reviews") or {}).get("current") or {}
        self.index = {}
        for ln in canon.get("lines") or []:
            pieces = sorted(block_pieces.get(ln.get("blockId"), ()))
            page = ln.get("pageId")
            is_released = (ln.get("blockId") in released_blocks or page in posted_pages)
            is_flagged = page in flagged or any(piece_flagged.get(p) for p in pieces)
            if is_released and not is_flagged:
                continue
            why = "flagged" if is_flagged else "unreleased"
            label = f"line {ln.get('id')} ({', '.join(pieces) or 'no piece'}, {why})"
            texts = [ln.get("originalText"), ln.get("readerOriginalText")]
            rv = reviews.get(ln.get("id"))
            if isinstance(rv, dict):
                texts.append(rv.get("text"))
            for t in texts:
                if not isinstance(t, str):
                    continue
                w = norm_words(t)
                if len(w) < MIN_WORDS or len(" ".join(w)) < MIN_CHARS:
                    continue
                self.index.setdefault(w[:2], {}).setdefault(w, label)

    def find(self, text):
        """-> sorted labels of the barred lines `text` contains (whole words, in order)."""
        w = norm_words(text)
        hits = set()
        for i in range(len(w) - 1):
            cands = self.index.get(w[i:i + 2])
            if not cands:
                continue
            for words, label in cands.items():
                if w[i:i + len(words)] == words:
                    hits.add(label)
        return sorted(hits)


def _read_json(path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Stop(f"cannot read {path.name}: {e}")


def recorded_credit(root):
    """The author's own recorded credit: the Studio's credit field default (studio/notes.html)."""
    try:
        html = (Path(root) / "studio" / "notes.html").read_text(encoding="utf-8")
    except OSError as e:
        raise Stop(f"cannot read studio/notes.html (the recorded credit): {e}")
    m = CREDIT_INPUT_RE.search(html)
    if not m:
        raise Stop("studio/notes.html has no credit field with a value (the recorded credit)")
    return m.group(1).strip()


# ------------------------------------------------------------------ images

def image_metadata(name, data):
    """-> sorted metadata kinds an image carries, or a one-item list naming why it cannot be read."""
    ext = Path(name).suffix.lower()
    try:
        if ext in (".jpg", ".jpeg"):
            return sorted(set(facsimile_gate.jpeg_metadata_segments(data)))
        if ext == ".png":
            return _png_metadata(data)
        if ext == ".webp":
            return _webp_metadata(data)
        if ext == ".gif":
            return _gif_metadata(data)
    except ValueError as e:
        return [f"unreadable image ({e})"]
    return []


PNG_META = {b"eXIf": "eXIf (Exif)", b"iCCP": "iCCP (ICC profile)", b"tEXt": "tEXt (text)", b"zTXt": "zTXt (text)",
            b"iTXt": "iTXt (text/XMP)", b"tIME": "tIME (timestamp)"}


def _png_metadata(data):
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    found, i = set(), 8
    while i + 8 <= len(data):
        length = int.from_bytes(data[i:i + 4], "big")
        kind = data[i + 4:i + 8]
        if kind in PNG_META:
            found.add(PNG_META[kind])
        if kind == b"IEND":
            break
        i += 12 + length
    else:
        raise ValueError("truncated PNG")
    return sorted(found)


def _webp_metadata(data):
    if data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise ValueError("not a WebP")
    found, i = set(), 12
    while i + 8 <= len(data):
        kind, length = data[i:i + 4], int.from_bytes(data[i + 4:i + 8], "little")
        if kind in (b"EXIF", b"XMP ", b"ICCP"):
            found.add(kind.decode().strip())
        i += 8 + length + (length & 1)
    return sorted(found)


def _gif_metadata(data):
    if data[:6] not in (b"GIF87a", b"GIF89a"):
        raise ValueError("not a GIF")
    found = set()
    i = 13
    flags = data[10]
    if flags & 0x80:
        i += 3 * (2 ** ((flags & 7) + 1))
    while i < len(data):
        b = data[i]
        if b == 0x3B:
            break
        if b == 0x21:
            label = data[i + 1]
            j = i + 2
            first = data[j + 1:j + 1 + data[j]] if j < len(data) else b""
            if label == 0xFE:
                found.add("comment extension")
            elif label == 0xFF and not first.startswith((b"NETSCAPE2.0", b"ANIMEXTS1.0")):
                found.add("application extension (XMP or other)")
            while j < len(data) and data[j]:
                j += data[j] + 1
            i = j + 1
        elif b == 0x2C:
            lflags = data[i + 9]
            i += 10
            if lflags & 0x80:
                i += 3 * (2 ** ((lflags & 7) + 1))
            i += 1  # LZW minimum code size
            while i < len(data) and data[i]:
                i += data[i] + 1
            i += 1
        else:
            raise ValueError(f"unexpected GIF block at byte {i}")
    return sorted(found)


# ------------------------------------------------------------------ text rules

def check_text_line(where, text, *, corpus, credit, base_paths, json_file, text_home):
    """-> [(where, rule, message)] for one added line (or one commit message line)."""
    out = []
    for m in LOCAL_PATH_RE.finditer(text):
        if m.group(0) not in base_paths:
            out.append((where, "local-path", "a local filesystem path"))
            break
    if json_file:
        for key in sorted({m.group(1).lower() for m in PRIVATE_KEY_RE.finditer(text)}):
            out.append((where, "private-export", f'private field "{key}" (match_witnesses.FORBIDDEN_PUBLIC_KEYS)'))
        if NOTES_BACKUP_RE.search(text):
            out.append((where, "private-export", "a notes backup envelope (tools/notes_backup.mjs)"))
    if not text_home:
        for label in corpus.find(text):
            out.append((where, "unreleased-text", f"carries {label}"))
    out.extend((where, "personal-name", msg) for msg in name_findings(text, credit))
    return out


def name_findings(text, credit):
    found = []
    if any(not NOREPLY_RE.search(m.group(0)) for m in EMAIL_RE.finditer(text)):
        found.append("an e-mail address")
    surname = credit.split()[-1] if credit.split() else ""
    if surname:
        rest = re.sub(re.escape(credit), " ", text, flags=re.I)
        if re.search(r"\b" + re.escape(surname) + r"\b", rest, re.I):
            found.append("the author's surname outside the recorded credit")
    for m in CREDIT_FIELD_RE.finditer(text):
        value = next((g for g in m.groups() if g is not None), "").strip()
        if value and value.casefold() != credit.casefold() and not _is_credit_phrase(value, credit):
            found.append("a credit or author field naming someone other than the recorded credit")
            break
    return found


def _is_credit_phrase(value, credit):
    """A © line's capture runs to the end of the clause: accept the credit followed by nothing but punctuation."""
    v = value.strip().rstrip(".").strip()
    return v.casefold() == credit.casefold()


# ------------------------------------------------------------------ the guard

def added_lines(new_text, old_text):
    """-> [(line number, text)] of lines in new_text that the base version did not already have."""
    old = set(ln.strip() for ln in old_text.splitlines()) if old_text is not None else set()
    return [(i, ln) for i, ln in enumerate(new_text.splitlines(), 1) if ln.strip() and ln.strip() not in old]


def guard(root, base=None):
    """-> (findings [(where, rule, message)] sorted, summary dict)."""
    root = Path(root).resolve()
    base_sha, base_label = resolve_base(root, base)
    corpus = Corpus(root)
    credit = recorded_credit(root)
    base_paths = base_local_paths(root, base_sha)
    files = changed_files(root, base_sha)
    findings = []
    for path, old_path in files:
        p = root / path
        if not p.is_file() or p.is_symlink():
            continue
        data = p.read_bytes()
        name, ext = Path(path).name, Path(path).suffix.lower()
        if ext in RAW_PHOTO_EXTS:
            findings.append((f"{path}:0", "raw-photo", f"a camera original ({ext} file)"))
        elif ext in IMAGE_EXTS and CAMERA_NAME_RE.match(name):
            findings.append((f"{path}:0", "raw-photo", "an image still carrying a camera's file name"))
        if ext in IMAGE_EXTS:
            meta = image_metadata(name, data)
            if meta:
                findings.append((f"{path}:0", "image-metadata", "carries " + ", ".join(meta)))
            continue
        if name in match_witnesses.INTAKE_FILES or ext in EXPORT_EXTS:
            findings.append((f"{path}:0", "private-export", "a raw intake, notes or OCR export file"))
        text = as_text(data)
        if text is None:
            continue
        old_text = previous_text(root, base_sha, path, old_path)
        json_file = ext == ".json"
        home = path.startswith(TEXT_HOMES)
        for n, line in added_lines(text, old_text):
            findings.extend(check_text_line(f"{path}:{n}", line, corpus=corpus, credit=credit, base_paths=base_paths,
                                            json_file=json_file, text_home=home))
    # A net diff cannot show a disclosure that a later commit removed: a file
    # committed and then deleted, or lines committed and then edited out of a
    # file that is kept. Every commit on the branch is compared with its parent,
    # as the net diff is with the base, so text the branch did not add (base
    # content edited and then deleted) is not reported. What the final tree
    # still holds is left to the net diff above, so nothing is reported twice.
    for sha in reversed(git(root, "rev-list", f"{base_sha}..HEAD").splitlines()):
        for path, old_path in changed_files_in_commit(root, sha):
            blob = base_blob(root, sha, path)
            if blob is None:
                continue
            final = root / path
            kept = final.is_file() and not final.is_symlink()
            final_data = final.read_bytes() if kept else None
            if final_data == blob:
                continue  # this version is the final one: the net diff checks it
            ext, name = Path(path).suffix.lower(), Path(path).name
            where = f"commit:{sha[:12]}:{path}"
            gone = "later removed" if not kept else "later replaced"
            if ext in RAW_PHOTO_EXTS or (ext in IMAGE_EXTS and CAMERA_NAME_RE.match(name)):
                if not kept:  # a kept file of this kind is reported by the net diff
                    findings.append((where + ":0", "raw-photo", f"a restricted image was committed and {gone}"))
            if ext in IMAGE_EXTS:
                meta = image_metadata(name, blob)
                if meta:
                    findings.append((where + ":0", "image-metadata",
                                     f"a version committed and {gone} carries " + ", ".join(meta)))
                continue
            if not kept and (name in match_witnesses.INTAKE_FILES or ext in EXPORT_EXTS):
                findings.append((where + ":0", "private-export",
                                 f"a raw intake, notes or OCR export file was committed and {gone}"))
            text = as_text(blob)
            if text is None:
                continue
            still = set(ln.strip() for ln in (as_text(final_data) or "").splitlines()) if kept else set()
            for n, line in added_lines(text, previous_text(root, sha + "^", path, old_path)):
                if line.strip() in still:
                    continue  # still in the final file: the net diff reports it
                findings.extend(check_text_line(f"{where}:{n}", line, corpus=corpus, credit=credit,
                                                base_paths=base_paths, json_file=ext == ".json",
                                                text_home=path.startswith(TEXT_HOMES)))
    msgs = commit_messages(root, base_sha)
    for sha, body in msgs:
        for n, line in enumerate(body.splitlines(), 1):
            if line.strip():
                findings.extend(check_text_line(f"commit:{sha}:{n}", line, corpus=corpus, credit=credit,
                                                base_paths=base_paths, json_file=False, text_home=False))
    findings = sorted(set(findings), key=_sort_key)
    return findings, {"base": base_sha[:12], "base_label": base_label, "files": len(files), "commits": len(msgs)}


def _sort_key(f):
    where, rule, msg = f
    head, _, num = where.rpartition(":")
    return (head, int(num) if num.isdigit() else 0, RULES.index(rule), msg)


def render(findings, summary):
    lines = [f"{w}: {r}: {m}" for w, r, m in findings]
    lines.append(f"public guard: base {summary['base']} ({summary['base_label']}), {summary['files']} changed file(s), "
                 f"{summary['commits']} commit(s): " + (f"{len(findings)} finding(s)" if findings else "OK"))
    return "\n".join(lines) + "\n"


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        print(f"{self.prog}: error: {message}", file=sys.stderr)
        raise SystemExit(EXIT_USAGE)


def main(argv=None):
    ap = _Parser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=str(ROOT), help="the checkout to check (default: this one)")
    ap.add_argument("--base", help="the commit the change is measured from (default: merge-base with origin/main)")
    try:
        a = ap.parse_args(argv if argv is not None else sys.argv[1:])
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else EXIT_USAGE
    try:
        findings, summary = guard(a.root, a.base)
    except (Stop, OSError) as e:
        print(f"STOP  {e}", file=sys.stderr)
        return EXIT_STOP
    sys.stdout.write(render(findings, summary))
    return EXIT_FINDINGS if findings else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
