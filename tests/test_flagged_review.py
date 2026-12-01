"""Flagged-page facts and the private review sheet (journal-handwritten-web #225)."""
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_post as fp  # noqa: E402
import flagged_review as fr  # noqa: E402

DB = ROOT / "exports" / "studio-db-delta-2026-11-14"
DATE = "2026-12-01"
# diary55 and diary55a are the two sides of one spread; both are flagged.
SAMPLE = ["diary55", "diary55a", "diary60a"]


class Facts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inp = fp.Inputs(ROOT, DB)
        cls.rep = fr.report(cls.inp, DATE, SAMPLE)
        cls.by = {p["page"]: p for p in cls.rep["pages"]}

    def test_flagged_list_is_unique_and_in_notebook_order(self):
        pages = fr.flagged_pages(self.inp)
        review = json.loads((ROOT / "studio/data/review.json").read_text())
        self.assertEqual(set(pages), {f["page"] for f in review["flagged"]})
        self.assertEqual(len(pages), len(set(pages)))
        self.assertEqual(len(pages), 32)
        order = self.inp.order
        self.assertEqual(pages, sorted(pages, key=order.index))

    def test_sample_rows(self):
        self.assertEqual([p["page"] for p in self.rep["pages"]], SAMPLE)
        self.assertEqual(self.rep["count"], 3)

    def test_spread_and_facing_page(self):
        a, b = self.by["diary55"]["share"], self.by["diary55a"]["share"]
        self.assertEqual(a["spread_file"], "diary55.jpg")
        self.assertEqual(a["spread_file"], b["spread_file"])
        self.assertEqual(a["spread_no"], b["spread_no"])
        self.assertEqual([f["page"] for f in a["facing"]], ["diary55a"])
        self.assertTrue(a["facing"][0]["flagged"])
        self.assertEqual((a["side"], b["side"]), ("left", "right"))

    def test_spread_flag_keys(self):
        keys = [f["key"] for f in self.by["diary60a"]["share"]["flags"]]
        self.assertIn("vis-diary60a", keys)
        self.assertIn("vis-diary60a-spread", keys)

    def test_pieces_match_review_items(self):
        for pg in self.rep["pages"]:
            want = sorted(it["id"] for it in self.inp.items_on(pg["page"]))
            got = sorted(i["id"] for i in pg["share"]["pieces"])
            self.assertEqual(got, want)
            for i in pg["share"]["pieces"]:
                for a in i["also_on"]:
                    self.assertNotEqual(a["page"], pg["page"])
                    self.assertEqual(a["flagged"], a["page"] in self.inp.flagged)
            kinds = {i["id"]: i["kind"] for i in pg["share"]["pieces"]}
            self.assertEqual(pg["share"]["non_poem"], [k for k, v in kinds.items() if v != "poem"])

    def test_gate_is_the_five_checks_and_people_fails_without_a_decision(self):
        for pg in self.rep["pages"]:
            names = [c["name"] for c in pg["gate"]["checks"]]
            self.assertEqual(names, ["exposure", "people", "metadata", "caption", "limits"])
            people = pg["gate"]["checks"][1]
            self.assertIsNone(pg["decision"])
            self.assertFalse(people["pass"])
            self.assertFalse(pg["gate"]["pass"])
            # the trial package's slides are always stripped
            self.assertTrue(pg["gate"]["checks"][2]["pass"])

    def test_public_decision_is_read_from_the_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "db"
            shutil.copytree(DB, db)
            (db / "decisions" / "vis-diary55.json").write_text(json.dumps({"choice": "public"}))
            rep = fr.report(fp.Inputs(ROOT, db), DATE, ["diary55"])
        pg = rep["pages"][0]
        self.assertEqual(pg["decision"], "public")
        self.assertTrue(pg["gate"]["checks"][1]["pass"])

    def test_no_export_reports_exposure_unread(self):
        rep = fr.report(fp.Inputs(ROOT, None), DATE, ["diary55"])
        self.assertFalse(rep["studio_export"])
        ex = rep["pages"][0]["gate"]["checks"][0]
        self.assertFalse(ex["pass"])
        self.assertIn("--db", ex["detail"])

    def test_file_facts(self):
        f = self.by["diary55"]["files"]
        tiers = [i["tier"] for i in f["images"]]
        self.assertEqual(tiers, ["p", "i", "m", "thumb"])
        p = f["images"][0]
        self.assertTrue(p["present"])
        self.assertEqual(p["path"], "site/img/p/diary55.jpg")
        self.assertEqual(len(p["sha256"]), 16)
        self.assertIsInstance(p["metadata"], list)
        self.assertEqual(f["archival_original"], "unavailable")

    def test_unknown_page_is_refused(self):
        with self.assertRaises(fr.Refused):
            fr.report(self.inp, DATE, ["diary1"])

    def test_report_is_deterministic(self):
        again = fr.report(fp.Inputs(ROOT, DB), DATE, SAMPLE)
        self.assertEqual(json.dumps(again, sort_keys=True), json.dumps(self.rep, sort_keys=True))


