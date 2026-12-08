#!/usr/bin/env python3
"""Check documentation's external HTTPS sources on a polite schedule (JHW #523).

    python3 tools/external_links.py [--json-out FILE] [--cache FILE] [--max-age HOURS]

Collects unique HTTPS URLs from README.md and docs/**/*.md, excluding entries in
docs/external-links-ignore.json (exact `url` or `prefix`, each with a reason and a class). Requests are limited to one per host per second. A HEAD request
is tried first and a GET is used when HEAD does not establish success. Results are cached for 24
hours by default. Output groups failures by the files that cite them and never includes page bodies.

Exit codes: 0 all checked links pass; 1 an HTTP error, timeout or permanent redirect; 2 bad input (an unreadable allowlist).
"""
from __future__ import annotations

import argparse
import http.client
import json
import re
import socket
import threading
import time
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
URL_RE = re.compile(r'https://[^\s<>"\'`]+')
TRAILING = ".,;:!?]}"


class HostLimiter:
    def __init__(self, delay: float) -> None:
        self.delay = delay
        self.last_request: dict[str, float] = {}
        self.lock = threading.Lock()

    def wait(self, url: str) -> None:
        host = urlsplit(url).netloc.lower()
        with self.lock:
            wait = self.delay - (time.monotonic() - self.last_request.get(host, 0))
            if wait > 0:
                time.sleep(wait)
            self.last_request[host] = time.monotonic()


class LimitedHTTPHandler(urllib.request.HTTPHandler):
    def __init__(self, limiter: HostLimiter) -> None:
        super().__init__()
        self.limiter = limiter

    def http_open(self, req):  # noqa: ANN001
        self.limiter.wait(req.full_url)
        return super().http_open(req)


class LimitedHTTPSHandler(urllib.request.HTTPSHandler):
    def __init__(self, limiter: HostLimiter) -> None:
        super().__init__()
        self.limiter = limiter

    def https_open(self, req):  # noqa: ANN001
        self.limiter.wait(req.full_url)
        return super().https_open(req)


class RedirectRecorder(urllib.request.HTTPRedirectHandler):
    def __init__(self) -> None:
        super().__init__()
        self.permanent: list[tuple[int, str]] = []

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        if code in (301, 308):
            self.permanent.append((code, newurl))
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def collect(root: Path) -> dict[str, list[str]]:
    by_url: dict[str, list[str]] = defaultdict(list)
    paths = [root / "README.md", *sorted((root / "docs").glob("**/*.md"))]
    for path in paths:
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        for match in URL_RE.findall(path.read_text(encoding="utf-8")):
            url = match.rstrip(TRAILING)
            while url.endswith(")") and url.count(")") > url.count("("):
                url = url[:-1]
            if relative not in by_url[url]:
                by_url[url].append(relative)
    return dict(sorted(by_url.items()))


CLASSES = ("auth_gated", "bot_walled", "unregistered_or_prelaunch", "other")


