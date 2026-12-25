"""Regression tests for tools/ci_local.py. Throwaway git repositories and a fake `gh` only:
nothing here can reach GitHub.

    python3 -m unittest discover -s tests -p "test_ci_local.py"

CI_LOCAL_TOOLS may point at another copy of the tools directory (used to prove the tests fail
against the version before the fixes).
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

TOOLS = Path(os.environ.get("CI_LOCAL_TOOLS") or Path(__file__).resolve().parent.parent / "tools")
sys.path.insert(0, str(TOOLS))
import ci_local  # noqa: E402


def sh(*args, cwd=None):
    subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True)


def make_repo(base, check_py):
    """A git repo whose tools/check.py is `check_py`, with HEAD pushed to a local bare origin."""
    repo = Path(base) / "repo"
    (repo / "tools").mkdir(parents=True)
    (repo / "tools" / "check.py").write_text(check_py)
    (repo / "tracked.txt").write_text("one\n")
    origin = Path(base) / "origin.git"
    sh("git", "init", "-q", "--bare", str(origin))
    sh("git", "init", "-q", "-b", "main", cwd=repo)
    sh("git", "config", "user.email", "t@example.test", cwd=repo)
    sh("git", "config", "user.name", "t", cwd=repo)
    sh("git", "add", "-A", cwd=repo)
    sh("git", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", "commit", "-q", "-m", "init", cwd=repo)
    sh("git", "remote", "add", "origin", str(origin), cwd=repo)
    sh("git", "push", "-q", "origin", "main", cwd=repo)
    return repo


def fake_gh(base):
    """A `gh` that only records that it was called. Returns (env, marker path)."""
    fakebin = Path(base) / "bin"
    fakebin.mkdir()
    marker = Path(base) / "gh-called"
    gh = fakebin / "gh"
    gh.write_text('#!/bin/sh\ntouch "$GH_MARKER"\nexit 0\n')
    gh.chmod(0o755)
    env = dict(os.environ, PATH=str(fakebin) + os.pathsep + os.environ["PATH"], GH_MARKER=str(marker))
    return env, marker


class TimeoutKillsDescendants(unittest.TestCase):
    def test_timeout_kills_the_whole_process_group(self):
        # Let the fixture reap its child when the whole group gets SIGTERM.
        # Minimal container PID 1 implementations may leave orphaned zombies;
        # kill(pid, 0) would then misclassify an already dead child as running.
        # Killing only the leader still fails: its handler waits on the live child.
        code = ("import subprocess,time,signal,sys;"
                "p=subprocess.Popen(['sleep','60']);"
                "signal.signal(signal.SIGTERM,lambda *_:(p.wait(),sys.exit(0)));"
                "print(p.pid,flush=True);time.sleep(60)")
        rc, out, _ = ci_local.run([sys.executable, "-c", code], os.getcwd(), 2, dict(os.environ))
        self.assertEqual(rc, 124)
        pid = int(out.split()[0])
        deadline, alive = time.time() + 5, True
        while time.time() < deadline:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                alive = False
                break
            time.sleep(0.2)
        if alive:
            os.kill(pid, 9)  # do not leave a stray process behind when the test fails
        self.assertFalse(alive, "a process started by the suite survived the timeout")


class TmpdirIsAbsolute(unittest.TestCase):
    def test_relative_tmpdir_resolves_against_the_caller(self):
        with tempfile.TemporaryDirectory() as base:
            repo = make_repo(base, "import os\nprint('TMP=' + os.environ.get('TMPDIR', ''))\n")
            caller = Path(base) / "caller"
            caller.mkdir()
            receipt = Path(base) / "r.json"
            p = subprocess.run([sys.executable, str(TOOLS / "ci_local.py"), "--root", str(repo), "--tmpdir", "scratch", "--json", str(receipt)],
                               cwd=caller, capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertTrue((caller / "scratch").is_dir())
            detail = json.loads(receipt.read_text())["suites"][0]["detail"]
            self.assertEqual(detail, "TMP=" + str((caller / "scratch").resolve()))


class StatusNeedsAnUnchangedCheckout(unittest.TestCase):
    def run_status(self, check_py):
        with tempfile.TemporaryDirectory() as base:
            repo = make_repo(base, check_py)
            env, marker = fake_gh(base)
            p = subprocess.run([sys.executable, str(TOOLS / "ci_local.py"), "--root", str(repo), "--status"], capture_output=True, text=True, env=env)
            return p, marker.exists()

    def test_nothing_is_posted_when_the_suites_change_the_tree(self):
        p, gh_called = self.run_status("from pathlib import Path\nPath('tracked.txt').write_text('two\\n')\nprint('OK')\n")
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("changed while the suites ran", p.stderr)
        self.assertFalse(gh_called, "gh was called although the checkout changed during the run")

    def test_nothing_is_posted_when_the_suites_switch_commit(self):
        code = ("import subprocess\n"
                "subprocess.run(['git','-c','commit.gpgsign=false','-c','core.hooksPath=/dev/null','-c','user.email=t@example.test','-c','user.name=t','commit','-q','--allow-empty','-m','x'], check=True)\n"
                "print('OK')\n")
        p, gh_called = self.run_status(code)
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("changed while the suites ran", p.stderr)
        self.assertFalse(gh_called)

    def test_control_an_unchanged_checkout_is_not_refused_for_that_reason(self):
        p, _ = self.run_status("print('OK')\n")
        self.assertNotIn("changed while the suites ran", p.stderr)


class PhoneViewportsSuite(unittest.TestCase):
    """Issue #315: the headless phone-viewport tests run as their own suite, not also inside node-tests."""

    def test_phone_tests_are_their_own_suite(self):
        with tempfile.TemporaryDirectory() as base:
            root = Path(base)
            (root / "tools").mkdir()
            (root / "tools" / "check.py").write_text("print('OK')\n")
            (root / "tests").mkdir()
            (root / "tests" / "other.test.mjs").write_text("")
            (root / "tests" / ci_local.PHONE_TESTS).write_text("")
            plan = {name: cmd for name, cmd, _ in ci_local.plan(root, sys.executable)}
            self.assertIn("phone-viewports", ci_local.SUITES)
            self.assertEqual(plan["phone-viewports"][-1], str(root / "tests" / ci_local.PHONE_TESTS))
            self.assertNotIn(str(root / "tests" / ci_local.PHONE_TESTS), plan["node-tests"])
            self.assertIn(str(root / "tests" / "other.test.mjs"), plan["node-tests"])
            names = [name for name, _, _ in ci_local.plan(root, sys.executable)]
            self.assertEqual(names.index("phone-viewports"), names.index("node-tests") + 1)

    def test_node_tests_limit_process_load_on_the_runner(self):
        """Issue #551: serialization limits load but is not a verifier fix."""
        with tempfile.TemporaryDirectory() as base:
            root = Path(base)
            (root / "tools").mkdir()
            (root / "tools" / "check.py").write_text("print('OK')\n")
            (root / "tests").mkdir()
            (root / "tests" / "browser-a.test.mjs").write_text("")
            (root / "tests" / "browser-b.test.mjs").write_text("")
            plan = {name: cmd for name, cmd, _ in ci_local.plan(root, sys.executable)}
            self.assertIn("--test-concurrency=1", plan["node-tests"])

    def test_no_phone_suite_without_the_file(self):
        with tempfile.TemporaryDirectory() as base:
            root = Path(base)
            (root / "tools").mkdir()
            (root / "tools" / "check.py").write_text("print('OK')\n")
            self.assertNotIn("phone-viewports", [name for name, _, _ in ci_local.plan(root, sys.executable)])

    def test_the_repository_has_the_phone_suite(self):
        self.assertTrue((TOOLS.parent / "tests" / ci_local.PHONE_TESTS).exists())


