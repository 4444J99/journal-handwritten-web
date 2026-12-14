"""The author's standing posting rulings (release/facsimile/rulings.json).

On 2026-12-01, confirmed 2026-12-14, the author ruled that no page is held from the facsimile queue:
flagged pages and pages holding copied passages post in notebook order."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_gate as gate  # noqa: E402
import facsimile_post as fp  # noqa: E402

PAGES = {"flagged_all": ["diary4a"], "quoted_all": ["diary2"]}
BOTH = {"flagged_all": "public", "quoted_all": "post"}


def rulings_file(tmp: str, doc) -> Path:
    path = Path(tmp) / "rulings.json"
    path.write_text(json.dumps(doc) if not isinstance(doc, str) else doc, encoding="utf-8")
    return path


class Load(unittest.TestCase):
    def test_the_repository_file_states_both_rulings(self):
        self.assertEqual(gate.load_rulings(fp.RULINGS_FILE), BOTH)

    def test_no_file_means_no_ruling(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(gate.load_rulings(Path(tmp) / "rulings.json"), {})

    def test_a_malformed_file_is_refused(self):
        good = {"choice": "public", "date": "2026-12-01", "source": "author"}
        bad = [
            "not json",
            {"flagged_all": good},
            {"schema": gate.RULINGS_SCHEMA, "everything": good},
            {"schema": gate.RULINGS_SCHEMA, "flagged_all": {**good, "choice": "post"}},
            {"schema": gate.RULINGS_SCHEMA, "flagged_all": {**good, "date": ""}},
            {"schema": gate.RULINGS_SCHEMA, "flagged_all": {"choice": "public", "date": "2026-12-01"}},
        ]
        for doc in bad:
            with self.subTest(doc=doc), tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(ValueError):
                    gate.load_rulings(rulings_file(tmp, doc))


class Merge(unittest.TestCase):
    def test_a_page_with_no_decision_takes_the_ruling(self):
        got = gate.with_rulings({}, BOTH, PAGES)
        self.assertEqual(got["vis-diary4a"], {"choice": "public", "by": "ruling"})
        self.assertEqual(got["quoted-diary2"], {"choice": "post", "by": "ruling"})
        self.assertEqual(set(got), {"vis-diary4a", "quoted-diary2"})

    def test_a_recorded_choice_wins(self):
        saved = {"vis-diary4a": {"choice": "private"}, "quoted-diary2": {"choice": "hold"}}
        self.assertEqual(gate.with_rulings(saved, BOTH, PAGES), saved)

    def test_a_spread_cards_choice_is_not_overridden(self):
        flags = [{"page": "diary4a", "key": "vis-diary4a-spread"}]
        for choice in ("private", "later"):
            with self.subTest(choice=choice):
                saved = {"vis-diary4a-spread": {"choice": choice}}
                got = gate.with_rulings(saved, BOTH, PAGES, flags)
                self.assertNotIn("vis-diary4a", got)
                self.assertFalse(gate.check_people("diary4a", {"diary4a"}, got)[0])
        cleared = gate.with_rulings({"vis-diary4a-spread": {"choice": "public"}}, BOTH, PAGES, flags)
        self.assertEqual(cleared["vis-diary4a"]["choice"], "public")

    def test_a_malformed_record_keeps_the_hold(self):
        for doc in ("private", ["private"], {"choice": ["private"]}):
            with self.subTest(doc=doc):
                got = gate.with_rulings({"vis-diary4a": doc}, BOTH, PAGES)
                self.assertEqual(got["vis-diary4a"], doc)

    def test_a_note_alone_is_not_a_choice(self):
        saved = {"vis-diary4a": {"note": "n"}, "quoted-diary2": {"choice": ""}}
        got = gate.with_rulings(saved, BOTH, PAGES)
        self.assertEqual(got["vis-diary4a"], {"note": "n", "choice": "public", "by": "ruling"})
        self.assertEqual(got["quoted-diary2"]["choice"], "post")
        self.assertEqual(saved["vis-diary4a"], {"note": "n"})


class Repository(unittest.TestCase):
    """The real records: nothing is held, and the queue walks the notebook without a gap."""

    def test_no_page_is_held(self):
        inp = fp.Inputs(ROOT)
        held = [pid for pid in inp.order
                if (fp.before_gate(inp, pid, {}) or ("",))[0] == "held"]
        self.assertEqual(held, [])
        self.assertTrue(inp.flagged)
        rows = fp.quoted_pages(inp)
        self.assertTrue(rows)
        self.assertEqual([r["page"] for r in rows if r["held"]], [])
        for pid in inp.flagged:
            self.assertTrue(gate.check_people(pid, inp.flagged, inp.db["decisions"])[0], pid)

    def test_a_spread_card_recorded_in_an_export_still_holds_its_page(self):
        """Inputs passes review.json's flag cards to the merge: a spread card's choice in a real export wins."""
        with tempfile.TemporaryDirectory() as t:
            db = Path(t) / "db"
            shutil.copytree(ROOT / "exports" / "studio-db-delta-2026-11-14", db)
            for f in (db / "decisions").glob("vis-diary37*"):
                f.unlink()
            (db / "decisions" / "vis-diary37-spread.json").write_text(
                json.dumps({"choice": "private", "note": "", "at": "2026-12-14T00:00:00Z"}), encoding="utf-8")
            inp = fp.Inputs(ROOT, db)
            self.assertIn("vis-diary37-spread", [f["key"] for f in inp.review["flagged"] if f["page"] == "diary37"])
            self.assertFalse(gate.check_people("diary37", inp.flagged, inp.db["decisions"])[0])
            self.assertEqual((fp.before_gate(inp, "diary37", {}) or ("",))[0], "held")


class Commands(unittest.TestCase):
    """A malformed rulings file is a controlled refusal (exit 64) in every command, never a traceback."""

    def test_every_command_refuses_a_malformed_file(self):
        import contextlib
        import io
        from unittest import mock
        with tempfile.TemporaryDirectory() as t:
            bad = rulings_file(t, "{not json")
            real = gate.load_rulings
            with mock.patch.object(gate, "load_rulings", lambda path: real(bad)):
                for argv in (["report", "--out-root", t], ["history"], ["posted"]):
                    err = io.StringIO()
                    with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(fp.main(argv), 64, argv)
                    self.assertIn("refused:", err.getvalue(), argv)


if __name__ == "__main__":
    unittest.main()
