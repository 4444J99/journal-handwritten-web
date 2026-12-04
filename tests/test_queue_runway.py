"""tools/queue_runway.py: how many days of ready posts are left (journal-handwritten-web #520).

The scenarios run on a synthetic page set (a stand-in for the Inputs of a Studio export and a stand-in
for the package build), so each outcome is exact: all ready, a held page mid-queue, a gate failure,
an empty queue, and the three paces. The command-line tests run the tool on the repository's real
export and check what it must never do: write a file.
"""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import queue_runway as qr  # noqa: E402

DB = ROOT / "exports" / "studio-db-delta-2026-11-14"
DAY = "2026-12-01"
PASS = (True, "ok")


def synthetic(n: int):
    order = [f"p{i:02d}" for i in range(1, n + 1)]
    return SimpleNamespace(order=order, vf=lambda pid: "vf-" + pid[1:], root=ROOT)


def result(pid, gate=None, limits=None):
    g = {"exposure": PASS, "people": PASS, "metadata": PASS, "caption": PASS}
    g.update(gate or {})
    return {"page": pid, "id": "vf-" + pid[1:], "gate": g, "limits": limits or {"ok": PASS}, "slides": 1}


class Runway(unittest.TestCase):
    def run_runway(self, n, held=(), posted=(), gate_fail=None, limits_fail=(), refused=(), per_day=2, warn=5):
        """runway() over n synthetic pages; `held` page ids are held, `posted` ids are in posted.json,
        `gate_fail` maps a page id to {check: (False, why)}."""
        inp = synthetic(n)
        gate_fail = gate_fail or {}

        def before_gate(_inp, pid, posted_map, out_root=None):
            if pid in posted_map:
                return "posted", posted_map[pid]
            if pid in held:
                return "held", "flagged page, held until the author rules on it"
            return None

        def build(_inp, pid, day, out_dir):
            if pid in refused:
                raise qr.fp.Refused("no page scan for " + pid)
            limits = {"ok": (False, "slide too large")} if pid in limits_fail else None
            return result(pid, gate_fail.get(pid), limits)

        with mock.patch.object(qr.fp, "posted_pages", return_value={p: DAY for p in posted}), \
             mock.patch.object(qr.fp, "before_gate", side_effect=before_gate), \
             mock.patch.object(qr.fp, "build", side_effect=build), \
             mock.patch.object(qr.gate, "passed", side_effect=lambda r: all(v[0] for v in r.values())), \
             mock.patch.object(qr.gate, "limits_passed", side_effect=lambda r: all(v[0] for v in r.values())), \
             mock.patch.object(qr.gate, "limits_failures", side_effect=lambda r: [v[1] for v in r.values() if not v[0]]):
            return qr.runway(inp, Path("posts"), DAY, per_day, warn, Path("scratch"))

    def test_all_ready(self):
        r = self.run_runway(12)
        self.assertEqual((r["ready"], r["blocked"], r["first_block"]), (12, [], None))
        self.assertEqual(r["days"], {"1": 12, "2": 6, "3": 4})
        self.assertEqual(r["ready_before_first_block"], 12)
        self.assertFalse(r["low"])
        self.assertTrue(self.run_runway(7)["low"])   # 4 days at 2 a day, below the default 5

    def test_held_page_mid_queue(self):
        r = self.run_runway(10, held={"p04"})
        self.assertEqual(r["ready"], 9)
        self.assertEqual(r["ready_before_first_block"], 3)
        self.assertEqual(r["days_before_first_block"], {"1": 3, "2": 2, "3": 1})
        fb = r["first_block"]
        self.assertEqual((fb["page"], fb["id"], fb["kind"]), ("p04", "vf-04", "held"))
        self.assertIn("held until the author rules", fb["reason"])
        self.assertEqual([b["page"] for b in r["blocked"]], ["p04"])

    def test_gate_failure_names_the_check(self):
        r = self.run_runway(5, gate_fail={"p02": {"caption": (False, "caption differs from the card")}})
        fb = r["first_block"]
        self.assertEqual((fb["page"], fb["kind"]), ("p02", "gate"))
        self.assertIn("caption: caption differs from the card", fb["reason"])
        self.assertEqual((r["ready"], r["ready_before_first_block"]), (4, 1))

    def test_missing_verification_is_its_own_kind(self):
        r = self.run_runway(3, gate_fail={"p01": {"exposure": (False, "no Studio sort for this page")}})
        self.assertEqual(r["first_block"]["kind"], "verification")
        self.assertEqual(r["ready_before_first_block"], 0)

    def test_limits_failure_and_refused_build(self):
        r = self.run_runway(4, limits_fail={"p02"}, refused={"p03"})
        self.assertEqual([(b["page"], b["kind"]) for b in r["blocked"]], [("p02", "limits"), ("p03", "refused")])
        self.assertIn("slide too large", r["blocked"][0]["reason"])
        self.assertEqual(r["ready"], 2)

    def test_empty_queue(self):
        for r in (self.run_runway(0), self.run_runway(3, posted={"p01", "p02", "p03"})):
            self.assertEqual(r["ready"], 0)
            self.assertEqual(r["days"], {"1": 0, "2": 0, "3": 0})
            self.assertIsNone(r["first_block"])
            self.assertTrue(r["low"])

    def test_posted_pages_are_counted_not_queued(self):
        r = self.run_runway(5, posted={"p01", "p02"})
        self.assertEqual((r["posted"], r["ready"]), (2, 3))

    def test_pace_one_to_three(self):
        for per_day, days in ((1, 9), (2, 5), (3, 3)):
            r = self.run_runway(9, per_day=per_day, warn=6)
            self.assertEqual(r["days"][str(per_day)], days)
            self.assertEqual(r["low"], days < 6, per_day)

    def test_low_is_strictly_below_the_threshold(self):
        self.assertFalse(self.run_runway(10, per_day=2, warn=5)["low"])   # 5 days is not below 5
        self.assertTrue(self.run_runway(9, per_day=2, warn=6)["low"])     # 5 days is below 6
        self.assertTrue(self.run_runway(8, per_day=2, warn=5)["low"])     # 4 days

    def test_days_round_up_a_short_last_day(self):
        self.assertEqual([qr.days_at(n, 3) for n in (0, 1, 3, 4)], [0, 1, 1, 2])

    def test_text_and_line_carry_the_marker_and_no_more(self):
        low = self.run_runway(4, held={"p03"})
        text = "\n".join(qr.render(low))
        self.assertIn("LOW", text)
        self.assertIn("vf-03  p03", text)
        self.assertTrue(qr.line(low).endswith("LOW"))
        self.assertNotIn("LOW", qr.line(self.run_runway(20)))
        self.assertIn("nothing blocked", qr.line(self.run_runway(20)))