class SpeedBudgetSuite(unittest.TestCase):
    """Issue #391: the speed budget runs as its own suite, after phone-viewports, not also inside node-tests."""

    def test_speed_budget_is_its_own_suite(self):
        with tempfile.TemporaryDirectory() as base:
            root = Path(base)
            (root / "tools").mkdir()
            (root / "tools" / "check.py").write_text("print('OK')\n")
            (root / "tests").mkdir()
            (root / "tests" / "other.test.mjs").write_text("")
            (root / "tests" / ci_local.PHONE_TESTS).write_text("")
            (root / "tests" / ci_local.SPEED_TESTS).write_text("")
            plan = {name: cmd for name, cmd, _ in ci_local.plan(root, sys.executable)}
            self.assertIn("speed-budget", ci_local.SUITES)
            self.assertEqual(plan["speed-budget"][-1], str(root / "tests" / ci_local.SPEED_TESTS))
            self.assertNotIn(str(root / "tests" / ci_local.SPEED_TESTS), plan["node-tests"])
            names = [name for name, _, _ in ci_local.plan(root, sys.executable)]
            self.assertEqual(names.index("speed-budget"), names.index("phone-viewports") + 1)

    def test_no_speed_suite_without_the_file(self):
        with tempfile.TemporaryDirectory() as base:
            root = Path(base)
            (root / "tools").mkdir()
            (root / "tools" / "check.py").write_text("print('OK')\n")
            self.assertNotIn("speed-budget", [name for name, _, _ in ci_local.plan(root, sys.executable)])

    def test_the_repository_has_the_speed_suite(self):
        self.assertTrue((TOOLS.parent / "tests" / ci_local.SPEED_TESTS).exists())
        self.assertTrue((TOOLS / "speed-budget.json").exists())