def load_ignore(path: Path) -> list[dict]:
    """Return allowlist entries. Each has a non-empty reason and exactly one of `url` (exact match)
    or `prefix` (the URL starts with it), and optionally a `class` from CLASSES (default "other")."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read allowlist {path}: {exc}") from exc
    bad = ValueError("allowlist must be a list of objects with one of url/prefix, a non-empty reason "
                     f"and an optional class in {CLASSES}")
    if not isinstance(data, list):
        raise bad
    for x in data:
        if not isinstance(x, dict) or not isinstance(x.get("reason"), str) or not x["reason"].strip():
            raise bad
        keys = [k for k in ("url", "prefix") if k in x]
        if len(keys) != 1 or not isinstance(x[keys[0]], str) or not x[keys[0]]:
            raise bad
        if x.get("class", "other") not in CLASSES:
            raise bad
    return [{"match": "url" if "url" in x else "prefix", "value": x.get("url") or x["prefix"],
             "class": x.get("class", "other"), "reason": x["reason"]} for x in data]


def classify(url: str, entries: list[dict]) -> dict | None:
    for entry in entries:
        if url == entry["value"] if entry["match"] == "url" else url.startswith(entry["value"]):
            return entry
    return None


def with_redirect(result: dict, redirects: RedirectRecorder) -> dict:
    """Keep a recorded 301/308 on a failed result so the failure still names the moved source."""
    if redirects.permanent:
        code, destination = redirects.permanent[0]
        result.update({"permanent_redirect_status": code, "permanent_redirect_destination": destination})
    return result


def request_once(url: str, method: str, timeout: float, limiter: HostLimiter | None = None) -> dict:
    redirects = RedirectRecorder()
    limiter = limiter or HostLimiter(0)
    opener = urllib.request.build_opener(
        redirects, LimitedHTTPHandler(limiter), LimitedHTTPSHandler(limiter))
    request = urllib.request.Request(url, method=method, headers={
        "User-Agent": "versforms-doc-link-check/1.0 (+https://github.com/4444J99/journal-handwritten-web)",
        "Accept": "text/html,application/xhtml+xml,*/*;q=0.1",
    })
    try:
        with opener.open(request, timeout=timeout) as response:
            status = response.status
            final = response.geturl()
        if redirects.permanent:
            code, destination = redirects.permanent[0]
            return {"ok": False, "kind": "permanent_redirect", "status": code,
                    "destination": destination, "final_url": final}
        return {"ok": status < 400, "kind": "ok" if status < 400 else "http", "status": status}
    except urllib.error.HTTPError as exc:
        status = exc.code
        exc.close()
        return with_redirect({"ok": False, "kind": "http", "status": status}, redirects)
    except (OSError, http.client.HTTPException) as exc:  # URLError, ConnectionError, ssl.SSLError, timeouts
        reason = getattr(exc, "reason", exc)
        kind = "timeout" if isinstance(reason, (TimeoutError, socket.timeout)) or "timed out" in str(reason).lower() else "network"
        return with_redirect({"ok": False, "kind": kind, "error": type(reason).__name__}, redirects)


def check_url(url: str, timeout: float, request_delay: float = 1.0,
              limiter: HostLimiter | None = None) -> dict:
    limiter = limiter or HostLimiter(request_delay)
    head = request_once(url, "HEAD", timeout, limiter)
    if head["ok"] or head["kind"] == "permanent_redirect":
        return head
    result = request_once(url, "GET", timeout, limiter)
    if "permanent_redirect_status" not in result and "permanent_redirect_status" in head:
        for key in ("permanent_redirect_status", "permanent_redirect_destination"):
            result[key] = head[key]
    return result


def run(root: Path, cache_path: Path, max_age_hours: float, timeout: float,
        delay: float = 1.0, now: float | None = None) -> dict:
    now = time.time() if now is None else now
    citations = collect(root)
    entries = load_ignore(root / "docs" / "external-links-ignore.json")
    ignored_by_class: dict[str, int] = defaultdict(int)
    try:
        cache = json.loads(cache_path.read_text(encoding="utf-8"))
        if not isinstance(cache, dict):
            cache = {}
    except (OSError, json.JSONDecodeError):
        cache = {}
    results: dict[str, dict] = {}
    limiter = HostLimiter(delay)
    cache_hits = 0
    for url in citations:
        entry = classify(url, entries)
        if entry:
            ignored_by_class[entry["class"]] += 1
            continue
        saved = cache.get(url, {})
        if (isinstance(saved, dict) and isinstance(saved.get("result"), dict)
                and now - saved.get("checked_at", 0) < max_age_hours * 3600):
            results[url] = saved["result"]
            cache_hits += 1
            continue
        results[url] = check_url(url, timeout, delay, limiter)
        cache[url] = {"checked_at": now, "result": results[url]}
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(cache, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    failures_by_file: dict[str, list[dict]] = defaultdict(list)
    for url, result in results.items():
        if result["ok"]:
            continue
        item = {"url": url, **result}
        for filename in citations[url]:
            failures_by_file[filename].append(item)
    return {"checked": len(results), "ignored": sum(ignored_by_class.values()),
            "ignored_by_class": dict(sorted(ignored_by_class.items())), "cache_hits": cache_hits,
            "failures": sum(not result["ok"] for result in results.values()),
            "files": dict(sorted(failures_by_file.items()))}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--max-age", type=float, default=24.0, metavar="HOURS")
    parser.add_argument("--timeout", type=float, default=10.0, metavar="SECONDS")
    parser.add_argument("--delay", type=float, default=1.0, help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        report = run(args.root, args.cache or args.root / ".cache" / "external-links.json",
                     args.max_age, args.timeout, args.delay)
    except ValueError as exc:
        parser.error(str(exc))
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.json_out:
        args.json_out.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 1 if report["failures"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
