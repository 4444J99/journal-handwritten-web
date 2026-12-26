#!/usr/bin/env python3
"""Check a private press packet for completeness; never write copy, never contact anyone (#43).

The author wants press and critical attention for the project (docs/decisions.md, 2026-10-31).
docs/audience/release-and-press.md sets what a later press packet needs: the author's own copy,
cleared assets with provenance, a stable public address, and outlets that meet six criteria.
This tool reads one packet record (schema versforms.press-packet.v1) and reports which of
those inputs are present and which outlets qualify. It fills nothing: a missing description,
bio or contact stays missing until the author writes it.

    python3 tools/press_readiness.py --template > release/press/press-packet.json   # start a packet
    python3 tools/press_readiness.py                                                # check it
    python3 tools/press_readiness.py --packet PATH --assets-root DIR --json

release/press/press-packet.json is git-ignored (it holds the contact route). The template
committed beside it holds no copy. The count of posted facsimiles comes from
release/facsimile/posted.json and is reported as a fact only: a count never makes the project
press-ready, and no reminder is scheduled (decision register D15).

Exit status: 0 the packet is complete for the author's review, 3 something is missing or held,
2 the packet could not be read. The result always carries may_contact: false.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import release_list  # noqa: E402

SCHEMA = "versforms.press-packet.v1"
RESULT_SCHEMA = "versforms.press-readiness.v1"
DEFAULT_PACKET = ROOT / "release" / "press" / "press-packet.json"

# Author-copy slots from release-and-press.md section 5. Required ones block the packet.
REQUIRED_COPY = ("project_description", "bio", "contact_route")
OPTIONAL_COPY = ("press_note", "quote_or_interview_limits")
FEE_STATES = ("none", "required", "unknown")
PRIORITIES = ("high", "normal", "low", "hold")
SHA256 = re.compile(r"^[0-9a-f]{64}$")
COPY_LIMITS = {
    "project_description": 1200,
    "bio": 600,
    "contact_route": 300,
    "press_note": 1200,
    "quote_or_interview_limits": 600,
}
PLACEHOLDER = re.compile(r"(?:\[AUTHOR_[A-Z_]+\]|\b(?:TODO|TBD|PLACEHOLDER)\b)")


def template() -> dict:
    """An empty packet. Every author field is null; nothing here is copy."""
    return {
        "schema": SCHEMA,
        "is_template": True,
        "author_copy": {
            name: {"text": None, "author_source": None, "decided_at": None,
                   "ai_drafted": None, "max_chars": COPY_LIMITS[name]}
            for name in REQUIRED_COPY + OPTIONAL_COPY
        },
        "public_url": None,
        "release_receipts": [],
        "assets": [],
        "targets": [],
    }


def _iso_date(value) -> bool:
    if not isinstance(value, str):
        return False
    try:
        dt.date.fromisoformat(value[:10])
    except ValueError:
        return False
    return len(value) == 10 or value[10] in "T "


def _https(value) -> bool:
    if not isinstance(value, str):
        return False
    try:
        u = urlparse(value)
    except ValueError:  # a hand-edited URL such as https://[example.org: invalid, not a crash
        return False
    return u.scheme == "https" and bool(u.netloc)


def _text(value) -> bool:
    return isinstance(value, str) and value.strip() != ""


def check_copy(packet: dict) -> tuple[list[str], dict]:
    reasons, state = [], {}
    copy = packet.get("author_copy")
    copy = copy if isinstance(copy, dict) else {}
    for name in REQUIRED_COPY + OPTIONAL_COPY:
        slot = copy.get(name)
        slot = slot if isinstance(slot, dict) else {}
        for key in ("text", "author_source", "decided_at", "ai_drafted", "max_chars"):
            if key not in slot:
                reasons.append(f"author-copy-key-missing:{name}:{key}")
        if slot.get("max_chars") != COPY_LIMITS[name]:
            reasons.append(f"author-copy-limit-invalid:{name}")
        if not _text(slot.get("text")):
            state[name] = "missing"
            if name in REQUIRED_COPY:
                reasons.append(f"author-copy-missing:{name}")
        elif not _text(slot.get("author_source")) or not _iso_date(slot.get("decided_at")):
            # Text without a source and date cannot be told apart from text someone else wrote.
            state[name] = "unsourced"
            reasons.append(f"author-copy-unsourced:{name}")
        else:
            state[name] = "present"
            if len(slot["text"]) > COPY_LIMITS[name]:
                reasons.append(f"author-copy-too-long:{name}:{len(slot['text'])}>{COPY_LIMITS[name]}")
            if slot.get("ai_drafted") is not False:
                reasons.append(f"author-copy-ai-drafted-not-false:{name}")
    return reasons, state


ASSET_ACTIONS = {
    "path": "add its path",
    "duplicate-path": "keep one record for this file",
    "sha256": "set sha256 to the file's 64-character SHA-256",
    "approval": "add the approval record that clears it",
    "credit": "add its credit",
    "alt_text_author": "record who wrote the alt text in alt_text_author",
    "permitted_uses": "list at least one permitted use",
    "file-not-found": "put the file at this path under --assets-root, or correct the path",
    "sha256-mismatch": "restore the approved file, or have the new one approved and record its hash",
}


def check_assets(packet: dict, assets_root: Path | None) -> tuple[list[str], list[dict]]:
    reasons, rows = [], []
    assets = packet.get("assets")
    if not isinstance(assets, list) or not assets:
        return ["no-cleared-assets"], rows
    seen = set()
    for i, a in enumerate(assets):
        a = a if isinstance(a, dict) else {}
        label = a.get("path") if _text(a.get("path")) else f"#{i}"
        problems = []
        if not _text(a.get("path")):
            problems.append("path")
        elif a["path"] in seen:
            problems.append("duplicate-path")  # one record per file, so a target's rights fit has one answer
        else:
            seen.add(a["path"])
        if not SHA256.match(str(a.get("sha256") or "")):
            problems.append("sha256")
        for field in ("approval", "credit", "alt_text_author"):
            if not _text(a.get(field)):
                problems.append(field)
        if not isinstance(a.get("permitted_uses"), list) or not a.get("permitted_uses"):
            problems.append("permitted_uses")
        verified = None
        if assets_root is not None and "path" not in problems and "sha256" not in problems:
            f = (assets_root / a["path"]).resolve()
            if not f.is_relative_to(assets_root.resolve()) or not f.is_file():
                problems.append("file-not-found")
            else:
                verified = hashlib.sha256(f.read_bytes()).hexdigest() == a["sha256"]
                if not verified:
                    problems.append("sha256-mismatch")
        rows.append({"asset": label, "missing": problems, "hash_verified": verified})
        reasons += [f"asset-{p}:{label}" for p in problems]
    return reasons, rows


def check_rights_fit(t: dict, assets: list, copy_state: dict) -> list[str]:
    """The "Evidence and rights fit" criterion: the outlet's recorded asset and copy requirements, each
    matched to a packet asset whose permitted uses cover the requested use, or to present author copy.

    `requirements` = {"assets": [{"asset": <packet asset path>, "use": <use>}], "copy": [<copy slot>]}.
    Missing requirements hold the target: fit cannot be shown without them."""
    req = t.get("requirements")
    if not isinstance(req, dict):
        return ["requirements"]
    want_assets, want_copy = req.get("assets", []), req.get("copy", [])
    if not isinstance(want_assets, list) or not isinstance(want_copy, list) or not (want_assets or want_copy):
        return ["requirements"]
    paths = [a["path"] for a in assets if isinstance(a, dict) and _text(a.get("path"))]
    by_path = {a["path"]: a for a in assets if isinstance(a, dict) and _text(a.get("path"))}
    held = []
    for r in want_assets:
        if not isinstance(r, dict) or not _text(r.get("asset")) or not _text(r.get("use")):
            held.append("requirements")
            continue
        a = by_path.get(r["asset"])
        if paths.count(r["asset"]) > 1:
            held.append(f"asset-ambiguous:{r['asset']}")  # two records for one file: no single answer
        elif a is None:
            held.append(f"asset-not-in-packet:{r['asset']}")
        elif r["use"] not in (a.get("permitted_uses") if isinstance(a.get("permitted_uses"), list) else []):
            held.append(f"asset-use-not-permitted:{r['asset']}:{r['use']}")
    for name in want_copy:
        if not isinstance(name, str) or name not in copy_state:
            held.append("requirements")
        elif copy_state[name] != "present":
            held.append(f"copy-not-ready:{name}")
    return list(dict.fromkeys(held))


def check_target(t: dict, assets: list | None = None, copy_state: dict | None = None) -> list[str]:
    """Reasons a target is held, per the criteria table of release-and-press.md section 3."""
    held = []
    if not _text(t.get("outlet")):
        held.append("outlet")
    if not _text(t.get("beat")):
        held.append("beat")
    evidence = t.get("coverage_evidence")
    if not isinstance(evidence, list) or not evidence or not all(
            isinstance(e, dict) and _https(e.get("url")) and _iso_date(e.get("checked")) for e in evidence):
        held.append("coverage-evidence")
    route = t.get("route")
    if not (isinstance(route, dict) and _https(route.get("url")) and _iso_date(route.get("checked"))):
        held.append("official-route")
    fee = t.get("fee_status")
    if fee not in FEE_STATES:
        held.append("fee-status")
    elif fee != "none":
        held.append(f"fee-{fee}")
    if not _text(t.get("coverage_form")):
        held.append("coverage-form")
    priority = t.get("author_priority")
    if priority not in PRIORITIES:
        held.append("author-priority")
    elif priority == "hold":
        held.append("author-hold")
    held += check_rights_fit(t, assets or [], copy_state or {})
    return held


def check_targets(packet: dict, copy_state: dict | None = None) -> tuple[list[str], list[dict], list[dict]]:
    targets = packet.get("targets")
    if not isinstance(targets, list) or not targets:
        return ["no-targets"], [], []
    eligible, held = [], []
    for i, t in enumerate(targets):
        t = t if isinstance(t, dict) else {}
        name = t.get("outlet") if _text(t.get("outlet")) else f"#{i}"
        assets = packet.get("assets") if isinstance(packet.get("assets"), list) else []
        why = check_target(t, assets, copy_state)
        (held if why else eligible).append({"outlet": name, **({"held": why} if why else {})})
    reasons = [] if eligible else ["no-eligible-targets"]
    return reasons, eligible, held


def evaluate(packet, assets_root: Path | None = None, root: Path = ROOT) -> dict:
    reasons: list[str] = []
    if not isinstance(packet, dict) or packet.get("schema") != SCHEMA:
        reasons.append("unsupported-packet")
        packet = {}
    elif packet.get("is_template") is not False:
        reasons.append("unfilled-template")
    for key in ("schema", "is_template", "author_copy", "public_url", "release_receipts", "assets", "targets"):
        if key not in packet:
            reasons.append(f"required-key-missing:{key}")

    def find_placeholders(value, path="packet"):
        if isinstance(value, dict):
            for key, child in value.items():
                yield from find_placeholders(child, f"{path}.{key}")
        elif isinstance(value, list):
            for index, child in enumerate(value):
                yield from find_placeholders(child, f"{path}[{index}]")
        elif isinstance(value, str) and PLACEHOLDER.search(value):
            yield path
    reasons += [f"placeholder:{path}" for path in find_placeholders(packet)]
    copy_reasons, copy_state = check_copy(packet)
    reasons += copy_reasons
    if not _https(packet.get("public_url")):
        reasons.append("no-stable-public-url")
    receipts = packet.get("release_receipts")
    if not isinstance(receipts, list) or not any(_text(r) for r in receipts):
        reasons.append("no-cleared-release-receipt")
    asset_reasons, asset_rows = check_assets(packet, assets_root)
    reasons += asset_reasons
    target_reasons, eligible, held = check_targets(packet, copy_state)
    reasons += target_reasons
    posted = release_list.recorded(release_list.load(root))
    return {
        "schema": RESULT_SCHEMA,
        "complete_for_author_review": not reasons,
        "reasons": list(dict.fromkeys(reasons)),
        "problems": [problem_line(reason) for reason in dict.fromkeys(reasons)],
        "author_copy": copy_state,
        "assets": asset_rows,
        "eligible_targets": eligible,
        "held_targets": held,
        "facsimiles_posted": len(posted),
        "may_contact": False,
        "limit": "Completeness check only. Outreach, copy and target choice are the author's.",
    }


def problem_line(reason: str) -> str:
    """Turn one stable reason code into one actionable line, without proposing copy."""
    actions = {
        "unfilled-template": "set is_template to false after filling the packet",
        "no-stable-public-url": "set public_url to a complete https URL",
        "no-cleared-release-receipt": "add a cleared receipt path to release_receipts",
        "no-cleared-assets": "add at least one cleared asset record",
        "no-targets": "add at least one target record",
        "no-eligible-targets": "resolve the held fields for at least one target",
        "unsupported-packet": f"set schema to {SCHEMA}",
    }
    if reason.startswith("author-copy-missing:"):
        return f"fill {reason.split(':', 1)[1]}.text with the author's own words"
    if reason.startswith("author-copy-unsourced:"):
        return f"set {reason.split(':', 1)[1]}.author_source and decided_at"
    if reason.startswith("author-copy-too-long:"):
        return f"shorten {reason.split(':', 2)[1]}.text to its max_chars limit"
    if reason.startswith("author-copy-ai-drafted-not-false:"):
        return f"set {reason.split(':', 1)[1]}.ai_drafted to false only when the author wrote it"
    if reason.startswith("required-key-missing:"):
        return f"add required top-level key {reason.split(':', 1)[1]}"
    if reason.startswith("placeholder:"):
        return f"remove the placeholder at {reason.split(':', 1)[1]}"
    if reason.startswith("author-copy-key-missing:"):
        _, name, key = reason.split(":")
        return f"add required key {name}.{key}"
    if reason.startswith("author-copy-limit-invalid:"):
        name = reason.rsplit(":", 1)[1]
        return f"restore {name}.max_chars to {COPY_LIMITS[name]}"
    if reason.startswith("asset-"):
        kind, label = reason[len("asset-"):].split(":", 1)
        return f"asset {label}: {ASSET_ACTIONS[kind]}"
    return actions.get(reason, f"resolve {reason}")


def report_text(r: dict) -> str:
    lines = [f"press packet: {'complete for author review' if r['complete_for_author_review'] else 'incomplete'}",
             f"facsimiles posted: {r['facsimiles_posted']} (a fact, not a trigger)"]
    lines.append("author copy: " + ", ".join(f"{k} {v}" for k, v in r["author_copy"].items()))
    lines.append(f"targets: {len(r['eligible_targets'])} eligible, {len(r['held_targets'])} held")
    for t in r["held_targets"]:
        lines.append(f"  held {t['outlet']}: {', '.join(t['held'])}")
    for problem in r["problems"]:
        lines.append("problem: " + problem)
    lines.append("may contact: no")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--packet", type=Path, default=DEFAULT_PACKET)
    ap.add_argument("--assets-root", type=Path, help="directory holding the asset files, to verify their hashes")
    ap.add_argument("--json", nargs="?", const="-", metavar="OUT",
                    help="print JSON instead of text, or write JSON to OUT")
    ap.add_argument("--template", action="store_true", help="print an empty packet and exit")
    args = ap.parse_args(argv)
    if args.template:
        print(json.dumps(template(), indent=2))
        return 0
    try:
        packet = json.loads(args.packet.read_text())
    except (OSError, ValueError) as e:
        print(f"press_readiness: cannot read {args.packet.name}: {e.__class__.__name__}", file=sys.stderr)
        return 2
    result = evaluate(packet, args.assets_root)
    rendered = json.dumps(result, indent=2) + "\n"
    if args.json == "-":
        print(rendered, end="")
    else:
        print(report_text(result))
        if args.json:
            Path(args.json).write_text(rendered)
    return 0 if result["complete_for_author_review"] else 3


if __name__ == "__main__":
    raise SystemExit(main())
