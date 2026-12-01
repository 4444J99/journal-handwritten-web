#!/usr/bin/env python3
"""Restore author review documents that vanished from a newer Studio export.

Compares a prior export (the source of truth for what the author already confirmed
or corrected) to a current export, and writes a restore pack that
`studio-cf/import_export.py` can apply. It never invents a confirmation: only a
document that already exists in the prior export with status `confirmed` or
`corrected` (and a string `text` when corrected) is copied.

    python3 tools/restore_missing_reviews.py PRIOR_EXPORT CURRENT_EXPORT --list
    python3 tools/restore_missing_reviews.py PRIOR_EXPORT CURRENT_EXPORT --out RESTORE_DIR --ids ID [ID ...]
    python3 tools/restore_missing_reviews.py PRIOR_EXPORT CURRENT_EXPORT --out RESTORE_DIR --all-missing

`--list` only prints. Writing a pack needs an explicit id list (`--ids`) or
`--all-missing`. Studio clears a review by deleting its document, so a missing
id may be an intentional undo; `--all-missing` is for a known mass loss only.

Stdout names only review ids and statuses. Poem text, original readings and
corrected readings are never printed. The restore pack files hold the prior
document bytes exactly (including any text the author already wrote); keep that
pack outside the public repository and never commit it.

Exit codes: 0 pack written or listed, 1 nothing to restore, 64 usage error.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def load_reviews(export_dir: Path) -> dict[str, dict]:
    """Load reviews/*.json. An export with no reviews/ folder is empty (export_db omits empty collections)."""
    export_dir = Path(export_dir)
    if not export_dir.is_dir():
        raise SystemExit(f"not a directory: {export_dir}")
    root = export_dir / "reviews"
    if not root.exists():
        return {}
    if not root.is_dir():
        raise SystemExit(f"reviews path is not a directory: {root}")
    out = {}
    for f in sorted(root.glob("*.json")):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise SystemExit(f"cannot read {f}: {e}") from e
        if not isinstance(data, dict):
            raise SystemExit(f"{f}: not a JSON object")
        out[f.stem] = data
    return out


def is_author_review(doc: dict) -> bool:
    status = doc.get("status")
    if status == "confirmed":
        return True
    if status == "corrected" and isinstance(doc.get("text"), str):
        return True
    return False


def missing_author_reviews(prior: dict[str, dict], current: dict[str, dict]) -> list[str]:
    """Ids that the prior export holds as author reviews and the current one lacks or no longer holds as such."""
    missing = []
    for rid, doc in prior.items():
        if not is_author_review(doc):
            continue
        cur = current.get(rid)
        if cur is None or not is_author_review(cur):
            missing.append(rid)
    return sorted(missing)


def write_pack(prior: dict[str, dict], ids: list[str], out_dir: Path) -> None:
    reviews = out_dir / "reviews"
    if out_dir.exists() and any(out_dir.iterdir()):
        raise SystemExit(f"--out must be missing or empty: {out_dir}")
    reviews.mkdir(parents=True, exist_ok=False)
    for rid in ids:
        # rewrite with stable key order as stored; keep prior document as-is
        path = reviews / f"{rid}.json"
        path.write_text(json.dumps(prior[rid], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("prior", type=Path, help="older Studio export that still holds the author's reviews")
    ap.add_argument("current", type=Path, help="newer Studio export that is missing some of them")
    ap.add_argument("--out", type=Path, help="empty directory for the restore pack (reviews/*.json)")
    ap.add_argument("--list", action="store_true", help="print the missing ids and statuses; write nothing")
    ap.add_argument("--ids", nargs="+", help="only these missing ids (required with --out unless --all-missing)")
    ap.add_argument(
        "--all-missing",
        action="store_true",
        help="write every missing author review (use only when the loss is known, not for an undo)",
    )
    a = ap.parse_args(argv)

    if a.list and a.out is not None:
        print("use --list or --out, not both", file=sys.stderr)
        return 64
    if not a.list and a.out is None:
        print("give --out DIR or --list", file=sys.stderr)
        return 64
    if a.out is not None and not a.ids and not a.all_missing:
        print("with --out, give --ids ID ... or --all-missing", file=sys.stderr)
        return 64
    if a.ids and a.all_missing:
        print("use --ids or --all-missing, not both", file=sys.stderr)
        return 64

    prior = load_reviews(a.prior)
    current = load_reviews(a.current)
    missing = missing_author_reviews(prior, current)
    if not missing:
        print("nothing to restore: every prior confirmed/corrected review is present in the current export")
        return 1

    if a.ids:
        unknown = [i for i in a.ids if i not in missing]
        if unknown:
            print(f"not missing (or not an author review) in the prior export: {', '.join(unknown)}", file=sys.stderr)
            return 64
        ids = list(a.ids)
    else:
        ids = missing

    for rid in ids:
        print(f"{rid}\t{prior[rid].get('status')}")

    if a.list:
        print(f"{len(ids)} missing author review(s)", file=sys.stderr)
        return 0

    write_pack(prior, ids, a.out)
    print(f"wrote {len(ids)} review(s) under {a.out}/reviews", file=sys.stderr)
    print(
        "next: python3 studio-cf/import_export.py "
        f"{a.out} --sql-out restore.sql --remote   # then run the printed wrangler command",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
