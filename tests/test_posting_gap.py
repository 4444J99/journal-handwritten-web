"""Offline posting-gap fixtures and scheduled workflow contract (#644)."""
import datetime as dt
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import posting_gap  # noqa: E402


class PostingGapFixtures(unittest.TestCase):
    def assess(self, posted, now="2026-12-06", threshold=3):
        return posting_gap.assess({"posted": posted}, dt.date.fromisoformat(now), threshold)

    def test_empty_record_opens_alert(self):
        state, body = self.assess({})
        self.assertEqual(state, "GAP")
        self.assertIn("No facsimile post is recorded.", body)

    def test_gap_below_threshold(self):
        self.assertEqual(self.assess({"p": "2026-12-04"})[0], "OK")

    def test_gap_at_threshold_does_not_alert(self):
        self.assertEqual(self.assess({"p": "2026-12-03"})[0], "OK")

    def test_gap_above_threshold_alerts(self):
        state, body = self.assess({"p": "2026-12-02"})
        self.assertEqual(state, "GAP")
        self.assertIn("Whole days since post: 4", body)

    def test_post_on_today_is_zero_days(self):
        state, body = self.assess({"p": "2026-12-06"})
        self.assertEqual(state, "OK")
        self.assertIn("Whole days since post: 0", body)

    def test_new_post_closes_previous_gap(self):
        self.assertEqual(self.assess({"old": "2026-11-30"})[0], "GAP")
        self.assertEqual(self.assess({"old": "2026-11-30", "new": "2026-12-06"})[0], "OK")

    def test_command_is_read_only_and_uses_threshold_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            posted = tmp / "posted.json"
            threshold = tmp / "days.txt"
            body = tmp / "body.md"
            output = tmp / "output"
            posted.write_text(json.dumps({"posted": {"p": "2026-12-02"}}), encoding="utf-8")
            threshold.write_text("3\n", encoding="utf-8")
            before = posted.read_bytes()
            run = subprocess.run([sys.executable, str(ROOT / "tools/posting_gap.py"),
                                  "--posted", str(posted), "--threshold", str(threshold),
                                  "--now", "2026-12-06", "--body", str(body),
                                  "--github-output", str(output)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(output.read_text(), "state=GAP\n")
            self.assertEqual(posted.read_bytes(), before)


class WorkflowContract(unittest.TestCase):
    def test_output_paths_may_not_alias_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            posted = tmp / "posted.json"
            threshold = tmp / "days.txt"
            posted.write_text(json.dumps({"posted": {"p": "2026-12-02"}}), encoding="utf-8")
            threshold.write_text("3\n", encoding="utf-8")
            alias = tmp / "alias.json"
            alias.symlink_to(posted)
            before = (posted.read_bytes(), threshold.read_bytes())
            for flag, target in (("--body", posted), ("--body", alias), ("--body", threshold),
                                 ("--github-output", posted), ("--github-output", alias),
                                 ("--github-output", threshold)):
                run = subprocess.run([sys.executable, str(ROOT / "tools/posting_gap.py"),
                                      "--posted", str(posted), "--threshold", str(threshold),
                                      "--now", "2026-12-06", flag, str(target)],
                                     capture_output=True, text=True)
                self.assertNotEqual(run.returncode, 0, (flag, target))
                self.assertIn("must not be the input file", run.stderr)
            self.assertEqual((posted.read_bytes(), threshold.read_bytes()), before)

    def test_one_issue_is_updated_and_closed_on_recovery(self):
        path = ROOT / ".github/workflows/queue-runway.yml"
        text = path.read_text(encoding="utf-8")
        doc = yaml.load(text, Loader=yaml.BaseLoader)
        steps = doc["jobs"]["assess"]["steps"]
        gap = next(step for step in steps if step.get("name") == "Assess the posting gap")
        lifecycle = next(step for step in steps if step.get("name") == "Open, update or close the posting gap issue")
        self.assertIn("tools/posting_gap.py", gap["run"])
        self.assertEqual(lifecycle["env"]["STATE"], "${{ steps.posting-gap.outputs.state }}")
        run = lifecycle["run"]
        self.assertIn('title="Posting gap"', run)
        self.assertIn('-f state=open', run)
        self.assertIn('-F body=@"$RUNNER_TEMP/posting-gap-body.md"', run)
        self.assertIn('-f state=closed', run)
        self.assertEqual(run.count('gh api -X POST "repos/$GITHUB_REPOSITORY/issues"'), 1)


if __name__ == "__main__":
    unittest.main()
