"""Flagged-page facts and the private review sheet (journal-handwritten-web #225)."""
import json
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import facsimile_post as fp  # noqa: E402
import flagged_review as fr  # noqa: E402
import no_rulings  # noqa: E402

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

    def test_gate_is_the_four_checks_and_people_fails_without_a_decision(self):
        with no_rulings.patch():
            unruled = fr.report(fp.Inputs(ROOT, DB), DATE, SAMPLE)
        for pg in unruled["pages"]:
            names = [c["name"] for c in pg["gate"]["checks"]]
            self.assertEqual(names, ["exposure", "people", "metadata", "caption"])
            people = pg["gate"]["checks"][1]
            self.assertIsNone(pg["decision"])
            self.assertFalse(people["pass"])
            self.assertFalse(pg["gate"]["pass"])
            # the trial package's slides are always stripped
            self.assertTrue(pg["gate"]["checks"][2]["pass"])

    def test_standing_ruling_passes_the_people_check(self):
        for pg in self.rep["pages"]:
            self.assertEqual((pg["decision"], pg["ruling"]), (None, True))
            self.assertTrue(pg["gate"]["checks"][1]["pass"])

    def test_public_decision_is_read_from_the_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "db"
            shutil.copytree(DB, db)
            (db / "decisions" / "vis-diary55.json").write_text(json.dumps({"choice": "public"}))
            with no_rulings.patch():
                rep = fr.report(fp.Inputs(ROOT, db), DATE, ["diary55"])
        pg = rep["pages"][0]
        self.assertEqual(pg["decision"], "public")
        self.assertTrue(pg["gate"]["checks"][1]["pass"])

    def test_a_recorded_private_choice_beats_the_standing_ruling(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "db"
            shutil.copytree(DB, db)
            (db / "decisions" / "vis-diary55.json").write_text(json.dumps({"choice": "private"}))
            rep = fr.report(fp.Inputs(ROOT, db), DATE, ["diary55"])
        pg = rep["pages"][0]
        self.assertEqual(pg["decision"], "private")
        self.assertFalse(pg["gate"]["checks"][1]["pass"])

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


def write_choices(path: Path, choices: dict, **extra) -> Path:
    path.write_text(json.dumps({"tool": fr.TOOL_VERSION, "sheet": "fixture", "choices": choices, **extra}))
    return path


def all_null(inp) -> dict:
    return {p: None for p in fr.flagged_pages(inp)}


AT = "2026-12-02T12:00:00.000Z"


class Apply(unittest.TestCase):
    """The step after the sheet: the author's choices into a Studio import pack (#452)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        # A fixture export: the delta export plus an existing note on one key and one choice already stored.
        cls.db = cls.dir / "db"
        shutil.copytree(DB, cls.db)
        (cls.db / "decisions" / "vis-diary4a.json").write_text(
            json.dumps({"choice": "later", "note": "fixture note", "at": "2026-11-01T00:00:00.000Z"}))
        (cls.db / "decisions" / "vis-diary19.json").write_text(
            json.dumps({"choice": "public", "note": "", "at": "2026-11-01T00:00:00.000Z"}))
        cls.inp = fp.Inputs(ROOT, cls.db)
        c = all_null(cls.inp)
        c.update({"diary19": "post", "diary37": "post", "diary4a": "withhold", "diary55": "remove"})
        cls.choices = write_choices(cls.dir / "choices.json", c)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_main(self, *args):
        return fr.main(["apply", str(args[0]), "--db", str(self.db), "--at", AT, *args[1:]])

    def test_exact_decision_documents(self):
        res = fr.apply(self.inp, self.choices, AT, files=[])
        self.assertEqual(res["docs"], {
            "vis-diary4a": {"choice": "private", "note": "fixture note", "at": AT},
            "vis-diary37": {"choice": "public", "note": "", "at": AT},
            "vis-diary37-spread": {"choice": "public", "note": "", "at": AT},
            "vis-diary55": {"choice": "private", "note": "", "at": AT},
        })
        acts = {r["key"]: r["action"] for r in res["rows"]}
        # the ruling already implies "public" for diary37; the author's own choice is still written
        self.assertEqual(self.inp.db["decisions"]["vis-diary37"], {"choice": "public", "by": "ruling"})
        self.assertEqual(acts["vis-diary37"], "write")
        self.assertIsNone({r["key"]: r["was"] for r in res["rows"]}["vis-diary37"])
        self.assertEqual(acts["vis-diary19"], "unchanged")
        self.assertEqual(acts["vis-diary4a"], "replace")
        self.assertEqual(acts["vis-diary55"], "write")

    def test_null_pages_produce_nothing(self):
        res = fr.apply(self.inp, write_choices(self.dir / "nulls.json", all_null(self.inp)), AT, files=[])
        self.assertEqual(res["docs"], {})
        self.assertEqual(res["rows"], [])
        self.assertEqual(res["plan"], [])
        self.assertEqual(res["summary"]["counts"], {"post": 0, "withhold": 0, "remove": 0, "null": 32})

    def test_summary(self):
        # an empty release list: a posted page is done, not held, and diary37 has since been posted
        with no_rulings.patch(), mock.patch.object(fp, "posted_pages", return_value={}):
            inp = fp.Inputs(ROOT, self.db)
            s = fr.apply(inp, self.choices, AT, files=[])["summary"]
        self.assertEqual(s["counts"], {"post": 2, "withhold": 1, "remove": 1, "null": 28})
        self.assertEqual(s["queue"], {"release": ["diary19", "diary37"], "hold": ["diary4a"], "skip": ["diary55"]})
        self.assertEqual(s["not_in_file"], [])
        # read with the pack in place, through the queue's own pre-gate check (facsimile_post.before_gate)
        # diary19 is ruled public (vis-diary19), which lifts the flagged-page hold
        self.assertEqual(sorted(s["still_held"]), ["diary37"])
        self.assertTrue(any(w.startswith("copied passage") for w in s["still_held"]["diary37"]))
        # each reason once: before_gate already returns the copied-passage hold of a page ruled public
        self.assertEqual(len(s["still_held"]["diary37"]), len(set(s["still_held"]["diary37"])))
        # the export is left as it was
        self.assertNotIn("vis-diary37", inp.db["decisions"])

    def test_summary_under_the_standing_ruling(self):
        s = fr.apply(self.inp, self.choices, AT, files=[])["summary"]
        self.assertEqual(s["counts"], {"post": 2, "withhold": 1, "remove": 1, "null": 28})
        self.assertEqual(s["queue"], {"release": ["diary19", "diary37"], "hold": ["diary4a"], "skip": ["diary55"]})
        self.assertEqual(s["still_held"], {})
        # the export is left as it was
        self.assertFalse((self.db / "decisions" / "vis-diary37.json").exists())

    def test_a_withdrawn_page_keeps_its_note_and_a_page_up_now_has_none(self):
        with mock.patch.object(fp, "posted_pages", return_value={"diary19": "2026-12-12", "diary37": "withdrawn 2026-12-13"}):
            s = fr.apply(self.inp, self.choices, AT, files=[])["summary"]
        self.assertNotIn("diary19", s["still_held"])
        self.assertEqual(s["still_held"]["diary37"], ["withdrawn 2026-12-13"])

    def test_the_gate_reads_the_pack_as_the_choice(self):
        # without the ruling, so that only the pack can make diary37 public
        with no_rulings.patch():
            inp = fp.Inputs(ROOT, self.db)
            res = fr.apply(inp, self.choices, AT, files=[])
        flagged = inp.flagged
        self.assertFalse(fp.gate.check_people("diary37", flagged, inp.db["decisions"])[0])
        decisions = {**inp.db["decisions"], **res["docs"]}
        self.assertTrue(fp.gate.check_people("diary37", flagged, decisions)[0])
        self.assertTrue(fp.gate.check_people("diary19", flagged, decisions)[0])
        self.assertFalse(fp.gate.check_people("diary4a", flagged, decisions)[0])
        self.assertFalse(fp.gate.check_people("diary55", flagged, decisions)[0])

    def test_invalid_files_exit_2(self):
        cases = {
            "unknown": {"diary999": "post"},
            "not-flagged": {"diary1": "post"},
            "bad-value": {"diary55": "public"},
            "bad-type": {"diary55": True},
        }
        for name, c in cases.items():
            with self.subTest(name):
                self.assertEqual(self.run_main(write_choices(self.dir / f"{name}.json", c)), 2)
        (self.dir / "nochoices.json").write_text("{}")
        self.assertEqual(self.run_main(self.dir / "nochoices.json"), 2)
        (self.dir / "broken.json").write_text("{")
        self.assertEqual(self.run_main(self.dir / "broken.json"), 2)
        with self.assertRaisesRegex(fr.Invalid, "diary1: not a flagged page"):
            fr.load_choices(self.dir / "not-flagged.json", self.inp)

    def test_dry_run_writes_nothing(self):
        out = self.dir / "dry-pack"
        self.assertEqual(self.run_main(self.choices, "--out", str(out)), 0)
        self.assertFalse(out.exists())

    def test_write_writes_only_the_pack(self):
        out = self.dir / "pack"
        before = sorted(p for p in self.dir.rglob("*"))
        self.assertEqual(self.run_main(self.choices, "--out", str(out), "--write"), 0)
        after = sorted(p for p in self.dir.rglob("*"))
        new = [p.relative_to(out).as_posix() for p in after if p not in before and p != out]
        self.assertTrue(all(p == out or out in p.parents for p in after if p not in before))
        self.assertEqual(sorted(new), sorted(["decisions", "decisions/vis-diary4a.json", "decisions/vis-diary37.json",
                                              "decisions/vis-diary37-spread.json", "decisions/vis-diary55.json",
                                              fr.PLAN_FILE]))
        self.assertEqual(json.loads((out / "decisions" / "vis-diary55.json").read_text()),
                         {"choice": "private", "note": "", "at": AT})
        self.assertIn("site/img/p/diary55.jpg", (out / fr.PLAN_FILE).read_text())
        # a second write refuses a folder that is not empty
        self.assertEqual(self.run_main(self.choices, "--out", str(out), "--write"), 64)

    def test_pack_is_what_the_studio_import_reads(self):
        out = self.dir / "pack-import"
        self.assertEqual(self.run_main(self.choices, "--out", str(out), "--write"), 0)
        sys.path.insert(0, str(ROOT / "studio-cf"))
        import import_export  # noqa: E402
        docs, rejects = import_export.scan(out)
        self.assertEqual(rejects, [])
        self.assertEqual(sorted(docs["decisions"]), ["vis-diary37", "vis-diary37-spread", "vis-diary4a", "vis-diary55"])

    def test_refuses_published_folders(self):
        for d in ("site", "studio", "studio-cf", "playground", "release/posts"):
            with self.subTest(d):
                target = ROOT / d / "flagged-pack"
                self.assertEqual(self.run_main(self.choices, "--out", str(target), "--write"), 64)
                self.assertFalse(target.exists())
        self.assertEqual(fr.check_pack_out(fr.DEFAULT_PACK, ROOT), fr.DEFAULT_PACK.resolve())

    def test_removal_plan_lists_the_known_paths(self):
        plan = fr.removal_plan(self.inp, ["diary55"])
        self.assertEqual(len(plan), 1)
        pg = plan[0]
        self.assertEqual(pg["facing"], ["diary55a"])
        for f in ("site/img/p/diary55.jpg", "site/img/i/diary55.jpg", "site/img/m/diary55.jpg",
                  "studio/img/thumbs/diary55.jpg", "manifest/site/img/p/diary55.jpg.sha256",
                  "manifest/studio/img/thumbs/diary55.jpg.sha256"):
            self.assertIn(f, pg["files"])
        for f in ("site/data/j.json", "images-sizes.json", "images-crops.json",
                  "source/scan-inventory.json", "source/canonical.json", "studio/data/review.json"):
            self.assertIn(f, pg["entries"])
        self.assertFalse([f for f in pg["files"] if "diary55a" in f])
        self.assertTrue(set(pg["files"]).isdisjoint(pg["entries"]))
        text = fr.plan_text(plan)
        self.assertIn("history", text)
        self.assertIn("nothing has been deleted", text)

    def test_removal_plan_on_a_fixture_tree(self):
        root = self.dir / "tree"
        for rel, data in {"site/img/p/pg1.jpg": b"\xff\xd8\0\0", "site/img/p/pg1a.jpg": b"\xff\xd8\0\0",
                          "manifest/site/img/p/pg1.jpg.sha256": b"x  site/img/p/pg1.jpg\n",
                          "site/data/j.json": b'{"pages":["pg1","pg1a"]}', "notes.md": b"pg1a only",
                          ".git/objects/pg1": b"pg1"}.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_bytes(data)
        files = fr.tracked_files(root)
        self.assertNotIn(".git/objects/pg1", files)
        inp = fp.Inputs.__new__(fp.Inputs)
        inp.root, inp.order, inp.pages = root, ["pg1", "pg1a"], {"pg1": {}, "pg1a": {}}
        inp.vf = lambda p: "vf-x"
        pg = fr.removal_plan(inp, ["pg1"], files)[0]
        self.assertEqual(pg["files"], ["manifest/site/img/p/pg1.jpg.sha256", "site/img/p/pg1.jpg"])
        self.assertEqual(pg["entries"], ["site/data/j.json"])

    def test_nothing_is_ever_deleted(self):
        tracked = fr.tracked_files(ROOT)
        snap = {f: (ROOT / f).stat().st_mtime_ns for f in tracked if "diary55" in f}
        self.assertTrue(snap)
        out = self.dir / "pack-nodelete"
        self.assertEqual(self.run_main(self.choices, "--out", str(out), "--write"), 0)
        self.assertEqual({f: (ROOT / f).stat().st_mtime_ns for f in snap}, snap)
        self.assertEqual(fr.tracked_files(ROOT), tracked)
        src = (ROOT / "tools" / "flagged_review.py").read_text()
        for call in ("unlink(", "rmtree(", "os.remove(", "rmdir(", "git rm"):
            self.assertNotIn(call, src)


if __name__ == "__main__":
    unittest.main()
