#!/usr/bin/env python3
"""Keep the suites workflow's required Python packages synchronized (#584).

``requirements.txt`` is the source of truth.  Dependencies below its documented
optional-runtime marker are intentionally omitted from CI workflow setup.

    python3 tools/sync_workflow_requirements.py          # check for drift
    python3 tools/sync_workflow_requirements.py --write  # update suites.yml
"""
import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REQUIREMENTS = ROOT / "requirements.txt"
WORKFLOW = ROOT / ".github" / "workflows" / "suites.yml"
ENV_LINE = re.compile(r'^(  PIP_PACKAGES: )["\'].*["\']$', re.MULTILINE)


def ci_requirements(text: str) -> list[str]:
    """Return requirements used by CI; the documented optional block is excluded."""
    required = []
    for line in text.splitlines():
        if "Optional at runtime" in line:
            break
        value = line.split("#", 1)[0].strip()
        if value:
            required.append(value)
    return required


def synchronized(workflow: str, requirements: str) -> str:
    packages = " ".join(ci_requirements(requirements))
    replacement = rf'\1"{packages}"'
    updated, count = ENV_LINE.subn(replacement, workflow)
    if count != 1:
        raise ValueError(f"expected one PIP_PACKAGES environment line, found {count}")
    return updated


def drift_report(workflow: str, requirements: str) -> list[str]:
    """One line per package whose pin differs between suites.yml and requirements.txt (#786)."""
    match = ENV_LINE.search(workflow)
    actual = {}
    if match:
        value = match.group(0).split(":", 1)[1].strip().strip("\"'")
        for item in value.split():
            actual[re.split(r"[<>=!~]", item, maxsplit=1)[0].lower()] = item
    wanted = {re.split(r"[<>=!~]", item, maxsplit=1)[0].lower(): item for item in ci_requirements(requirements)}
    lines = []
    for name in sorted(set(actual) | set(wanted)):
        if actual.get(name) != wanted.get(name):
            lines.append(f"  {name}: requirements.txt has {wanted.get(name, '(absent)')}, suites.yml has {actual.get(name, '(absent)')}")
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="rewrite suites.yml from requirements.txt")
    args = parser.parse_args(argv)
    current = WORKFLOW.read_text(encoding="utf-8")
    expected = synchronized(current, REQUIREMENTS.read_text(encoding="utf-8"))
    if current == expected:
        print("workflow requirements: OK")
        return 0
    if args.write:
        WORKFLOW.write_text(expected, encoding="utf-8")
        print(f"updated {WORKFLOW.relative_to(ROOT)}")
        return 0
    print("suites.yml PIP_PACKAGES differs from requirements.txt")
    for line in drift_report(current, REQUIREMENTS.read_text(encoding="utf-8")):
        print(line)
    print("fix: python3 tools/sync_workflow_requirements.py --write")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
