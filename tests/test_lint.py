"""tools/lint.py: each rule, the allow file, and the repository itself."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import lint  # noqa: E402


def rules(source, rel="tools/x.py"):
    return [(f.rule, f.subject) for f in lint.lint_python_source(source, rel)]


class PythonRuleTests(unittest.TestCase):
    def test_unused_import_is_reported_and_used_one_is_not(self):
        self.assertEqual(rules("import os\nimport sys\nprint(sys.argv)\n"), [("unused-import", "os")])
        self.assertEqual(rules("import os.path\nprint(os.sep)\n"), [])
        self.assertEqual(rules("from a import b as c\n"), [("unused-import", "c")])

    def test_unused_import_exemptions(self):
        self.assertEqual(rules("from __future__ import annotations\n"), [])
        self.assertEqual(rules("import os  # noqa: E402,F401\n"), [])
        self.assertEqual(rules("import os  # noqa\n"), [])
        self.assertEqual(rules("import os  # noqa: E402\n"), [("unused-import", "os")])
        self.assertEqual(rules("try:\n    import yaml\nexcept ImportError:\n    yaml = None\n"), [])
        self.assertEqual(rules("import os\n", "tools/__init__.py"), [])
        self.assertEqual(rules("import os as os\n"), [])
        self.assertEqual(rules("from m import Foo\n__all__ = ['Foo']\n"), [])
        self.assertEqual(rules("from m import Foo\ndef f(x: 'Foo | None'): pass\n"), [])

    def test_undefined_name(self):
        self.assertEqual(rules("print(nope)\n"), [("undefined-name", "nope")])
        self.assertEqual(rules("def f():\n    return missing + 1\n"), [("undefined-name", "missing")])
        self.assertEqual(rules("class C:\n    x = other\n"), [("undefined-name", "other")])

    def test_defined_names_are_not_reported(self):
        source = ("import os\nVALUE = 1\n\ndef f(a, *b, **c):\n    global LATE\n    LATE = 2\n"
                  "    return [i for i in b] + [VALUE, a, c, os.sep, len, __file__]\n\n"
                  "def g():\n    return LATE\n\nclass K:\n    def m(self):\n        return K, g\n"
                  "try:\n    pass\nexcept OSError as err:\n    print(err)\nwith open('x') as fh:\n    fh.read()\n")
        self.assertEqual(rules(source), [])

    def test_interpreter_generated_names_are_not_undefined(self):
        # Python 3.14 symtable lists __conditional_annotations__ as a referenced global for annotated assignments.
        self.assertEqual(rules("x: int = 1\nclass C:\n    y: str = 'a'\n"), [])
        for name in ("__conditional_annotations__", "__classdict__", "__classcell__", "__type_params__"):
            self.assertIn(name, lint.BUILTINS)
        self.assertEqual(rules("print(__conditional_annotations__)\n"), [])

    def test_star_import_disables_undefined_name_only(self):
        self.assertEqual(rules("from m import *\nprint(anything)\n"), [])

    def test_duplicate_top_level_definition(self):
        self.assertEqual(rules("def f(): pass\n\ndef f(): pass\n"), [("duplicate-def", "f")])
        self.assertEqual(rules("class A: pass\nclass A: pass\n"), [("duplicate-def", "A")])
        self.assertEqual(rules("class A:\n    def f(self): pass\n    def f(self): pass\n"), [])
        self.assertEqual(rules("from typing import overload\n@overload\ndef f(a): ...\n@overload\ndef f(a, b): ...\ndef f(*a): pass\n"), [])

    def test_bare_except(self):
        self.assertEqual(rules("try:\n    pass\nexcept:\n    pass\n"), [("bare-except", "*")])
        self.assertEqual(rules("try:\n    pass\nexcept Exception:\n    pass\n"), [])
        self.assertEqual(rules("try:\n    pass\nexcept:\n    print(1)\n    raise\n"), [])

    def test_syntax_error(self):
        self.assertEqual(rules("def (:\n"), [("syntax", "*")])


class RepoFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = Path(self.tmp)
        (self.root / "tools").mkdir()
        (self.root / "tests").mkdir()
        (self.root / "studio-cf").mkdir()
        (self.root / "node_modules").mkdir()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def write(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


class DriverTests(RepoFixture):
    def test_file_discovery_covers_the_three_python_roots_and_skips_vendored_folders(self):
        self.write("tools/a.py", "")
        self.write("tests/sub/b.py", "")
        self.write("studio-cf/c.py", "")
        self.write("studio/d.py", "")
        self.write("node_modules/e.py", "")
        self.write("docs/f.py", "")
        found = [p.relative_to(self.root).as_posix() for p in lint.python_files(self.root)]
        self.assertEqual(found, ["studio/d.py", "studio-cf/c.py", "tests/sub/b.py", "tools/a.py"])

    def test_run_reports_problems_with_path_and_line(self):
        self.write("tools/a.py", "import os\n")
        lines, _ = lint.run(self.root)
        self.assertEqual(lines, ["tools/a.py:1: unused-import: 'os' is imported but never used"])

    def test_allow_file_silences_a_finding_and_needs_a_reason(self):
        self.write("tools/a.py", "import os\n")
        self.write("tools/lint_allow.txt", "# note\ntools/a.py | unused-import | os | kept for the side effect\n")
        self.assertEqual(lint.run(self.root)[0], [])
        self.write("tools/lint_allow.txt", "tools/a.py | unused-import | os |\n")
        lines, _ = lint.run(self.root)
        self.assertTrue(any("needs 'path | rule | subject | reason'" in ln for ln in lines))
        self.assertTrue(any("unused-import" in ln and ln.startswith("tools/a.py") for ln in lines))

    def test_allow_subject_wildcard_and_unknown_rule(self):
        self.write("tools/a.py", "import os\nimport re\n")
        self.write("tools/lint_allow.txt", "tools/a.py | unused-import | * | both are probes\n")
        self.assertEqual(lint.run(self.root)[0], [])
        self.write("tools/lint_allow.txt", "tools/a.py | nonsense | * | why\n")
        self.assertTrue(any("unknown rule" in ln for ln in lint.run(self.root)[0]))

    def test_stale_allow_entry_is_reported(self):
        self.write("tools/a.py", "import sys\nprint(sys)\n")
        self.write("tools/lint_allow.txt", "tools/a.py | unused-import | os | was needed once\n")
        lines, _ = lint.run(self.root)
        self.assertEqual(len(lines), 1)
        self.assertIn("stale-allow", lines[0])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_javascript_syntax_error_is_found_for_every_extension(self):
        self.write("tools/ok.mjs", "export const a = 1;\n")
        self.write("tests/bad.cjs", "const = ;\n")
        self.write("site/bad.js", "function (\n")
        self.write("studio/bad.mjs", "import x from;\n")
        self.write("docs/bad.js", "function (\n")
        lines, _ = lint.run(self.root)
        flagged = sorted(ln.split(":")[0] for ln in lines)
        self.assertEqual(flagged, ["site/bad.js", "studio/bad.mjs", "tests/bad.cjs"])
        self.assertTrue(all("js-syntax" in ln for ln in lines))


class RepositoryTests(unittest.TestCase):
    def test_repository_is_clean(self):
        lines, _ = lint.run(ROOT)
        self.assertEqual(lines, [])

    def test_check_py_lists_the_lint_check(self):
        import subprocess
        out = subprocess.run([sys.executable, str(ROOT / "tools" / "check.py"), "--list"],
                             capture_output=True, text=True, cwd=ROOT).stdout
        self.assertIn("lint", [ln.split()[0] for ln in out.splitlines() if ln.strip()])


class GateSkipTests(RepoFixture):
    def test_check_py_skips_lint_in_a_tree_without_the_tool(self):
        import subprocess
        (self.root / "tools").joinpath("check.py").write_text((ROOT / "tools" / "check.py").read_text(encoding="utf-8"), encoding="utf-8")
        out = subprocess.run([sys.executable, str(self.root / "tools" / "check.py"), "--only", "lint"],
                             capture_output=True, text=True, cwd=self.root)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("lint: tools/lint.py absent, skipped", out.stdout)


if __name__ == "__main__":
    unittest.main()