class Sheet(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inp = fp.Inputs(ROOT, DB)
        cls.rep = fr.report(cls.inp, DATE, SAMPLE)
        cls.html = fr.render_sheet(cls.inp, cls.rep)

    def test_one_row_per_page_with_three_unmarked_choices(self):
        rows = re.findall(r'<section class="row" data-page="([^"]+)"', self.html)
        self.assertEqual(rows, SAMPLE)
        for p in SAMPLE:
            radios = re.findall(rf'<input type="radio" name="{p}" value="([^"]+)"', self.html)
            self.assertEqual(radios, ["post", "withhold", "remove"])
        self.assertNotIn("checked", re.sub(r"<script>.*</script>", "", self.html, flags=re.S))
        self.assertIn("remove from the public repository", self.html)

    def test_thumbnails_are_embedded(self):
        self.assertEqual(self.html.count('src="data:image/jpeg;base64,'), len(SAMPLE))
        self.assertNotRegex(self.html, r'src="(?!data:)')

    def test_private_and_self_contained(self):
        self.assertIn('name="robots" content="noindex, nofollow"', self.html)
        self.assertNotRegex(self.html, r"https?://")
        self.assertNotIn("/home/", self.html)
        self.assertNotIn("/Volumes/", self.html)

    def test_no_poem_text(self):
        canon = json.loads((ROOT / "source/canonical.json").read_text())
        page_lines = set()
        for pg in SAMPLE + [f["page"] for p in self.rep["pages"] for f in p["share"]["facing"]]:
            page_lines.update(canon["pages"][[x["id"] for x in canon["pages"]].index(pg)]["blockIds"])
        texts = [l.get("originalText") or "" for l in canon["lines"] if l.get("blockId") in page_lines]
        if not texts:
            blocks = {b["id"]: b for b in canon["blocks"]}
            ids = {i for b in page_lines for i in blocks[b].get("lineIds", [])}
            texts = [l.get("originalText") or "" for l in canon["lines"] if l["id"] in ids]
        long_lines = [t for t in texts if len(t.strip()) >= 12]
        self.assertTrue(long_lines)
        for t in long_lines:
            self.assertNotIn(t.strip(), self.html)
            self.assertNotIn(fr._e(t.strip()), self.html)

    def test_refuses_published_folders(self):
        for d in ("site", "studio", "studio-cf", "playground", "release/posts"):
            with self.assertRaises(fr.Refused):
                fr.check_out(ROOT / d / "flagged.html", ROOT)
        self.assertEqual(fr.check_out(fr.DEFAULT_OUT, ROOT), fr.DEFAULT_OUT.resolve())

    def test_default_output_is_ignored_by_git(self):
        ignore = (ROOT / ".gitignore").read_text().splitlines()
        self.assertIn("/release/review/", ignore)

    def test_cli_writes_the_sheet(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "sheet.html"
            rc = fr.main(["sheet", "--db", str(DB), "--date", DATE, "--pages", "diary55", "--out", str(out)])
            self.assertEqual(rc, 0)
            self.assertIn('data-page="diary55"', out.read_text())
            self.assertEqual(fr.main(["sheet", "--date", DATE, "--out", str(ROOT / "site" / "x.html")]), 64)
            self.assertEqual(fr.main(["report", "--date", "1 Dec"]), 64)
            self.assertFalse((ROOT / "site" / "x.html").exists())


if __name__ == "__main__":
    unittest.main()
