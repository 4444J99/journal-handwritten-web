"""dependency_audit and dependency_audit_issue: advisory, clean, unreachable, drift, issue plan; all offline (issue #757)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import dependency_audit as da  # noqa: E402
import dependency_audit_issue as di  # noqa: E402


def tree(td, req="Pillow>=11\nfonttools>=4.69.1\n", build="Pillow==13.0.0\n", wf=None):
    root = Path(td)
    (root / "studio-cf").mkdir()
    (root / ".github/workflows").mkdir(parents=True)
    (root / "requirements.txt").write_text(req)
    (root / "studio-cf/requirements-build.txt").write_text(build)
    for name, text in (wf or {"a.yml": 'python-version: "3.12"\nnode-version: "22"\n'}).items():
        (root / ".github/workflows" / name).write_text(text)
    return root


def osv(root, hits):
    """Write a recorded OSV answer: hits maps 'name version' to advisory ids."""
    pkgs, _ = da.collect(root)
    path = Path(root) / "osv.json"
    path.write_text(json.dumps({"results": [
        {"vulns": [{"id": i} for i in hits.get(f"{n} {v}", [])]} if hits.get(f"{n} {v}") else {}
        for _e, n, v, _h, _s in pkgs]}))
    return path


class AuditTests(unittest.TestCase):
    def test_advisory_found(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td)
            rep = da.audit(root, osv(root, {"pillow 13.0.0": ["GHSA-test-0001"]}))
            self.assertEqual(2, rep["exit"])
            self.assertTrue(any("pillow 13.0.0" in f and "GHSA-test-0001" in f for f in rep["findings"]))

    def test_none_found(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td)
            rep = da.audit(root, osv(root, {}))
            self.assertEqual((0, []), (rep["exit"], rep["findings"]))

    def test_unreachable_is_cannot_assess_never_green(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td)
            rep = da.audit(root, Path(td) / "missing.json")
            self.assertEqual(3, rep["exit"])
            self.assertTrue(rep["cannot_assess"])
            bad = Path(td) / "bad.json"
            bad.write_text('{"results": []}')
            self.assertEqual(3, da.audit(root, bad)["exit"])

    def test_runtime_drift(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td, wf={"a.yml": 'python-version: "3.12"\nnode-version: "22"\n',
                                "b.yml": 'python-version: "3.11"\nnode-version: "22"\n'})
            rep = da.audit(root, osv(root, {}))
            self.assertEqual(2, rep["exit"])
            self.assertTrue(any("disagree on the python version" in f for f in rep["findings"]))
            self.assertFalse(any("node" in f for f in rep["findings"]))

    def test_pin_drift(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td, req="Pillow>=14\n", build="Pillow==13.0.0\n")
            rep = da.audit(root, osv(root, {}))
            self.assertTrue(any("pillow: studio-cf/requirements-build.txt pins 13.0.0" in f for f in rep["findings"]))

    def test_compound_specifier_keeps_upper_bound(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td, req="Pillow>=11,<13\n", build="Pillow==13.0.0\n")
            self.assertTrue(any("requires <13" in f for f in da.drift(root)))
        with tempfile.TemporaryDirectory() as td:
            ok = tree(td, req="Pillow>=11,<14\n", build="Pillow==13.0.0\n")
            self.assertEqual([], da.drift(ok))

    def test_compatible_release_keeps_precision(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td, req="Pillow~=13.0.0\n", build="Pillow==13.1.0\n")
            self.assertTrue(any("requires ~=13.0.0" in f for f in da.drift(root)))
        self.assertEqual("13.0", da.lowest([("~=", "13.0")])[0])
        self.assertTrue(da.allows("~=", "13.0", "13.4"))

    def test_lowest_satisfies_every_clause(self):
        self.assertEqual(("12", ">="), da.lowest([(">=", "11"), (">=", "12")]))
        self.assertEqual(("12", ">="), da.lowest([(">=", "12"), (">=", "11")]))
        self.assertEqual((None, "unsatisfiable"), da.lowest([(">=", "12"), ("<", "11")]))
        with tempfile.TemporaryDirectory() as td:
            root = tree(td, req="Pillow>=12,<11\n")
            self.assertEqual(3, da.audit(root, osv(root, {}))["exit"])

    def test_wildcard_exclusion(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td, req="Pillow>=12,!=13.*\n", build="Pillow==13.1.0\n")
            self.assertTrue(any("requires !=13.*" in f for f in da.drift(root)))
        self.assertTrue(da.allows("==", "13.*", "13.4"))
        self.assertFalse(da.allows("==", "13.*", "14.0"))

    def test_unversioned_or_open_requirement_is_cannot_assess(self):
        for req in ("Pillow>11\n", "Pillow<13\n", "Pillow\n"):
            with tempfile.TemporaryDirectory() as td:
                root = tree(td, req=req, build="")
                rep = da.audit(root, osv(root, {}))
                self.assertEqual(3, rep["exit"], req)
                self.assertIn("pillow", rep["cannot_assess"])

    def test_prerelease_forms_are_cannot_assess(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td, req="Pillow>=13.0.0\n", build="Pillow==13.0.0rc1\n")
            rep = da.audit(root, osv(root, {}))
            self.assertEqual(3, rep["exit"])
            self.assertIn("no checkable version", rep["cannot_assess"])
        with tempfile.TemporaryDirectory() as td:
            root = tree(td, req="Pillow>=13.0rc2\n", build="")
            self.assertEqual(3, da.audit(root, osv(root, {}))["exit"])

    def test_unparseable_npm_range_is_cannot_assess(self):
        for spec in ("1.0.0 || 1.1.0", "<2.0.0", ">=1.0.0 <2.0.0"):
            with tempfile.TemporaryDirectory() as td:
                root = tree(td)
                (root / "studio-cf/package.json").write_text(json.dumps({"dependencies": {"left-pad": spec}}))
                rep = da.audit(root, osv(root, {}))
                self.assertEqual(3, rep["exit"], spec)
                self.assertIn("left-pad", rep["cannot_assess"])

    def test_strict_npm_lower_bound_is_cannot_assess(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td)
            (root / "studio-cf/package.json").write_text(json.dumps({"dependencies": {"a": ">1.0.0", "b": "^2.1.0"}}))
            pkgs, notes = da.collect(root)
            self.assertIn(("npm", "b", "2.1.0", "lowest allowed", "studio-cf/package.json"), pkgs)
            self.assertFalse(any(p[1] == "a" for p in pkgs))
            self.assertTrue(any("a" in n and "no checkable version" in n for n in notes))

    def test_lockfile_version_1_is_cannot_assess(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td)
            (root / "studio-cf/package-lock.json").write_text(json.dumps(
                {"lockfileVersion": 1, "dependencies": {"left-pad": {"version": "1.0.0"}}}))
            rep = da.audit(root, osv(root, {}))
            self.assertEqual(3, rep["exit"])
            self.assertIn("lockfile layout not supported", rep["cannot_assess"])

    def test_partially_parsed_requirement_is_cannot_assess(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td, req="Pillow==13.0_rc1\n", build="")
            rep = da.audit(root, osv(root, {}))
            self.assertEqual(3, rep["exit"])
            self.assertIn("no checkable version", rep["cannot_assess"])
        self.assertEqual({"pillow": [(">=", "11"), ("<", "13")]}, da.parse_requirements("Pillow>=11, <13  # c\n"))

    def test_repeated_requirement_lines_accumulate(self):
        self.assertEqual({"pillow": [("<", "13"), (">=", "11")]}, da.parse_requirements("Pillow<13\nPillow>=11\n"))
        with tempfile.TemporaryDirectory() as td:
            root = tree(td, req="Pillow<13\nPillow>=11\n", build="Pillow==13.0.0\n")
            self.assertTrue(any("requires <13" in f for f in da.drift(root)))

    def test_npm_alias_uses_registry_name_and_optional_dependencies_are_read(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td)
            (root / "studio-cf/package-lock.json").write_text(json.dumps({"lockfileVersion": 3, "packages": {
                "node_modules/lodash-alias": {"name": "lodash", "version": "4.17.20"}}}))
            pkgs, _ = da.collect(root)
            self.assertIn(("npm", "lodash", "4.17.20", "locked", "studio-cf/package-lock.json"), pkgs)
        with tempfile.TemporaryDirectory() as td:
            root = tree(td)
            (root / "studio-cf/package.json").write_text(json.dumps({"optionalDependencies": {"left-pad": "1.0.0"}}))
            pkgs, _ = da.collect(root)
            self.assertIn(("npm", "left-pad", "1.0.0", "lowest allowed", "studio-cf/package.json"), pkgs)

    def test_requirement_includes_are_cannot_assess(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td, req="-r extra.txt\nPillow>=11\n", build="")
            rep = da.audit(root, osv(root, {}))
            self.assertEqual(3, rep["exit"])
            self.assertIn("-r extra.txt", rep["cannot_assess"])

    def test_workspace_lock_paths_and_optional_override(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td)
            (root / "studio-cf/package-lock.json").write_text(json.dumps({"lockfileVersion": 3, "packages": {
                "packages/app/node_modules/audit-demo": {"version": "2.0.1"},
                "node_modules/app": {"resolved": "packages/app", "link": True}}}))
            pkgs, _ = da.collect(root)
            self.assertIn(("npm", "audit-demo", "2.0.1", "locked", "studio-cf/package-lock.json"), pkgs)
            self.assertFalse(any(p[1] == "app" for p in pkgs))
        with tempfile.TemporaryDirectory() as td:
            root = tree(td)
            (root / "studio-cf/package.json").write_text(json.dumps({
                "dependencies": {"lodash": "4.17.20"}, "optionalDependencies": {"lodash": "4.17.21"}}))
            pkgs, _ = da.collect(root)
            self.assertEqual([("npm", "lodash", "4.17.21")], [p[:3] for p in pkgs if p[0] == "npm"])

    def test_manifest_covered_by_ancestor_lockfile_is_skipped(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td)
            (root / "studio-cf/packages/app").mkdir(parents=True)
            (root / "studio-cf/packages/app/package.json").write_text(json.dumps({"dependencies": {"audit-demo": "^2.0.0"}}))
            (root / "studio-cf/package-lock.json").write_text(json.dumps({"lockfileVersion": 3, "packages": {
                "packages/app": {"version": "1.0.0"},
                "packages/app/node_modules/audit-demo": {"version": "2.0.1"}}}))
            pkgs, _ = da.collect(root)
            self.assertEqual([("npm", "audit-demo", "2.0.1", "locked")], [p[:4] for p in pkgs if p[0] == "npm"])

    def test_nested_project_not_listed_in_ancestor_lockfile_is_audited(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td)
            (root / "package-lock.json").write_text(json.dumps({"lockfileVersion": 3, "packages": {
                "node_modules/safe": {"version": "1.0.0"}}}))
            (root / "studio-cf/package.json").write_text(json.dumps({"dependencies": {"lodash": "4.17.20"}}))
            pkgs, _ = da.collect(root)
            self.assertIn(("npm", "lodash", "4.17.20", "lowest allowed", "studio-cf/package.json"), pkgs)

    def test_environment_marker_is_cannot_assess_not_drift(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td, req='Pillow>=14; python_version >= "3.14"\n', build="Pillow==13.0.0\n")
            self.assertEqual([], da.drift(root))
            rep = da.audit(root, osv(root, {}))
            self.assertEqual(3, rep["exit"])
            self.assertIn("pillow", rep["cannot_assess"])

    def test_required_peer_dependencies_are_collected(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td)
            (root / "studio-cf/package.json").write_text(json.dumps({
                "peerDependencies": {"lodash": "4.17.20", "react": "18.2.0"},
                "peerDependenciesMeta": {"react": {"optional": True}}}))
            pkgs, _ = da.collect(root)
            self.assertEqual([("npm", "lodash", "4.17.20")], [p[:3] for p in pkgs if p[0] == "npm"])

    def test_dev_dependency_wins_over_optional(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td)
            (root / "studio-cf/package.json").write_text(json.dumps({
                "devDependencies": {"lodash": "4.17.20"}, "optionalDependencies": {"lodash": "4.17.21"}}))
            pkgs, _ = da.collect(root)
            self.assertEqual([("npm", "lodash", "4.17.20")], [p[:3] for p in pkgs if p[0] == "npm"])

    def test_unreadable_input_is_cannot_assess(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td)
            (root / "studio-cf/package-lock.json").write_text("{not json")
            rep = da.audit(root, osv(root, {}))
            self.assertEqual(3, rep["exit"])
            self.assertIn("package-lock.json", rep["cannot_assess"])
            (root / "studio-cf/requirements-build.txt").unlink()
            self.assertEqual(3, da.audit(root, osv(root, {}))["exit"])

    def test_lockfile_versions_are_checked(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td)
            (root / "studio-cf/package-lock.json").write_text(json.dumps(
                {"packages": {"": {}, "node_modules/left-pad": {"version": "1.0.0"}}}))
            pkgs, _ = da.collect(root)
            self.assertIn(("npm", "left-pad", "1.0.0", "locked", "studio-cf/package-lock.json"), pkgs)

    def test_main_writes_json_and_exit(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td)
            out = Path(td) / "r.json"
            code = da.main(["--root", str(root), "--osv-response", str(osv(root, {})), "--json", str(out)])
            self.assertEqual(0, code)
            self.assertEqual("dependency_audit", json.loads(out.read_text())["tool"])

    def test_this_repository_has_no_pin_or_runtime_drift(self):
        self.assertEqual([], da.drift(ROOT))


class Fake:
    def __init__(self, issues=()):
        self.issues, self.calls = list(issues), []

    def __call__(self, args, payload=None):
        self.calls.append((args, payload))
        return self.issues if "GET" in args else None


class IssueTests(unittest.TestCase):
    FIND = {"tool": "dependency_audit", "exit": 2, "findings": ["PyPI x 1 (pinned, f) has advisory: A"]}
    CLEAN = {"tool": "dependency_audit", "exit": 0, "findings": []}

    def test_open_update_close(self):
        p = di.plan(self.FIND, None, 2, None, checked="t")
        self.assertEqual("open", p["action"])
        existing = {"number": 5, "body": p["body"]}
        again = di.plan(self.FIND, None, 2, existing, checked="later")
        self.assertIsNone(again["comment"])
        self.assertEqual("close", di.plan(self.CLEAN, None, 0, existing)["action"])
        self.assertEqual("none", di.plan(self.CLEAN, None, 0, None)["action"])

    def test_cannot_assess_never_closes(self):
        existing = {"number": 5, "body": "x"}
        p = di.plan({}, "no report", 3, existing)
        self.assertEqual("update", p["action"])
        self.assertIn("cannot assess", p["body"])
        self.assertEqual("open", di.plan({}, "no report", 3, None)["action"])

    def test_cannot_assess_keeps_confirmed_findings(self):
        rep = {"tool": "dependency_audit", "exit": 3, "cannot_assess": "lock unreadable", "findings": ["PyPI x 1 has advisory: A"]}
        p = di.plan(rep, None, 3, None)
        self.assertIn("lock unreadable", p["body"])
        self.assertIn("PyPI x 1 has advisory: A", p["body"])

    def test_main_dry_run_and_apply(self):
        with tempfile.TemporaryDirectory() as td:
            rep = Path(td) / "r.json"
            rep.write_text(json.dumps(self.FIND))
            fake = Fake()
            self.assertEqual(0, di.main(["--report", str(rep), "--status", "2", "--repo", "o/r"], call=fake, now="t"))
            self.assertTrue(any(c[1] and c[1].get("title") == di.TITLE for c in fake.calls))
            self.assertEqual(64, di.main(["--status", "2"], call=fake))


class WorkflowTests(unittest.TestCase):
    def test_workflow_is_least_privilege_and_weekly(self):
        text = (ROOT / ".github/workflows/dependency-audit.yml").read_text()
        self.assertIn("permissions:\n  contents: read\n  issues: write", text)
        self.assertIn("schedule:", text)
        self.assertIn("workflow_dispatch", text)
        self.assertIn("tools/dependency_audit_issue.py --report report.json", text)
        self.assertNotIn("secrets.", text)


if __name__ == "__main__":
    unittest.main()
