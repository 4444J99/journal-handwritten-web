#!/usr/bin/env python3
"""Prove the public site builds from a clean git clone with only committed files (issue #678).

    python3 tools/fresh_build_check.py [--root DIR] [--ref REV] [--build tools/build_public.py] [--release FILE] [--keep]

Clones the repository at --ref (default HEAD) into a temporary directory, runs the build tool there
twice, and runs it once from the working tree. The three outputs must list the same files with the
same sha256 sums. A difference means one of:
  - untracked-file dependence: the working-tree build reads a file git does not track;
  - uncommitted-change dependence: the working tree differs from --ref;
  - timestamps, ordering or randomness: the two clone builds differ from each other.
The output of the clone builds is also searched for the absolute paths of the clone, the working tree
and the temporary directory; any hit fails ("absolute path").

Exit status: 0 reproducible; 1 builds differ or an absolute path leaked; 2 could not run (no git
repository, clone or build failed). Nothing is written to the repository. Stdlib only.
"""
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = "tools/build_public.py"
TIMEOUT = 600


class Refused(Exception):
    pass


def git(cwd, *args):
    p = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True)
    if p.returncode:
        raise Refused(f"git {' '.join(args)} failed: {(p.stderr or p.stdout).strip()}")
    return p.stdout.strip()


def sums(out):
    """{relative posix path: sha256} of every file under out."""
    found = {}
    for dirpath, _dirs, files in os.walk(out):
        for name in files:
            f = Path(dirpath) / name
            found[f.relative_to(out).as_posix()] = hashlib.sha256(f.read_bytes()).hexdigest()
    return found


def run_build(repo, build, out, release=None):
    script = Path(repo) / build
    if not script.is_file():
        raise Refused(f"{build} is not in {repo}")
    cmd = [sys.executable, str(script), str(out)]
    if release:
        cmd += ["--release", str(release)]
    env = dict(os.environ)
    env.pop("PYTHONHASHSEED", None)
    p = subprocess.run(cmd, cwd=str(repo), capture_output=True, text=True, timeout=TIMEOUT, env=env)
    if p.returncode:
        tail = "\n".join((p.stdout + p.stderr).strip().splitlines()[-8:])
        raise Refused(f"build failed in {repo} (exit {p.returncode}):\n{tail}")


def compare(label_a, a, label_b, b):
    out = []
    for path in sorted(set(a) | set(b)):
        if path not in b:
            out.append(f"only in {label_a}: {path}")
        elif path not in a:
            out.append(f"only in {label_b}: {path}")
        elif a[path] != b[path]:
            out.append(f"differs: {path} ({label_a} {a[path][:12]}, {label_b} {b[path][:12]})")
    return out


def absolute_paths(out, needles):
    hits = []
    for dirpath, _dirs, files in os.walk(out):
        for name in sorted(files):
            f = Path(dirpath) / name
            data = f.read_bytes()
            for needle in needles:
                if needle.encode() in data:
                    hits.append(f"absolute path in {f.relative_to(out).as_posix()}: {needle}")
    return sorted(hits)


def check(root, ref="HEAD", build=BUILD, release=None, keep=False, log=print):
    """Return (problems, details). problems is a list of strings; empty means reproducible."""
    root = Path(root).resolve()
    git(root, "rev-parse", "--git-dir")
    commit = git(root, "rev-parse", "--verify", ref + "^{commit}")
    tmp = Path(tempfile.mkdtemp(prefix="fresh-build-")).resolve()
    try:
        clone = tmp / "clone"
        git(tmp, "clone", "--quiet", "--no-hardlinks", "--no-checkout", str(root), str(clone))
        git(clone, "checkout", "--quiet", "--detach", commit)
        outs = {}
        for label, repo in (("clone-1", clone), ("clone-2", clone), ("tree", root)):
            out = tmp / ("out-" + label)
            run_build(repo, build, out, release)
            outs[label] = out
        s = {k: sums(v) for k, v in outs.items()}
        problems = []
        problems += [f"clone vs second clone build (timestamps, ordering or randomness) {x}" for x in compare("clone-1", s["clone-1"], "clone-2", s["clone-2"])]
        problems += [f"clone vs working tree (untracked or uncommitted dependence) {x}" for x in compare("clone", s["clone-1"], "tree", s["tree"])]
        needles = sorted({str(clone), str(root), str(tmp)} - {"/"}, key=len, reverse=True)
        problems += absolute_paths(outs["clone-1"], needles)
        details = {"commit": commit, "files": len(s["clone-1"])}
        if keep:
            log(f"kept {tmp}")
        return problems, details
    finally:
        if not keep:
            shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", default=str(ROOT), help="repository to check (default: this one)")
    ap.add_argument("--ref", default="HEAD", help="revision to clone and build (default HEAD)")
    ap.add_argument("--build", default=BUILD, help=f"build script inside the repository (default {BUILD}); called as SCRIPT OUT_DIR")
    ap.add_argument("--release", default=None, help="release list passed to the build as --release")
    ap.add_argument("--keep", action="store_true", help="keep the temporary directory")
    a = ap.parse_args(argv)
    try:
        problems, d = check(a.root, a.ref, a.build, a.release, a.keep)
    except Refused as e:
        print(f"fresh-build: could not run: {e}", file=sys.stderr)
        return 2
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"fresh-build: could not run: {e}", file=sys.stderr)
        return 2
    if problems:
        print(f"fresh-build: FAIL at {d['commit'][:12]}: {len(problems)} problem(s)")
        for p in problems:
            print("  " + p)
        return 1
    print(f"fresh-build: ok at {d['commit'][:12]}: {d['files']} files identical in a clean clone (twice) and the working tree")
    return 0


if __name__ == "__main__":
    sys.exit(main())
