"""Read-only preconditions for ``release_day.py --preflight`` (issue #590)."""
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import release_day as rd  # noqa: E402


class Inputs:
    def __init__(self, root, db):
        self.root, self.db = root, db


class Preflight(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "repo"
        (self.repo / "release" / "facsimile").mkdir(parents=True)
        (self.repo / "release" / "facsimile" / "posted.json").write_text(
            json.dumps({"posted": {"p1": "2026-12-01"}}))
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
        subprocess.run(["git", "add", "."], cwd=self.repo, check=True)
        subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test",
                        "commit", "-qm", "fixture"], cwd=self.repo, check=True)
        self.out = Path(self.tmp.name) / "posts"

    def tearDown(self):
        self.tmp.cleanup()

    def run_preflight(self, *, file_problems=(), missing=None, state="ready", blocked=None, low=False,
                      classify=None, build=None, order=("p1", "p2")):
        runway = {"low": low, "ready": 10, "days": {"1": 10, "2": 5, "3": 4},
                  "per_day": 2, "first_block": None}
        stdout = io.StringIO()
        with mock.patch.object(rd, "ROOT", self.repo), \
             mock.patch.object(rd.fp, "Inputs", Inputs), \
             mock.patch.object(rd.fp, "posted_pages", return_value={"p1": "2026-12-01"}), \
             mock.patch.object(rd.fp, "record_posted", return_value=missing or {}), \
             mock.patch.object(rd.posting_log, "file_problems", return_value=list(file_problems)), \
             mock.patch.object(rd.queue_runway, "classify", side_effect=classify or (lambda *a, **k: (state, blocked))), \
             mock.patch.object(rd.fp, "build", side_effect=build or (lambda *a, **k: {"limits": {"caption": (True, "ok")}})), \
             mock.patch.object(rd.queue_runway, "runway", return_value=runway), \
             contextlib.redirect_stdout(stdout):
            code = rd.preflight("2026-12-02", 2, self.repo / "db", self.out,
                                list(order), lambda page: "vf-" + page)
        return code, stdout.getvalue()

    def test_clean_fixture_passes_and_writes_nothing(self):
        before = list(self.repo.rglob("*")), self.out.exists()
        code, text = self.run_preflight()
        self.assertEqual((code, text), (0, "preflight OK\n"))
        self.assertEqual((list(self.repo.rglob("*")), self.out.exists()), before)

    def test_each_repository_and_posting_failure_has_its_own_line(self):
        (self.repo / "dirty").write_text("x")
        code, text = self.run_preflight(file_problems=["duplicate page"], missing={"p2": "2026-12-02"})
        self.assertEqual(code, 2)
        self.assertIn("preflight: clean checkout:", text)
        self.assertIn("preflight: posted.json integrity: duplicate page", text)
        # An invalid record prevents the marker sweep; verify that failure separately on a sound record.
        (self.repo / "dirty").unlink()
        code, text = self.run_preflight(missing={"p2": "2026-12-02"})
        self.assertIn("preflight: posted.json current: vf-p2 p2", text)

    def test_gate_caption_output_and_runway_failures_are_all_reported(self):
        target = self.out / "2026-12-02" / "vf-p2"
        target.mkdir(parents=True)
        blocked = {"kind": "limits", "reason": "platform limits failed: caption: 2201 characters"}
        code, text = self.run_preflight(
            state="blocked", blocked=blocked, low=True, order=("p2",),
            build=lambda *a, **k: {"limits": {"caption": (False, "2201 characters")}})
        self.assertEqual(code, 2)
        for condition in ("next page gate:", "caption limits:", "posting runway:"):
            self.assertIn("preflight: " + condition, text)

    def test_existing_output_folder_is_reported(self):
        (self.out / "2026-12-02" / "vf-p2").mkdir(parents=True)
        code, text = self.run_preflight(order=("p2",))
        self.assertEqual(code, 2)
        self.assertIn("preflight: output location:", text)

    def test_next_page_skips_held_pages_like_the_queue(self):
        def classify(inp, page, *a, **k):
            return {"p1": ("posted", None), "p2": ("blocked", {"reason": "held: copied passage"})}.get(page, ("ready", None))
        code, text = self.run_preflight(classify=classify, order=("p1", "p2", "p3"))
        self.assertEqual((code, text), (0, "preflight OK\n"))

    def test_unposted_marker_page_is_not_a_gate_failure(self):
        def classify(inp, page, *a, **k):
            return ("posted", None) if page == "p2" else ("ready", None)
        code, text = self.run_preflight(classify=classify, order=("p2", "p3"))
        self.assertEqual(code, 0)

    def test_caption_over_limit_is_reported_even_when_the_gate_also_fails(self):
        blocked = {"reason": "lighter gate failed: exposure: x"}
        code, text = self.run_preflight(
            state="blocked", blocked=blocked,
            build=lambda *a, **k: {"limits": {"caption": (False, "2201 characters")}})
        self.assertEqual(code, 2)
        self.assertIn("preflight: next page gate:", text)
        self.assertIn("preflight: caption limits: vf-p1 p1: caption: 2201 characters", text)

    def test_cli_requires_db_and_refuses_write(self):
        for argv in (["--preflight"], ["--preflight", "--write", "--db", "x"]):
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(rd.main(argv), 64)


if __name__ == "__main__":
    unittest.main()
