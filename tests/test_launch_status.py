"""Fixtures for tools/launch_status.py: every input state, determinism, owner items never done (#758)."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import launch_status as ls  # noqa: E402

DECISIONS = "# D\n\n## Left open\n\nintro\n\n1. a\n6. flagged\n7. pace\n18. gruw\n22. name\n\n## Site\n\n1. x\n"


def tree(posted=None, threshold="3", decisions=DECISIONS, asks=None, template=True):
    d = Path(tempfile.mkdtemp())
    (d / "release/facsimile").mkdir(parents=True)
    (d / "release/facsimile/posted.json").write_text(json.dumps({"posted": posted or {}, "packages": {}}))
    if threshold is not None:
        (d / "release/facsimile/posting-gap-days.txt").write_text(threshold + "\n")
    (d / "docs").mkdir()
    if decisions is not None:
        (d / "docs/decisions.md").write_text(decisions)
    if asks:
        (d / "docs/asks.md").write_text(asks)
    if template:
        (d / "release/press").mkdir(parents=True)
        (d / "release/press/press-packet.template.json").write_text("{}")
    return d


class LaunchStatus(unittest.TestCase):
    def setUp(self):
        self.dirs = []

    def make(self, **kw):
        d = tree(**kw)
        self.dirs.append(d)
        return d

    def tearDown(self):
        for d in self.dirs:
            shutil.rmtree(d, ignore_errors=True)

    def page(self, root, today="2026-12-09"):
        return ls.render(ls.collect(root, today))

    def test_no_posts(self):
        t = self.page(self.make())
        self.assertIn("no facsimile post is recorded; gap threshold 3 days: GAP", t)

    def test_gap_and_ok(self):
        self.assertIn("9 whole days since the newest recorded post (2026-11-30); 1 recorded; gap threshold 3 days: GAP",
                      self.page(self.make(posted={"p": "2026-11-30"})))
        self.assertIn("1 whole day since", self.page(self.make(posted={"p": "2026-12-08"})))
        self.assertIn("0 whole days since the newest recorded post (2026-12-09); 1 recorded; gap threshold 3 days: OK",
                      self.page(self.make(posted={"p": "2026-12-09"})))

    def test_no_threshold_file(self):
        t = self.page(self.make(posted={"p": "2026-12-08"}, threshold=None))
        self.assertNotIn("gap threshold", t)

    def test_left_open_listed_and_unlisted(self):
        t = self.page(self.make())
        self.assertIn("item 22, still listed", t)
        self.assertIn("item 18, still listed", t)
        t = self.page(self.make(decisions="## Left open\n\n1. a\n"))
        self.assertIn("item 22, no longer listed", t)
        t = self.page(self.make(decisions=None))
        self.assertIn("item 6, no longer listed", t)

    def test_owner_items_never_done(self):
        t = self.page(self.make())
        owner = t.split("## Owner-only items")[1]
        for word in ("done", "complete", "ready", "settled"):
            self.assertNotIn(f"| {word}", owner)
        rows = [r for r in owner.splitlines() if r.startswith("| ") and not r.startswith("| Item") and not r.startswith("|---")]
        self.assertEqual(len(rows), len(ls.OWNER_ITEMS))

    def test_press_and_profile_states(self):
        self.assertIn("template present", self.page(self.make()))
        self.assertIn("template missing", self.page(self.make(template=False)))
        self.assertIn("no profile text yet", self.page(self.make()))

    def test_waiting_count(self):
        t = self.page(self.make(asks="Totals by state: done 1, waiting 97.\n"))
        self.assertIn("shows 97 ask(s) waiting", t)
        self.assertNotIn("ask(s) waiting", self.page(self.make()))

    def test_evidence_states(self):
        d = self.make()
        self.assertEqual(ls.collect(d, "2026-12-09")["evidence"]["audit"], None)
        for kind, res in (("runway", {"ready": 7, "days": {"1": 7, "2": 4, "3": 3}, "blocked": [{}, {}], "low": True}),
                          ("audit", {"exit": 0, "findings": []}),
                          ("live", {"exit": 2, "findings": ["x"]}),
                          ("gate", {"ready": 1, "pieces": 3})):
            f = d / f"{kind}.in.json"
            f.write_text(json.dumps(res))
            ls.record(d, kind, f, "2026-12-07")
        t = self.page(d)
        self.assertIn("7 ready; days at 1 / 2 / 3 a day: 7 / 4 / 3; 2 blocked LOW (recorded 2026-12-07, 2 days ago)", t)
        self.assertIn("| Public audit | clean (recorded 2026-12-07, 2 days ago)", t)
        self.assertIn("site not reachable, 1 finding(s)", t)
        self.assertIn("1 of 3 pieces ready", t)
        self.assertNotIn("no recorded result", t)

    def test_audit_with_findings(self):
        d = self.make()
        f = d / "a.json"
        f.write_text(json.dumps({"exit": 1, "findings": ["a", "b"]}))
        ls.record(d, "audit", f, "2026-12-09")
        self.assertIn("2 finding(s), exit 1", self.page(d))

    def test_bad_evidence_and_kind(self):
        d = self.make()
        (d / "docs/launch-status/evidence").mkdir(parents=True)
        (d / "docs/launch-status/evidence/live.json").write_text("{not json")
        with self.assertRaises(ls.EvidenceError):
            ls.collect(d, "2026-12-09")
        (d / "docs/launch-status/evidence/live.json").write_text('{"result": {}}')
        with self.assertRaises(ls.EvidenceError):
            ls.collect(d, "2026-12-09")
        f = d / "x.json"
        f.write_text("{}")
        with self.assertRaises(ls.EvidenceError):
            ls.record(d, "nope", f, "2026-12-09")
        f.write_text("[1]")
        with self.assertRaises(ls.EvidenceError):
            ls.record(d, "audit", f, "2026-12-09")

    def test_deterministic_and_check(self):
        d = self.make(posted={"p": "2026-11-30"})
        self.assertEqual(self.page(d), self.page(d))
        self.assertEqual(ls.main(["--root", str(d), "--write", "--now", "2026-12-09"]), 0)
        self.assertEqual(ls.run_check(d), [])
        self.assertEqual(ls.main(["--root", str(d), "--check"]), 0)
        # the check regenerates for the page's own day, so a later calendar day alone is not a difference
        # new evidence is
        (d / "release/facsimile/posted.json").write_text(json.dumps({"posted": {"p": "2026-12-01"}, "packages": {}}))
        self.assertEqual(ls.main(["--root", str(d), "--check"]), 1)
        (d / "docs/launch-status.md").write_text("no date here\n")
        self.assertIn("no 'As of", ls.run_check(d)[0])
        (d / "docs/launch-status.md").unlink()
        self.assertIn("missing", ls.run_check(d)[0])

    def test_bad_arguments(self):
        self.assertEqual(ls.main(["--now", "yesterday", "--stdout"]), 2)
        self.assertEqual(ls.main(["record", "audit"]), 2)

    def test_committed_page_is_current(self):
        self.assertEqual(ls.run_check(ROOT), [])

    def test_no_poem_text(self):
        canon = json.loads((ROOT / "source/canonical.json").read_text(encoding="utf-8")) if (ROOT / "source/canonical.json").is_file() else {}
        text = json.dumps(canon, ensure_ascii=False) if canon else ""
        page = (ROOT / ls.PAGE_REL).read_text(encoding="utf-8")
        words = page.lower().split()
        for i in range(len(words) - 5):
            self.assertNotIn(" ".join(words[i:i + 6]), text.lower())


if __name__ == "__main__":
    unittest.main()
