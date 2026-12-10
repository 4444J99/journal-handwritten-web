"""Workflow dependencies and runners cannot drift silently (#524)."""
import re
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"
sys.path.insert(0, str(ROOT / "tools"))
from sync_workflow_requirements import ci_requirements, drift_report, synchronized  # noqa: E402


def workflow_errors(files: dict[str, str], requirements: str) -> list[str]:
    def check_use(name: str, location: str, use: str) -> None:
        if use.startswith("./"):
            return
        if use.startswith("docker://"):
            image = use[len("docker://"):]
            tagged = re.fullmatch(r"[^@\s]+@sha256:[0-9a-fA-F]{64}", image) or re.fullmatch(
                r"(?:[^/:@\s]+(?::\d+)?/)*[^/:@\s]+:[\w][\w.-]*", image
            )
            if "@" not in image and image.rsplit(":", 1)[-1].lower().endswith("latest"):
                tagged = None
            if not tagged:
                errors.append(f"{name}: {location} is not pinned to a tag or digest: {use}")
            return
        ref = use.rsplit("@", 1)[1] if "@" in use else ""
        pinned = re.fullmatch(r"[0-9a-fA-F]{40}", ref) or re.fullmatch(r"v\d+(?:[.][\w.-]+)*", ref)
        if not pinned:
            errors.append(f"{name}: {location} is not pinned to a version tag or SHA: {use}")

    def matrix_runner_values(job: dict, runner: str) -> list[str]:
        match = re.fullmatch(r"\$\{\{\s*matrix\.([\w-]+(?:\.[\w-]+)*)\s*}}", runner)
        if not match:
            return []
        path = match.group(1).split(".")
        matrix = job.get("strategy", {}).get("matrix", {})
        if not isinstance(matrix, dict):
            return []

        def walk(value, keys):
            if not keys and isinstance(value, str):
                return [value]
            if isinstance(value, list):
                return [found for item in value for found in walk(item, keys)]
            if isinstance(value, dict) and keys[0] in value:
                return walk(value[keys[0]], keys[1:])
            return []

        include = matrix.get("include", [])
        entries = include if isinstance(include, list) else []
        return [*walk(matrix.get(path[0], []), path[1:]), *(v for e in entries for v in walk(e.get(path[0]) if isinstance(e, dict) else None, path[1:]))]

    def job_runner_values(job: dict) -> list[str]:
        runners = job.get("runs-on", [])
        if isinstance(runners, dict):
            runners = runners.get("labels", [])
        if isinstance(runners, str):
            runners = [runners]
        return runners

    errors = []
    playwright_versions: dict[str, set[str]] = {}
    parsed = {}
    for name, text in files.items():
        parsed[name] = yaml.load(text, Loader=yaml.BaseLoader) or {}
        for job_name, job in parsed[name].get("jobs", {}).items():
            reusable_workflow = job.get("uses")
            if reusable_workflow:
                check_use(name, f"job {job_name} reusable workflow", reusable_workflow)
            for runner in job_runner_values(job):
                resolved_runners = matrix_runner_values(job, runner) or [runner]
                for resolved_runner in resolved_runners:
                    if resolved_runner.endswith("-latest"):
                        errors.append(
                            f"{name}: job {job_name} uses forbidden moving runner: {resolved_runner}"
                        )
            for step_number, step in enumerate(job.get("steps", []), 1):
                action = step.get("uses")
                if action:
                    check_use(name, f"job {job_name} step {step_number} action", action)
        versions = set(re.findall(r"(?<![\w@/.-])playwright@([\w.-]+)", text))
        if versions:
            playwright_versions[name] = versions

    all_playwright = {version for versions in playwright_versions.values() for version in versions}
    if len(all_playwright) > 1 or any(len(versions) > 1 for versions in playwright_versions.values()):
        detail = ", ".join(f"{name}={','.join(sorted(versions))}" for name, versions in sorted(playwright_versions.items()))
        errors.append(f"Playwright versions differ between workflows: {detail}")

    suites = parsed.get("suites.yml", {})
    actual = suites.get("env", {}).get("PIP_PACKAGES", "").split()
    expected = ci_requirements(requirements)
    if actual != expected:
        errors.append(
            "suites.yml PIP_PACKAGES differs from requirements.txt: "
            f"{actual!r} != {expected!r}; changed: {'; '.join(x.strip() for x in drift_report(files.get('suites.yml', ''), requirements))}; fix: python3 tools/sync_workflow_requirements.py --write"
        )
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

    def test_fixture_rejects_unversioned_reusable_workflow(self):
        files = self.fixture()
        files["other.yml"] += "  reuse:\n    uses: org/repo/.github/workflows/test.yml@main\n"
        errors = workflow_errors(files, "A>=1\nB>=2\n")
        self.assertTrue(any("reusable workflow is not pinned" in error for error in errors), errors)

    def test_fixture_rejects_latest_runner(self):
        errors = workflow_errors(self.fixture(runner="ubuntu-latest"), "A>=1\nB>=2\n")
        self.assertTrue(any("moving runner" in error for error in errors), errors)

    def test_fixture_rejects_quoted_or_list_latest_runner(self):
        for runner in ('"ubuntu-latest"', "'ubuntu-latest'", "[ubuntu-latest]"):
            with self.subTest(runner=runner):
                errors = workflow_errors(self.fixture(runner=runner), "A>=1\nB>=2\n")
                self.assertTrue(any("moving runner" in error for error in errors), errors)

    def test_fixture_rejects_latest_runner_selected_by_matrix(self):
        files = self.fixture(runner="${{ matrix.os }}")
        files["suites.yml"] = files["suites.yml"].replace(
            "    runs-on: ${{ matrix.os }}\n",
            "    strategy:\n      matrix:\n        os: [ubuntu-24.04, ubuntu-latest]\n"
            "    runs-on: ${{ matrix.os }}\n",
        )
        errors = workflow_errors(files, "A>=1\nB>=2\n")
        self.assertTrue(any("moving runner: ubuntu-latest" in error for error in errors), errors)

    def test_fixture_rejects_latest_runner_in_group_labels_mapping(self):
        errors = workflow_errors(
            self.fixture(runner="{group: hosted, labels: ubuntu-latest}"),
            "A>=1\nB>=2\n",
        )
        self.assertTrue(any("moving runner: ubuntu-latest" in error for error in errors), errors)

    def test_fixture_resolves_nested_matrix_runner(self):
        for os_name, rejected in (("ubuntu-latest", True), ("ubuntu-24.04", False)):
            with self.subTest(os=os_name):
                files = self.fixture(runner="${{ matrix.target.os }}")
                files["suites.yml"] = files["suites.yml"].replace(
                    "    runs-on: ${{ matrix.target.os }}\n",
                    f"    strategy:\n      matrix:\n        target:\n          - os: {os_name}\n"
                    "    runs-on: ${{ matrix.target.os }}\n",
                )
                errors = workflow_errors(files, "A>=1\nB>=2\n")
                self.assertEqual(any("moving runner" in error for error in errors), rejected, errors)

    def test_fixture_docker_action_references(self):
        cases = (
            ("docker://alpine:3.8", False),
            ("docker://alpine", True),
            ("docker://alpine:latest", True),
            ("docker://ghcr.io/x/y:latest", True),
            ("docker://ghcr.io/x/y:edge-latest", True),
        )
        for action, rejected in cases:
            with self.subTest(action=action):
                errors = workflow_errors(self.fixture(action=action), "A>=1\nB>=2\n")
                self.assertEqual(any("not pinned" in error for error in errors), rejected, errors)

    def test_fixture_ignores_scoped_playwright_packages(self):
        files = self.fixture()
        files["suites.yml"] += "      - run: npm install --no-save @axe-core/playwright@4.10.0\n"
        errors = workflow_errors(files, "A>=1\nB>=2\n")
        self.assertFalse(any("Playwright versions differ" in error for error in errors), errors)

    def test_fixture_rejects_playwright_version_drift(self):
        errors = workflow_errors(self.fixture(playwright="1.56.0"), "A>=1\nB>=2\n")
        self.assertTrue(any("Playwright versions differ" in error for error in errors), errors)

    def test_fixture_rejects_npm_package_playwright_drift(self):
        files = self.fixture()
        files["suites.yml"] += "      - run: npm install --no-save playwright@1.58.0\n"
        errors = workflow_errors(files, "A>=1\nB>=2\n")
        self.assertTrue(any("Playwright versions differ" in error for error in errors), errors)

    def test_fixture_accepts_quoted_pinned_action(self):
        for action in ("'actions/checkout@v4'", '"actions/checkout@v4"'):
            with self.subTest(action=action):
                errors = workflow_errors(self.fixture(action=action), "A>=1\nB>=2\n")
                self.assertFalse(any("action is not pinned" in error for error in errors), errors)

    def test_fixture_rejects_pip_package_drift(self):
        errors = workflow_errors(self.fixture(packages="A>=1"), "A>=1\nB>=2\n")
        self.assertTrue(any("PIP_PACKAGES differs" in error for error in errors), errors)
        self.assertTrue(any("python3 tools/sync_workflow_requirements.py --write" in error for error in errors), errors)

    def test_drift_names_the_bumped_pin_and_the_fix(self):
        workflow = self.fixture(packages="A>=1 B>=2")["suites.yml"]
        report = drift_report(workflow, "A>=1\nB>=3\n")
        self.assertEqual(report, ["  b: requirements.txt has B>=3, suites.yml has B>=2"])
        errors = workflow_errors({"suites.yml": workflow}, "A>=1\nB>=3\n")
        self.assertTrue(any("B>=3" in e and "sync_workflow_requirements.py --write" in e for e in errors), errors)

    def test_drift_report_tolerates_a_trailing_comment(self):
        workflow = "env:\n  PIP_PACKAGES: 'A>=1 B>=2'  # CI packages\n"
        self.assertEqual(drift_report(workflow, "A>=1\nB>=3\n"), ["  b: requirements.txt has B>=3, suites.yml has B>=2"])

    def test_workflow_requirement_synchronizer_fixes_drift(self):
        workflow = self.fixture(packages="old>=1")["suites.yml"]
        updated = synchronized(workflow, "A>=1\nB>=2\n")
        self.assertIn('PIP_PACKAGES: "A>=1 B>=2"', updated)
        self.assertEqual(workflow_errors({"suites.yml": updated}, "A>=1\nB>=2\n"), [])

    def test_optional_requirements_are_not_ci_relevant(self):
        text = "A>=1\n# Optional at runtime -- large dependency\nB>=2\n"
        self.assertEqual(ci_requirements(text), ["A>=1"])


if __name__ == "__main__":
    unittest.main()
