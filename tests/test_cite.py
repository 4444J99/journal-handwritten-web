"""tools/cite.py: the citation record of the released pieces in a public build (journal-handwritten-web #394).

Synthetic fixtures only: tests/test_feeds.py's fixture (invented pieces, no poem text). It releases p001
and p003 and leaves p002, p004, p006 and p007 unreleased; p006 carries a production date and a ledger
date although it is not in the release list. Every unreleased piece must be absent from the record.
The record written by a build is then read by site/cite-layer.mjs in node, so the two halves agree.

    python3 -m unittest tests.test_cite -v
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(TESTS))
import build_public  # noqa: E402
import cite  # noqa: E402
import feeds  # noqa: E402
import public_guard  # noqa: E402
from test_feeds import BASE, RELEASED, UNRELEASED, make_fixture  # noqa: E402


def bound(date):
    return {"date": date, "rule": "fixture", "evidence": ([{"source": "set", "ref": "fixture", "value": "fixture", "basis": None}]
                                                          if date else [])}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="cite-"))
        self.root = self.tmp / "private"
        make_fixture(self.root)
        j = json.loads((self.root / "site/data/j.json").read_text())
        self.pieces = {p["id"]: p for p in j["pieces"]}
        # version identifiers for p001 only, so p003's versions show the registry's absence
        reg_path = self.root / "site/data/ids.json"
        reg = json.loads(reg_path.read_text())
        for i, v in enumerate(self.pieces["p001"]["V"]):
            reg["ids"][f"vf-p001.{i + 1}"] = {"kind": "version", "native": v["id"], "piece": "vf-p001",
                                              "href": f"/#piece/p001/{v['id']}"}
        reg_path.write_text(json.dumps(reg))
        p001_versions = [{"versionId": v["id"], "earliest": bound("2014-01-01"), "latest": bound("2015-12-31"),
                          "state": "range"} for v in self.pieces["p001"]["V"]]
        p001_versions[0].update(earliest=bound("2014-06-14"), latest=bound("2014-06-14"), state="day")
        dates = {"format": "versforms-dates", "formatVersion": 1, "pieces": [
            {"pieceId": "p001", "earliest": bound("2014-01-01"), "latest": bound("2015-12-31"), "state": "range",
             "versions": p001_versions},
            {"pieceId": "p003", "earliest": bound(None), "latest": bound("2016-03-01"), "state": "open", "versions": []},
            {"pieceId": "p006", "earliest": bound("2013-01-01"), "latest": bound("2013-02-01"), "state": "range", "versions": []},
        ]}
        (self.root / "site/data/dates.json").write_text(json.dumps(dates))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def build(self, out="pub", want=None, **kw):
        out = self.tmp / out
        want = list(RELEASED if want is None else want)
        res = build_public.build(out, want, site=self.root / "site", rename_fonts=False, **kw)
        return out, res


class BuildTests(Base):
    def test_only_released_pieces_are_in_the_record(self):
        shutil.copy2(ROOT / "site/cite-layer.mjs", self.root / "site/cite-layer.mjs")  # the fixture site has no reader modules
        shutil.copy2(ROOT / "site/reader-coords.js", self.root / "site/reader-coords.js")  # cite-layer.mjs names it; the build ships it
        out, res = self.build()
        self.assertEqual(res["cite"], {"file": "data/cite.json", "pieces": ["p001", "p003"]})
        text = (out / "data/cite.json").read_text(encoding="utf-8")
        for pid in UNRELEASED:
            self.assertNotIn(pid, text)
        self.assertNotIn("SENTINEL", text)  # no poem text
        self.assertNotIn("2013-", text)  # p006's dates are not carried
        self.assertTrue((out / "cite-layer.mjs").is_file())
        self.assertEqual((out / "cite-layer.mjs").read_bytes(), (ROOT / "site/cite-layer.mjs").read_bytes())

    def test_record_fields(self):
        out, _ = self.build()
        doc = json.loads((out / "data/cite.json").read_text(encoding="utf-8"))
        self.assertEqual((doc["format"], doc["formatVersion"], doc["site"], doc["base"], doc["credit"]),
                         ("versforms-cite", 1, "versforms", BASE, feeds.AUTHOR))
        pub = json.loads((out / "data/j.json").read_text())
        p001 = doc["pieces"][0]
        self.assertEqual(p001["pieceId"], "p001")
        self.assertEqual(p001["vf"], "vf-p001")
        published = next(p for p in pub["pieces"] if p["id"] == "p001")["V"]
        self.assertEqual([v["versionId"] for v in p001["versions"]], [v["id"] for v in published])
        for v in p001["versions"]:
            n = [x["id"] for x in self.pieces["p001"]["V"]].index(v["versionId"]) + 1
            self.assertEqual(v["vf"], f"vf-p001.{n}")
            self.assertEqual(v["address"], f"/#piece/p001/{v['versionId']}")
        first = self.pieces["p001"]["V"][0]["id"]
        for v in p001["versions"]:
            want = ("2014-06-14", "2014-06-14", "day") if v["versionId"] == first else ("2014-01-01", "2015-12-31", "range")
            self.assertEqual((v["earliest"], v["latest"], v["state"]), want)
        # p003: no version in dates.json, so the piece's own range; open where it is open; no version identifier
        for v in doc["pieces"][1]["versions"]:
            self.assertEqual((v["vf"], v["earliest"], v["latest"], v["state"]), (None, None, "2016-03-01", "open"))

    def test_no_dates_file_leaves_every_range_open(self):
        (self.root / "site/data/dates.json").unlink()
        out, _ = self.build()
        doc = json.loads((out / "data/cite.json").read_text(encoding="utf-8"))
        for p in doc["pieces"]:
            for v in p["versions"]:
                self.assertEqual((v["earliest"], v["latest"], v["state"]), (None, None, "open"))

    def test_same_inputs_same_bytes(self):
        a, _ = self.build("a")
        b, _ = self.build("b")
        self.assertEqual((a / "data/cite.json").read_bytes(), (b / "data/cite.json").read_bytes())
        before = (a / "data/cite.json").read_bytes()
        self.assertEqual(cite.main([str(a), "--root", str(self.root)]), 0)
        self.assertEqual((a / "data/cite.json").read_bytes(), before)

    def test_base_url_is_the_builds(self):
        out, _ = self.build(feed_base="https://example.test/")
        self.assertEqual(json.loads((out / "data/cite.json").read_text())["base"], "https://example.test")

    def test_empty_release_writes_nothing(self):
        out, res = self.build(want=[])
        self.assertIsNone(res["cite"])
        self.assertFalse((out / "data/cite.json").exists())
        self.assertEqual(cite.main([str(out)]), 2)

    def test_recorded_credit(self):
        notes = self.root / "studio/notes.html"
        notes.write_text('<input id="credit" required value="A. Fixture">')
        out, _ = self.build()
        self.assertEqual(json.loads((out / "data/cite.json").read_text())["credit"], "A. Fixture")
        notes.write_text('<input id="credit" value="">')
        with self.assertRaises(cite.CiteError):
            cite.recorded_credit(self.root)

    def test_bad_dates_or_base_stop(self):
        pub = {"pieces": []}
        with self.assertRaises(cite.CiteError):
            cite.document(pub, {}, None, "A", "not a url")
        with self.assertRaises(cite.CiteError):
            cite.document(pub, {}, None, " ", BASE)
        bad = {"pieces": [{"pieceId": "p001", "earliest": {"date": "2014-1-1"}, "latest": {"date": None}, "versions": []}]}
        with self.assertRaises(cite.CiteError):
            cite.date_index(bad)


class RealRepositoryTests(unittest.TestCase):
    def test_recorded_credit_is_the_studio_credit_field(self):
        self.assertEqual(cite.recorded_credit(ROOT), public_guard.recorded_credit(ROOT))

    def test_source_record_is_in_step_and_lists_nothing(self):
        path = ROOT / cite.SOURCE_FILE
        self.assertEqual(path.read_text(encoding="utf-8"), cite.source_text(ROOT),
                         "run python3 tools/cite.py --source --write, then python3 tools/check.py --write")
        doc = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(doc["pieces"], [])
        self.assertEqual(cite.main(["--source"]), 0)

    def test_real_dates_file_is_readable(self):
        pieces, versions = cite.date_index(json.loads((ROOT / cite.DATES).read_text(encoding="utf-8")))
        self.assertTrue(pieces)
        self.assertTrue(versions)


@unittest.skipUnless(shutil.which("node"), "node is not on PATH")
class ReaderAgreesTests(Base):
    def test_reader_module_accepts_the_built_record_and_cites_it(self):
        out, _ = self.build()
        first = self.pieces["p001"]["V"][0]["id"]
        script = (
            "import {readFileSync} from 'node:fs';"
            f"const m = await import({json.dumps((ROOT / 'site/cite-layer.mjs').as_uri())});"
            "const {record, errors} = m.validateCite(JSON.parse(readFileSync(process.argv[1], 'utf8')));"
            "const one = m.citation(record, {pieceId: 'p001', versionId: process.argv[2], address: 'L02', accessed: '2026-12-01'});"
            "const no = m.citation(record, {pieceId: 'p002', versionId: 'p002-0', address: null, accessed: '2026-12-01'});"
            "console.log(JSON.stringify({errors, pieces: [...record.pieces.keys()], one, no}));"
        )
        r = subprocess.run(["node", "--input-type=module", "-e", script, str(out / "data/cite.json"), first],
                           capture_output=True, text=True, check=True)
        got = json.loads(r.stdout)
        self.assertEqual(got["errors"], [])
        self.assertEqual(got["pieces"], ["p001", "p003"])
        self.assertEqual(got["no"], {"ok": False, "reason": "not released"})
        self.assertEqual(got["one"]["prose"],
                         f"{feeds.AUTHOR}. vf-p001, version vf-p001.1. Date of writing: 2014-06-14. versforms. "
                         f"{BASE}/#piece/p001/{first}/L02 (coordinate L02). Accessed 2026-12-01.")
        self.assertIn("  date = {2014-06-14},\n", got["one"]["biblatex"])


if __name__ == "__main__":
    unittest.main()