class Command(unittest.TestCase):
    def run_tool(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "tools" / "queue_runway.py"), "--today", DAY, *map(str, args)],
                              capture_output=True, text=True, cwd=str(ROOT))

    def test_usage_errors_exit_64(self):
        for args in (("--per-day", 2), ("--per-day", 4, "--db", DB), ("--per-day", 0, "--db", DB),
                     ("--db", DB), ("--per-day", 2, "--db", ROOT / "no-such-export"),
                     ("--per-day", 2, "--db", DB, "--warn-days", -1)):
            p = self.run_tool(*args)
            self.assertEqual(p.returncode, 64, (args, p.stdout, p.stderr))
        p = subprocess.run([sys.executable, str(ROOT / "tools" / "queue_runway.py"), "--per-day", "2", "--db", str(DB),
                            "--today", "2026-13-01"], capture_output=True, text=True)
        self.assertEqual(p.returncode, 64)

    def watched(self):
        out = {}
        for folder in ("release", "manifest", "site/edition", "site/data", "docs"):
            for f in sorted((ROOT / folder).rglob("*")):
                if f.is_file():
                    out[str(f)] = hashlib.sha256(f.read_bytes()).hexdigest()
        return out

    def test_json_on_the_real_export_and_exit_codes(self):
        before = self.watched()
        p = self.run_tool("--db", DB, "--per-day", 2, "--warn-days", 0, "--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        r = json.loads(p.stdout)
        self.assertEqual(r["days"]["1"], r["ready"])
        self.assertEqual(len(r["ready_pages"]), r["ready"])
        self.assertFalse(r["low"])
        self.assertTrue(r["blocked"], "the export holds flagged pages")
        low = self.run_tool("--db", DB, "--per-day", 2, "--warn-days", 100000)
        self.assertEqual(low.returncode, 3, low.stderr)
        self.assertIn("LOW", low.stdout)
        self.assertEqual(self.watched(), before, "the runway report must write nothing")

    def test_text_output_has_no_poem_text(self):
        p = self.run_tool("--db", DB, "--per-day", 1, "--warn-days", 0)
        self.assertEqual(p.returncode, 0, p.stderr)
        for head in ("ready ", "days covered", "before block", "first block", "blocked ", "runway "):
            self.assertIn(head, p.stdout)


if __name__ == "__main__":
    unittest.main()