class WebkitSuite(unittest.TestCase):
    """Issue #555: the WebKit pass is an optional suite: planned, but run only with --only webkit."""

    def _root(self, base):
        root = Path(base)
        (root / "tools").mkdir()
        (root / "tools" / "check.py").write_text("print('OK')\n")
        (root / "tests").mkdir()
        (root / "tests" / "other.test.mjs").write_text("")
        (root / "tests" / ci_local.WEBKIT_TESTS).write_text("")
        return root

    def test_webkit_is_its_own_suite_not_inside_node_tests(self):
        with tempfile.TemporaryDirectory() as base:
            root = self._root(base)
            plan = {name: cmd for name, cmd, _ in ci_local.plan(root, sys.executable)}
            self.assertIn("webkit", ci_local.SUITES)
            self.assertEqual(plan["webkit"][-1], str(root / "tests" / ci_local.WEBKIT_TESTS))
            self.assertNotIn(str(root / "tests" / ci_local.WEBKIT_TESTS), plan["node-tests"])

    def test_webkit_is_optional(self):
        self.assertEqual(ci_local.OPTIONAL_SUITES, ("reader-a11y", "webkit"))
        with tempfile.TemporaryDirectory() as base:
            planned = ci_local.plan(self._root(base), sys.executable)
        names = lambda only, skip=(): [n for n, _, _ in ci_local.select_suites(planned, only, skip)]
        self.assertNotIn("webkit", names([]), "not run by default")
        self.assertIn("check", names([]))
        self.assertEqual(names(["webkit"]), ["webkit"], "run when named")
        self.assertEqual(names(["webkit"], ["webkit"]), [], "--skip still wins")

    def test_the_repository_has_the_webkit_files(self):
        self.assertTrue((TOOLS.parent / "tests" / ci_local.WEBKIT_TESTS).exists())
        self.assertTrue((TOOLS / "verify_webkit.mjs").exists())


class ReaderA11ySuite(unittest.TestCase):
    """Issue #588: the numeric reader audit is isolated and optional."""

    def test_reader_a11y_is_its_own_optional_suite(self):
        with tempfile.TemporaryDirectory() as base:
            root = Path(base)
            (root / "tools").mkdir()
            (root / "tools" / "check.py").write_text("print('OK')\n")
            (root / "tests").mkdir()
            audit = root / "tests" / ci_local.READER_A11Y_TESTS
            audit.write_text("")
            (root / "tests" / "other.mjs").write_text("")
            planned = ci_local.plan(root, sys.executable)
        commands = {name: cmd for name, cmd, _ in planned}
        self.assertEqual(commands["reader-a11y"][-1], str(audit))
        self.assertNotIn(str(audit), commands["node-tests"])
        self.assertNotIn("reader-a11y", [n for n, _, _ in ci_local.select_suites(planned, [], [])])
        self.assertEqual([n for n, _, _ in ci_local.select_suites(planned, ["reader-a11y"], [])], ["reader-a11y"])


