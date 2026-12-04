"""Workflow dependencies and runners cannot drift silently (#524)."""
import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"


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


def workflow_errors(files: dict[str, str], requirements: str) -> list[str]:
    errors = []
    playwright_versions: dict[str, set[str]] = {}
    parsed = {}
    for name, text in files.items():
        parsed[name] = yaml.load(text, Loader=yaml.BaseLoader) or {}
        for line_number, line in enumerate(text.splitlines(), 1):
            match = re.search(r"\buses:\s*([^\s#]+)", line)
            if match and not match.group(1).startswith("./"):
                action = match.group(1)
                ref = action.rsplit("@", 1)[1] if "@" in action else ""
                if not (re.fullmatch(r"[0-9a-fA-F]{40}", ref) or re.fullmatch(r"v\d+(?:[.][\w.-]+)*", ref)):
                    errors.append(f"{name}:{line_number}: action is not pinned to a version tag or SHA: {action}")
            runner = re.search(r"\bruns-on:\s*([^\s#]+)", line)
            if runner and runner.group(1).endswith("-latest"):
                errors.append(f"{name}:{line_number}: moving runner is forbidden: {runner.group(1)}")
        versions = set(re.findall(r"\bnpx\s+(?:--yes\s+)?playwright@([^\s]+)", text))
        if versions:
            playwright_versions[name] = versions

    all_playwright = {version for versions in playwright_versions.values() for version in versions}
    if len(all_playwright) > 1 or any(len(versions) > 1 for versions in playwright_versions.values()):
        detail = ", ".join(f"{name}={','.join(sorted(versions))}" for name, versions in sorted(playwright_versions.items()))
        errors.append(f"Playwright npx versions differ between workflows: {detail}")

    suites = parsed.get("suites.yml", {})
    actual = suites.get("env", {}).get("PIP_PACKAGES", "").split()
    expected = ci_requirements(requirements)
    if actual != expected:
        errors.append(f"suites.yml PIP_PACKAGES differs from requirements.txt: {actual!r} != {expected!r}")
    return errors


class WorkflowPins(unittest.TestCase):
    def fixture(self, *, action="actions/checkout@v4", runner="ubuntu-24.04", playwright="1.57.0", packages="A>=1 B>=2"):
        suites = f"env:\n  PIP_PACKAGES: '{packages}'\njobs:\n  test:\n    runs-on: {runner}\n    steps:\n      - uses: {action}\n      - run: npx --yes playwright@{playwright} install chromium\n"
        return {"suites.yml": suites, "other.yml": "jobs:\n  test:\n    runs-on: ubuntu-24.04\n    steps:\n      - run: npx playwright@1.57.0 install chromium\n"}

    def test_repository_workflows_are_pinned_and_synchronized(self):
        files = {path.name: path.read_text(encoding="utf-8") for path in sorted(WORKFLOWS.glob("*.yml"))}
        errors = workflow_errors(files, (ROOT / "requirements.txt").read_text(encoding="utf-8"))
        self.assertEqual(errors, [], "\n".join(errors))

    def test_fixture_rejects_unversioned_action(self):
        errors = workflow_errors(self.fixture(action="actions/checkout"), "A>=1\nB>=2\n")
        self.assertTrue(any("action is not pinned" in error for error in errors), errors)

    def test_fixture_rejects_latest_runner(self):
        errors = workflow_errors(self.fixture(runner="ubuntu-latest"), "A>=1\nB>=2\n")
        self.assertTrue(any("moving runner" in error for error in errors), errors)

    def test_fixture_rejects_playwright_version_drift(self):
        errors = workflow_errors(self.fixture(playwright="1.56.0"), "A>=1\nB>=2\n")
        self.assertTrue(any("Playwright npx versions differ" in error for error in errors), errors)

    def test_fixture_rejects_pip_package_drift(self):
        errors = workflow_errors(self.fixture(packages="A>=1"), "A>=1\nB>=2\n")
        self.assertTrue(any("PIP_PACKAGES differs" in error for error in errors), errors)

    def test_optional_requirements_are_not_ci_relevant(self):
        text = "A>=1\n# Optional at runtime -- large dependency\nB>=2\n"
        self.assertEqual(ci_requirements(text), ["A>=1"])


if __name__ == "__main__":
    unittest.main()
