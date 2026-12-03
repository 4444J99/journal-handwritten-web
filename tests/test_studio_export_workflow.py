"""The scheduled Studio export workflow (issue #497): its shape, and the pipeline it runs on a placeholder dump."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "studio-export.yml"
DOC = ROOT / "docs" / "studio-export-schedule.md"


def step_blocks(text):
    return re.split(r"\n      - ", text.split("    steps:\n", 1)[1])


class Shape(unittest.TestCase):
    def setUp(self):
        self.text = WORKFLOW.read_text(encoding="utf-8")

    def test_triggers_are_a_weekly_cron_and_manual_dispatch(self):
        self.assertRegex(self.text, r'(?m)^on:\n  schedule:\n    - cron: "\S+ \S+ \* \* \d"$')
        self.assertIn("  workflow_dispatch:", self.text)
        self.assertNotRegex(self.text, r"(?m)^  (push|pull_request):")

    def test_permissions_are_contents_read_only(self):
        m = re.search(r"(?m)^permissions:\n((?:  .*\n)+)", self.text)
        self.assertEqual(m.group(1).strip(), "contents: read")

    def test_secrets_only_reach_env_never_a_run_block(self):
        for block in step_blocks(self.text):
            run = block.split("run: ", 1)[1] if "run: " in block else ""
            self.assertNotIn("secrets.", run)
            self.assertNotRegex(run, r"echo[^\n]*\$\{?CLOUDFLARE_API_TOKEN")
        self.assertIn("CLOUDFLARE_API_TOKEN: ${{ secrets.CLOUDFLARE_API_TOKEN }}", self.text)
        self.assertIn("CLOUDFLARE_ACCOUNT_ID: ${{ secrets.CLOUDFLARE_ACCOUNT_ID }}", self.text)

    def test_missing_secrets_exit_zero_with_a_notice_naming_them(self):
        self.assertIn("::notice::", self.text)
        self.assertIn("missing=", self.text)
        self.assertNotRegex(self.text, r"exit [1-9]")
        gated = [b for b in step_blocks(self.text)[1:] if "steps.secrets.outputs.present == 'true'" in b]
        self.assertEqual(len(gated), len(step_blocks(self.text)) - 1)

    def test_artifact_is_uploaded_with_short_retention_and_nothing_is_committed(self):
        self.assertRegex(self.text, r"retention-days: [1-9]\b|retention-days: [1-9]\d?\n")
        self.assertNotRegex(self.text, r"git (add|commit|push)")
        self.assertIn("actions/upload-artifact@", self.text)

    def test_runs_export_then_restore_verification(self):
        for needle in ("export_db.py --from-json", "backup.py export --dir", "backup.py restore", "--check", "diff -r"):
            self.assertIn(needle, self.text)

    def test_both_exports_get_the_same_explicit_date(self):
        self.assertRegex(self.text, r"export_db\.py[^\n]*(\\\n[^\n]*)*--date")
        self.assertRegex(self.text, r'backup\.py export[^\n]*--date "\$EXPORT_DATE"')

    def test_doc_names_both_secrets(self):
        doc = DOC.read_text(encoding="utf-8")
        for name in ("CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID", "retention", "restore"):
            self.assertIn(name, doc)


class Pipeline(unittest.TestCase):
    def test_placeholder_dump_goes_through_export_backup_and_restore_check(self):
        rows = [
            {"collection": "reviews", "id": "placeholder-1", "data": json.dumps({"at": "2026-01-01T00:00:00Z", "status": "ok", "original": "token-a"})},
            {"collection": "decisions", "id": "d.1", "data": json.dumps({"choice": "keep"})},
            {"collection": "batches", "id": "b_1", "data": json.dumps({"ids": ["placeholder-1"]})},
        ]
        dump = [{"results": rows, "success": True}]
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / "dump.json").write_text(json.dumps(dump), encoding="utf-8")

            def run(*args):
                r = subprocess.run([sys.executable, "-I", *map(str, args)], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                return r.stdout

            run(ROOT / "studio-cf/export_db.py", "--from-json", t / "dump.json", "--out", t / "out/export", "--date", "2026-12-03")
            run(ROOT / "studio-cf/backup.py", "export", "--dir", t / "out/export", "--out-dir", t / "out", "--date", "2026-12-03")
            backup = next((t / "out").glob("versforms-studio-backup-*.json"))
            self.assertIn("intact", run(ROOT / "studio-cf/backup.py", "restore", backup, "--check"))
            run(ROOT / "studio-cf/backup.py", "restore", backup, "--out", t / "restored")
            r = subprocess.run(["diff", "-r", t / "out/export", t / "restored"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout)

    def test_a_damaged_backup_fails_the_check(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / "dump.json").write_text(json.dumps([{"collection": "decisions", "id": "d.1", "data": "{\"a\": 1}"}]), encoding="utf-8")
            for args in (["studio-cf/export_db.py", "--from-json", t / "dump.json", "--out", t / "e"],
                         ["studio-cf/backup.py", "export", "--dir", t / "e", "--out", t / "b.json"]):
                subprocess.run([sys.executable, "-I", str(ROOT / args[0]), *map(str, args[1:])], check=True, capture_output=True)
            data = (t / "b.json").read_text(encoding="utf-8").replace('"a"', '"b"')
            (t / "b.json").write_text(data, encoding="utf-8")
            r = subprocess.run([sys.executable, "-I", str(ROOT / "studio-cf/backup.py"), "restore", str(t / "b.json"), "--check"], capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