class SkippedCoverageIsVisible(unittest.TestCase):
    def test_successful_suites_report_skips_in_console_and_receipt(self):
        with tempfile.TemporaryDirectory() as base:
            repo = make_repo(base, "print('OK')\n")
            tests = repo / "tests"
            tests.mkdir()
            (tests / "test_fixture.py").write_text(
                "import unittest\nclass Fixture(unittest.TestCase):\n"
                " def test_pass(self): pass\n"
                " @unittest.skip('fixture dependency is absent')\n"
                " def test_skip(self): pass\n")
            (tests / "fixture.mjs").write_text(
                "import {test} from 'node:test';\n"
                "test('runs',()=>{}); test('needs a tool',{skip:'the tool is not installed here'},()=>{});\n")
            receipt = Path(base) / "receipt.json"
            p = subprocess.run([sys.executable, str(TOOLS / "ci_local.py"), "--root", str(repo),
                                "--only", "py-tests", "--only", "node-tests", "--json", str(receipt)],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertIn("2 tests, 1 skipped", p.stdout)
            self.assertIn("1 pass, 0 fail, 1 skipped", p.stdout)
            self.assertIn("RESULT: PASS (2 skipped)", p.stdout)
            self.assertEqual([r["skipped"] for r in json.loads(receipt.read_text())["suites"]], [1, 1])
            # each skip is listed with the reason the test gave
            self.assertIn("skipped in py-tests:", p.stdout)
            self.assertIn("1 x fixture dependency is absent", p.stdout)
            self.assertIn("skipped in node-tests:", p.stdout)
            self.assertIn("1 x the tool is not installed here", p.stdout)
            reasons = [r["skip_reasons"] for r in json.loads(receipt.read_text())["suites"]]
            self.assertEqual(reasons, [{"fixture dependency is absent": 1}, {"the tool is not installed here": 1}])

    def test_unsharded_py_tests_enforce_the_skip_budget(self):
        for budget, code in ((0, 1), (1, 0)):
            with self.subTest(budget=budget), tempfile.TemporaryDirectory() as base:
                repo = make_repo(base, "print('OK')\n")
                tests = repo / "tests"
                tests.mkdir()
                (tests / "test_fixture.py").write_text(
                    "import unittest\nclass Fixture(unittest.TestCase):\n"
                    " @unittest.skip('fixture dependency is absent')\n"
                    " def test_skip(self): pass\n")
                (repo / "tools").mkdir(exist_ok=True)
                (repo / "tools" / "skip-budget.json").write_text(
                    json.dumps({"budget": budget, "allowed_reasons": []}), encoding="utf-8")
                p = subprocess.run([sys.executable, str(TOOLS / "ci_local.py"), "--root", str(repo),
                                    "--only", "py-tests"], capture_output=True, text=True)
                self.assertEqual(p.returncode, code, p.stdout + p.stderr)
                if code:
                    self.assertIn("skip-budget: 1 chargeable, 1 total, budget 0", p.stdout)


class FontInterpreterFallback(unittest.TestCase):
    """With VERSFORMS_FONT_PYTHON unset and the default font venv absent, the suites get the gate's own
    interpreter when it has fontTools and brotli; an explicit setting or an existing default is left alone."""

    def root_with_default(self, base, default):
        root = Path(base) / "r"
        (root / "tools").mkdir(parents=True)
        (root / "tools" / "build_public.py").write_text(f'FONT_PYTHON_DEFAULT = "{default}"\n')
        return root

    def test_fallback_only_when_unset_and_default_absent(self):
        with tempfile.TemporaryDirectory() as base:
            have = subprocess.run([sys.executable, "-c", "import fontTools, brotli"], capture_output=True).returncode == 0
            root = self.root_with_default(base, "/nonexistent/font/python")
            self.assertEqual(ci_local.font_python_fallback(root, sys.executable, {}), sys.executable if have else None)
            self.assertIsNone(ci_local.font_python_fallback(root, sys.executable, {"VERSFORMS_FONT_PYTHON": "/x/python"}))
            self.assertIsNone(ci_local.font_python_fallback(self.root_with_default(base + "/2", sys.executable), sys.executable, {}))
            import venv
            venv.EnvBuilder(with_pip=False).create(Path(base) / "bare")
            self.assertIsNone(ci_local.font_python_fallback(root, str(Path(base) / "bare" / "bin" / "python"), {}))


class InterpreterAndPreflight(unittest.TestCase):
    """The suites run under <root>/.venv when it exists, and a root that declares requirements.txt is
    refused with the setup command when its interpreter lacks a required package."""

    def run_ci(self, repo, *extra):
        return subprocess.run([sys.executable, str(TOOLS / "ci_local.py"), "--root", str(repo), "--only", "check", *extra],
                              capture_output=True, text=True)

    def test_venv_interpreter_is_preferred_over_the_running_one(self):
        with tempfile.TemporaryDirectory() as base:
            repo = make_repo(base, "import sys\nprint('EXE=' + sys.executable)\n")
            fake = repo / ".venv" / "bin"
            fake.mkdir(parents=True)
            shim = fake / "python"
            shim.write_text('#!/bin/sh\necho "EXE=venv-shim"\n')
            shim.chmod(0o755)
            self.assertEqual(ci_local.pick_python(repo), str(shim))
            self.assertEqual(ci_local.pick_python(repo, "/x/y/python"), "/x/y/python")
            p = self.run_ci(repo, "--json", str(Path(base) / "r.json"))
            self.assertEqual(json.loads((Path(base) / "r.json").read_text())["suites"][0]["detail"], "EXE=venv-shim", p.stdout + p.stderr)

    def test_bare_python3_in_a_suite_resolves_to_the_chosen_environment(self):
        with tempfile.TemporaryDirectory() as base:
            repo = make_repo(base, "import shutil, os\nprint('P3=' + os.path.realpath(shutil.which('python3')))\n")
            fake = repo / ".venv" / "bin"
            fake.mkdir(parents=True)
            (fake / "python").symlink_to(sys.executable)
            (fake / "python3").symlink_to(sys.executable)
            receipt = Path(base) / "r.json"
            self.run_ci(repo, "--json", str(receipt))
            detail = json.loads(receipt.read_text())["suites"][0]["detail"]
            self.assertEqual(detail, "P3=" + os.path.realpath(sys.executable))

    def test_pyvenv_cfg_prepends_bin_dir_when_invoked_with_same_venv_python(self):
        import venv

        with tempfile.TemporaryDirectory() as base:
            repo = make_repo(
                base,
                "import shutil\nfrom pathlib import Path\nprint('P3DIR=' + str(Path(shutil.which('python3')).parent.resolve()))\n",
            )
            venv.EnvBuilder(with_pip=False).create(repo / ".venv")
            venv_python = str(repo / ".venv" / "bin" / "python")

            decoy_bin = Path(base) / "decoy_bin"
            decoy_bin.mkdir()
            decoy_py3 = decoy_bin / "python3"
            decoy_py3.write_text("#!/bin/sh\nexit 1\n")
            decoy_py3.chmod(0o755)

            env = dict(os.environ, PATH=f"{decoy_bin}{os.pathsep}{os.environ.get('PATH', '')}")
            env.pop("VIRTUAL_ENV", None)
            receipt = Path(base) / "r.json"
            p = subprocess.run(
                [venv_python, str(TOOLS / "ci_local.py"), "--root", str(repo), "--only", "check", "--json", str(receipt)],
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            detail = json.loads(receipt.read_text())["suites"][0]["detail"]
            self.assertEqual(detail, f"P3DIR={(repo / '.venv' / 'bin').resolve()}")

    def test_without_a_venv_the_running_interpreter_is_used(self):
        with tempfile.TemporaryDirectory() as base:
            repo = make_repo(base, "")
            self.assertEqual(ci_local.pick_python(repo), sys.executable)

    def test_root_without_requirements_is_not_preflighted(self):
        with tempfile.TemporaryDirectory() as base:
            repo = make_repo(base, "")
            self.assertEqual(ci_local.preflight(repo, "/nonexistent/python"), [])
            self.assertEqual(self.run_ci(repo).returncode, 0)

    def test_missing_packages_refuse_with_the_setup_command(self):
        with tempfile.TemporaryDirectory() as base:
            repo = make_repo(base, "")
            (repo / "requirements.txt").write_text("numpy\n")
            # A venv without packages and without system site stands in for a bare interpreter.
            import venv
            venv.EnvBuilder(with_pip=False).create(Path(base) / "bare")
            py = str(Path(base) / "bare" / "bin" / "python")
            miss = ci_local.preflight(repo, py)
            self.assertIn("numpy", miss)
            p = self.run_ci(repo, "--python", py)
            self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
            self.assertIn("tools/bootstrap_env.py", p.stderr)
            self.assertIn("numpy", p.stderr)
            self.assertEqual(self.run_ci(repo, "--python", py, "--no-preflight").returncode, 0)

    def test_requirement_lists_agree(self):
        import bootstrap_env
        self.assertEqual(ci_local.REQUIRED_MODULES, bootstrap_env.MODULES)
        text = (TOOLS.parent / "requirements.txt").read_text().lower()
        for pip_name in bootstrap_env.MODULES.values():
            self.assertIn(pip_name.lower(), text)

    def test_bootstrap_check_reports_missing_without_installing(self):
        import bootstrap_env
        with tempfile.TemporaryDirectory() as base:
            import venv
            venv.EnvBuilder(with_pip=False).create(Path(base) / "v")
            miss = bootstrap_env.missing_modules(bootstrap_env.venv_python(Path(base) / "v"))
            self.assertEqual(sorted(miss), sorted(bootstrap_env.MODULES))
            p = subprocess.run([sys.executable, str(TOOLS / "bootstrap_env.py"), "--check", "--venv", str(Path(base) / "v")],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 1)
            self.assertIn("missing", p.stdout)
            self.assertEqual(sorted(p.stdout.split("missing")[1].replace(",", " ").split()), sorted(bootstrap_env.MODULES.values()))


class FailedTestNames(unittest.TestCase):
    def test_tap_and_unittest_failures_are_named(self):
        out = "ok 1 - fine\n    not ok 2 - placeholder case\nnot ok 3 - other\nFAIL: test_x (mod.Case)\nERROR: test_y (mod.Case)\n"
        self.assertEqual(ci_local.failed_tests(out), [
            "failed: placeholder case", "failed: other", "failed: FAIL: test_x (mod.Case)", "failed: ERROR: test_y (mod.Case)"])
        self.assertEqual(ci_local.failed_tests("ok 1 - fine\n"), [])

    def test_tap_error_line_is_attached(self):
        out = "not ok 1 - case a\n  ---\n  error: 'placeholder reason'\n  ...\nnot ok 2 - case b\n"
        self.assertEqual(ci_local.failed_tests(out), ["failed: case a -- 'placeholder reason'", "failed: case b"])

    def test_tap_block_scalar_error_shows_its_first_line(self):
        out = "not ok 1 - case a\n  ---\n  error: |-\n    first line\n    second line\n  code: 'X'\n  ...\n"
        self.assertEqual(ci_local.failed_tests(out), ["failed: case a -- first line"])

    def test_tap_failure_shows_the_test_line_and_short_values(self):
        out = ("not ok 1 - case a\n  ---\n  location: '/r/tests/a.test.mjs:4:1'\n  error: |-\n    Expected values to be strictly equal:\n"
               "  expected: 'card'\n  actual: 'scan'\n  stack: |-\n    TestContext.<anonymous> (file:///r/tests/a.test.mjs:12:5)\n  ...\n")
        self.assertEqual(ci_local.failed_tests(out), [
            "failed: case a -- Expected values to be strictly equal: [at tests/a.test.mjs:12, actual 'scan', expected 'card']"])

    def test_tap_failure_leaves_out_values_with_spaces(self):
        out = ("not ok 1 - case a\n  ---\n  error: 'placeholder reason'\n  expected: 'several placeholder words'\n  actual: true\n  ...\n"
               "not ok 2 - case b\n  ---\n  stack: |-\n    at tests/b.test.cjs:7:3\n  ...\n")
        self.assertEqual(ci_local.failed_tests(out), [
            "failed: case a -- 'placeholder reason' [actual true]", "failed: case b -- [at tests/b.test.cjs:7]"])

    def test_tap_failure_site_reads_only_its_own_block(self):
        out = ("not ok 1 - case a\n  ---\n  error: 'placeholder reason'\n  expected: 'card'\n  actual: |-\n    expected: 'nested'\n"
               "    stack:\n    tests/nested.test.mjs:1:1\n  stack: |-\n    at file:///r/studio-cf/tests/c.test.mjs:26:14\n  ...\n"
               "FAIL: test_x (mod.Case)\n  ---\n  actual: true\n")
        self.assertEqual(ci_local.failed_tests(out), [
            "failed: case a -- 'placeholder reason' [at studio-cf/tests/c.test.mjs:26, expected 'card']",
            "failed: FAIL: test_x (mod.Case)"])

    def test_tap_failure_site_ignores_keys_inside_nested_objects(self):
        out = ("not ok 1 - case a\n  ---\n  error: 'placeholder reason'\n  expected:\n    expected: 'nested'\n    actual: false\n"
               "    stack: |-\n      at file:///r/tests/nested.test.mjs:1:1\n  actual:\n    actual: 'inner'\n    expected: 7\n"
               "  stack: |-\n    at file:///r/tests/c.test.mjs:26:14\n  ...\n")
        self.assertEqual(ci_local.failed_tests(out), ["failed: case a -- 'placeholder reason' [at tests/c.test.mjs:26]"])


if __name__ == "__main__":
    unittest.main()
