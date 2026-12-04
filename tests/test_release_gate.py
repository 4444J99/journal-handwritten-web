"""tools/release_gate.py: every result and exit status it defines.

The subprocess steps (prepare_publish.py, release_readiness.mjs) are replaced
by a fake `run`, so the tests exercise the gate's own logic offline.
"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import release_gate  # noqa: E402


def readiness(rows):
    blocked = {}
    for r in rows:
        for b in r["blockers"]:
            blocked[b["name"].split(":")[0]] = blocked.get(b["name"].split(":")[0], 0) + 1
    return {"summary": {"ready": sum(1 for r in rows if r["ready"]), "pieces": len(rows), "blockedBy": blocked},
            "pieces": rows}


def row(piece, *blockers):
    return {"piece": piece, "ready": not blockers, "blockers": [{"name": b} for b in blockers]}


class Gate(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.db = self.tmp / "db"
        (self.db / "release").mkdir(parents=True)
        self.prepare = (0, "", "")
        self.node = None  # (code, report | raw text, stderr)
        self.record = {"pool": "series", "verified": True, "gruw_filed": True}
        self.schedule_error = None

    def add_piece(self, pid, pool="series"):
        (self.db / "release" / f"{pid}.json").write_text(json.dumps({"pool": pool}))

    def fake_run(self, cmd, cwd):
        if "--json" in cmd:
            code, report, err = self.node
            out = Path(cmd[cmd.index("--json") + 1])
            if isinstance(report, dict):
                out.write_text(json.dumps(report))
            elif report is not None:
                out.write_text(report)
            return code, "", err
        return self.prepare

    def go(self, *args):
        def schedule(root):
            if self.schedule_error:
                raise ValueError(self.schedule_error)
            return {}
        out = io.StringIO()
        with mock.patch.object(release_gate, "run", self.fake_run), \
                mock.patch.object(release_gate.poem_record, "load_schedule", schedule), \
                mock.patch.object(release_gate.poem_record, "build_record", lambda *a: dict(self.record)), \
                contextlib.redirect_stdout(out):
            code = release_gate.main(["--db", str(self.db), *args])
        return code, out.getvalue()

    def test_skip_when_no_release_collection(self):
        for f in (self.db / "release").iterdir():
            f.unlink()
        (self.db / "release").rmdir()
        code, out = self.go()
        self.assertEqual(code, 0)
        self.assertIn("SKIP (no prepared DB export", out)

    def test_skip_when_no_series_pieces(self):
        self.add_piece("p001", pool="own")
        code, out = self.go()
        self.assertEqual(code, 0)
        self.assertIn("SKIP (no Series pieces", out)

    def test_prepare_failure_fails(self):
        self.add_piece("p001")
        self.prepare = (3, "", "boom")
        code, out = self.go()
        self.assertEqual(code, 1)
        self.assertIn("FAIL (prepare_publish.py exit 3)", out)

    def test_readiness_crash_fails(self):
        self.add_piece("p001")
        self.node = (2, None, "node crashed")
        code, out = self.go()
        self.assertEqual(code, 1)
        self.assertIn("FAIL (release_readiness.mjs exit 2)", out)

    def test_unreadable_readiness_json_fails(self):
        self.add_piece("p001")
        self.node = (0, "{not json", "")
        code, out = self.go()
        self.assertEqual(code, 1)
        self.assertIn("unreadable readiness JSON", out)

    def test_bad_schedule_fails(self):
        self.add_piece("p001")
        self.node = (0, readiness([row("p001")]), "")
        self.schedule_error = "date out of order"
        code, out = self.go()
        self.assertEqual(code, 1)
        self.assertIn("FAIL (bad schedule: date out of order)", out)

    def test_piece_the_gate_did_not_assess_is_a_mismatch(self):
        self.add_piece("p001")
        self.node = (0, readiness([]), "")
        code, out = self.go()
        self.assertEqual(code, 1)
        self.assertIn("p001: gate did not assess it", out)

    def test_pool_disagreement_is_a_mismatch(self):
        self.add_piece("p001")
        self.record["pool"] = "own"
        self.node = (0, readiness([row("p001")]), "")
        code, out = self.go()
        self.assertEqual(code, 1)
        self.assertIn("record pool own but gate passes series", out)

    def test_verified_disagreement_is_a_mismatch(self):
        self.add_piece("p001")
        self.node = (1, readiness([row("p001", "verified")]), "")
        code, out = self.go()  # record says verified, gate blocks verified
        self.assertEqual(code, 1)
        self.assertIn("record verified=True but gate blocks verified", out)

    def test_filed_disagreement_is_a_mismatch(self):
        self.add_piece("p001")
        self.record["gruw_filed"] = False
        self.node = (0, readiness([row("p001")]), "")
        code, out = self.go()
        self.assertEqual(code, 1)
        self.assertIn("record gruw_filed=False but gate passes filed", out)

    def test_blocked_but_agreeing_pieces_pass(self):
        self.add_piece("p001")
        self.add_piece("p002")
        self.record["verified"] = False
        self.node = (1, readiness([row("p001", "verified"), row("p002", "verified", "alt_text:p002")]), "")
        code, out = self.go()
        self.assertEqual(code, 0, out)
        self.assertIn("0/2 ready; blocked by alt_text x1, verified x2; records agree 2/2; new gates: alt_text x1", out)

    def test_ready_pieces_pass_with_no_new_gate_blocks(self):
        self.add_piece("p001")
        self.node = (0, readiness([row("p001")]), "")
        code, out = self.go()
        self.assertEqual(code, 0)
        self.assertIn("1/1 ready; blocked by none; records agree 1/1; new gates: 0 blocked", out)

    def test_require_a_blocked_piece_fails(self):
        self.add_piece("p001")
        self.record["verified"] = False
        self.node = (1, readiness([row("p001", "verified")]), "")
        code, out = self.go("--require", "p001")
        self.assertEqual(code, 1)
        self.assertIn("--require: blocked: p001", out)

    def test_require_a_ready_piece_passes(self):
        self.add_piece("p001")
        self.node = (0, readiness([row("p001")]), "")
        code, _ = self.go("--require", "p001")
        self.assertEqual(code, 0)

    def test_require_an_unassessed_piece_fails(self):
        self.add_piece("p001")
        self.node = (0, readiness([row("p001")]), "")
        code, out = self.go("--require", "p009")
        self.assertEqual(code, 1)
        self.assertIn("p009", out)

    def test_pieces_option_overrides_the_db_series_list(self):
        self.add_piece("p001")
        self.node = (0, readiness([row("p007")]), "")
        code, out = self.go("--pieces", "p007")
        self.assertEqual(code, 0, out)
        self.assertIn("1/1 ready", out)

    def test_json_receipt_is_written(self):
        self.add_piece("p001")
        self.node = (0, readiness([row("p001")]), "")
        receipt = self.tmp / "receipt.json"
        code, _ = self.go("--json", str(receipt))
        self.assertEqual(code, 0)
        data = json.loads(receipt.read_text())
        self.assertEqual(data["pieces"], ["p001"])
        self.assertEqual(data["records_agree"], 1)
        self.assertEqual(data["mismatches"], [])
        self.assertEqual(data["required_blocked"], [])

    def test_supplied_prepared_dir_skips_prepare(self):
        self.add_piece("p001")
        self.prepare = (9, "", "must not run")
        self.node = (0, readiness([row("p001")]), "")
        code, _ = self.go("--prepared", str(self.tmp / "prepared"))
        self.assertEqual(code, 0)

    def test_series_pieces_selects_only_series_dicts(self):
        db = {"release": {"p002": {"pool": "series"}, "p001": {"pool": "series"}, "p003": {"pool": "own"}, "p004": "x"}}
        self.assertEqual(release_gate.series_pieces(db), ["p001", "p002"])
        self.assertEqual(release_gate.series_pieces({}), [])

    def test_run_reports_exit_code_and_output(self):
        code, out, err = release_gate.run([sys.executable, "-c", "import sys;print('o');sys.stderr.write('e');sys.exit(4)"], ROOT)
        self.assertEqual((code, out.strip()), (4, "o"))
        self.assertTrue(err.endswith("e"))


if __name__ == "__main__":
    unittest.main()
