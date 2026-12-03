"""Deposit packages (journal-handwritten-web #270): tools/deposit.py.

Builds real bundles from this repository's record into temporary folders; nothing is uploaded.
"""
import csv
import hashlib
import io
import json
import re
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import deposit as D  # noqa: E402
import facsimile_post as fp  # noqa: E402


sys.path.insert(0, str(Path(__file__).resolve().parent))
import posted_isolation  # noqa: E402


def setUpModule():
    posted_isolation.isolate()   # these tests were written for an empty posting log (#253)


def tearDownModule():
    posted_isolation.restore()

PAGE, DATE = "diary1", "2026-12-02"
FILLED = {"creator": "Test Creator", "license": "cc-by-4.0",
          "license_url": "https://creativecommons.org/licenses/by/4.0/", "site_url": "https://example.org/sub/"}


def quiet(fn, *a, **k):
    with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()):
        code = fn(*a, **k)
    return code, out.getvalue()


def write_bundle(d: Path, files: dict) -> Path:
    d.mkdir(parents=True, exist_ok=True)
    for n, b in files.items():
        (d / n).write_bytes(b)
    return d


class BundleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inp = fp.Inputs(ROOT)
        cls.settings = D.load_settings(ROOT)
        cls.files = D.bundle_files(cls.inp, PAGE, DATE, cls.settings)
        cls.vf = cls.inp.vf(PAGE)

    def test_files(self):
        self.assertEqual(sorted(self.files), sorted((f"{self.vf}.jpg", D.MANIFEST) + D.FILES))

    def test_scan_is_the_repository_master_byte_for_byte(self):
        master = (ROOT / "site" / "img" / "p" / f"{PAGE}.jpg").read_bytes()
        self.assertEqual(self.files[f"{self.vf}.jpg"], master)
        card = json.loads(self.files["card.json"])
        self.assertEqual(card["object"]["fixity"], "sha256:" + hashlib.sha256(master).hexdigest()[:16])

    def test_card_is_build_card_dated_by_the_release(self):
        scan = self.inp.scan_path(PAGE)
        with Image.open(scan) as im:
            card = fp.build_card(self.inp, PAGE, DATE, scan.read_bytes(), im.convert("RGB"))
        self.assertEqual(json.loads(self.files["card.json"]), json.loads(json.dumps(fp.card_record(card))))
        text = self.files["card.txt"].decode()
        self.assertEqual(text, "\n\n".join("\n".join(f"{k}  {v}" for k, v in card[d]) for d in fp.DOMAINS) + "\n")
        self.assertIn(f"entered  {DATE}", text)
        self.assertIn(f"rev.date  {DATE}", text)
        self.assertEqual(self.files["id.txt"].decode(), self.vf + "\n")

    def test_manifest_lists_every_other_file(self):
        lines = self.files[D.MANIFEST].decode().splitlines()
        listed = {l.split("  ", 1)[1]: l.split("  ", 1)[0] for l in lines}
        self.assertEqual(set(listed), set(self.files) - {D.MANIFEST})
        for n, digest in listed.items():
            self.assertEqual(hashlib.sha256(self.files[n]).hexdigest(), digest)
        self.assertEqual(lines, sorted(lines, key=lambda l: l.split("  ", 1)[1]))

    def test_deterministic(self):
        again = D.bundle_files(fp.Inputs(ROOT), PAGE, DATE, D.load_settings(ROOT))
        self.assertEqual(again, self.files)
        self.assertEqual(D.zip_bytes(self.vf, again), D.zip_bytes(self.vf, self.files))

    def test_zip(self):
        z = zipfile.ZipFile(io.BytesIO(D.zip_bytes(self.vf, self.files)))
        self.assertEqual(sorted(z.namelist()), sorted(f"{self.vf}/{n}" for n in self.files))
        for info in z.infolist():
            self.assertEqual(info.date_time, D.ZIP_TIME)
            self.assertEqual(z.read(info), self.files[info.filename.split("/", 1)[1]])

    def test_unset_settings_stay_unset(self):
        meta = json.loads(self.files["zenodo.json"])["metadata"]
        self.assertIsNone(meta["creators"])
        self.assertIsNone(meta["license"])
        self.assertEqual(meta["related_identifiers"], [])
        row = next(csv.DictReader(io.StringIO(self.files["internetarchive.csv"].decode())))
        self.assertEqual((row["creator"], row["licenseurl"], row["source"]), ("", "", ""))
        with tempfile.TemporaryDirectory() as t:
            problems = D.check(write_bundle(Path(t) / self.vf, self.files))
        self.assertEqual(sorted(problems), sorted([
            "zenodo.json: creators is not set (release/deposit/settings.json)",
            "zenodo.json: license is not set (release/deposit/settings.json)",
            "internetarchive.csv: creator is not set (release/deposit/settings.json)",
            "internetarchive.csv: licenseurl is not set (release/deposit/settings.json)",
            "internetarchive.csv: source is not set (release/deposit/settings.json)",
            "zenodo.json: related_identifiers is not set (release/deposit/settings.json)"]))

    def test_an_upload_sheet_without_a_file_column_is_reported(self):
        # CodeRabbit 4777322740: a sheet whose header lacks "file" is malformed, not a KeyError
        with tempfile.TemporaryDirectory() as t:
            d = write_bundle(Path(t) / self.vf, self.files)
            (d / "internetarchive.csv").write_text("creator,licenseurl,source\na,b,c\n")
            problems = D.check(d)
        self.assertIn("internetarchive.csv: malformed metadata (no file column)", problems)

    def test_an_unset_site_address_alone_fails_the_check(self):
        # Codex 4756935698 (#271): creator and licence filled, site address left unset, is not OK
        files = D.bundle_files(self.inp, PAGE, DATE, dict(self.settings, **dict(FILLED, site_url=None)))
        with tempfile.TemporaryDirectory() as t:
            problems = D.check(write_bundle(Path(t) / self.vf, files))
        self.assertEqual(sorted(problems), sorted([
            "internetarchive.csv: source is not set (release/deposit/settings.json)",
            "zenodo.json: related_identifiers is not set (release/deposit/settings.json)"]))

    def test_filled_settings(self):
        files = D.bundle_files(self.inp, PAGE, DATE, dict(self.settings, **FILLED))
        meta = json.loads(files["zenodo.json"])["metadata"]
        self.assertEqual(meta["creators"], [{"name": "Test Creator"}])
        self.assertEqual(meta["license"], "cc-by-4.0")
        self.assertEqual(meta["publication_date"], DATE)
        self.assertEqual(meta["upload_type"], "image")
        self.assertEqual(meta["related_identifiers"],
                         [{"identifier": f"https://example.org/sub/id/{self.vf}", "relation": "isIdenticalTo",
                           "resource_type": "image"}])
        self.assertEqual(meta["keywords"], ["manuscript", "handwriting", "notebook", "archive", "inkonpaper"])
        self.assertTrue(meta["description"].startswith("<pre>domain  object\n"))
        rows = list(csv.DictReader(io.StringIO(files["internetarchive.csv"].decode())))
        self.assertEqual({r["identifier"] for r in rows}, {f"versforms-{self.vf}"})
        self.assertEqual([r["file"] for r in rows], [f"{self.vf}.jpg", "card.json", "card.txt", "id.txt", "README.txt",
                                                       "zenodo.json", "internetarchive.csv", D.MANIFEST])
        self.assertEqual(rows[0]["licenseurl"], FILLED["license_url"])
        self.assertEqual(rows[0]["date"], DATE)
        self.assertIn(f"https://example.org/sub/id/{self.vf}", files["README.txt"].decode())
        with tempfile.TemporaryDirectory() as t:
            d = write_bundle(Path(t) / self.vf, files)
            self.assertEqual(D.check(d), [])
            (d / "card.txt").write_bytes(b"changed\n")
            (d / "extra.txt").write_bytes(b"x")
            problems = D.check(d)
            self.assertIn("card.txt: SHA-256 differs from the manifest", problems)
            self.assertIn("extra.txt: not in the manifest", problems)
            (d / f"{self.vf}.jpg").unlink()
            self.assertIn(f"{self.vf}.jpg: listed but missing", D.check(d))

    def test_malformed_metadata_is_reported(self):
        with tempfile.TemporaryDirectory() as t:
            d = write_bundle(Path(t) / self.vf, self.files)
            (d / "card.json").write_text("{")
            (d / "zenodo.json").write_text("null")
            problems = D.check(d)
        self.assertIn("card.json: malformed metadata", problems)
        self.assertIn("zenodo.json: malformed metadata", problems)

    def test_metadata_that_is_not_an_object_is_reported(self):
        # a "metadata" that is a list or a string is malformed, not a crash
        for value in ([], ["creators"], "creators", 3):
            with tempfile.TemporaryDirectory() as t:
                d = write_bundle(Path(t) / self.vf, self.files)
                (d / "zenodo.json").write_text(json.dumps({"metadata": value}))
                problems = D.check(d)
            self.assertIn("zenodo.json: malformed metadata", problems, value)

    def test_every_tag_reaches_both_deposit_formats(self):
        # the five tags derived from the record (#253): the Internet Archive sheet keeps all five
        from PIL import Image
        scan = self.inp.scan_path("diary16")
        with Image.open(scan) as im:
            card = fp.build_card(self.inp, "diary16", DATE, scan.read_bytes(), im.convert("RGB"))
        tags = fp.tags_for(self.inp.set, card)
        self.assertEqual(len(tags), 5)
        files = D.bundle_files(self.inp, "diary16", DATE, dict(self.settings, **FILLED))
        words = [t.lstrip("#") for t in tags]
        self.assertEqual(json.loads(files["zenodo.json"])["metadata"]["keywords"], words)
        row = next(csv.DictReader(io.StringIO(files["internetarchive.csv"].decode())))
        self.assertEqual([row[f"subject[{i}]"] for i in range(5)], words)
        with self.assertRaises(D.Refused):
            D.ia_sheet(self.vf, DATE, {}, self.settings, ["#a"] * 6, [])

    def test_readme_is_plain_technical_text(self):
        text = self.files["README.txt"].decode()
        self.assertTrue(text.startswith(self.vf + "\n"))
        self.assertNotIn(str(ROOT), text)
        self.assertNotRegex(text, r"/Users/|/Volumes/|/home/")
        for n in self.files:
            if n != D.MANIFEST:
                self.assertIn(n, text)

    def test_refusals(self):
        with self.assertRaises(D.Refused):
            D.bundle_files(self.inp, "no-such-page", DATE, self.settings)
        with self.assertRaises(D.Refused):
            D.bundle_files(self.inp, PAGE, "not-a-date", self.settings)


class CommandTest(unittest.TestCase):
    def test_build_check_and_rebuild_are_identical(self):
        with tempfile.TemporaryDirectory() as t:
            code, out = quiet(D.main, ["build", "--page", PAGE, "--date", DATE, "--out", t])
            self.assertEqual(code, 0)
            self.assertIn("nothing was uploaded", out)
            vf = fp.Inputs(ROOT).vf(PAGE)
            d = Path(t) / DATE / vf
            first = {p.name: p.read_bytes() for p in d.iterdir()}
            z1 = (Path(t) / DATE / f"{vf}.zip").read_bytes()
            (d / "stale.txt").write_bytes(b"x")
            self.assertEqual(quiet(D.main, ["build", "--page", PAGE, "--date", DATE, "--out", t])[0], 0)
            self.assertEqual({p.name: p.read_bytes() for p in d.iterdir()}, first, "a rebuild clears strays")
            self.assertEqual((Path(t) / DATE / f"{vf}.zip").read_bytes(), z1)
            code, out = quiet(D.main, ["check", str(d)])
            self.assertEqual(code, 1 if D.missing_settings(D.load_settings(ROOT)) else 0)

    def test_usage_and_refusals(self):
        self.assertEqual(quiet(D.main, [])[0], 64)
        self.assertEqual(quiet(D.main, ["nope"])[0], 64)
        posted = D.released(ROOT)
        unposted = next(p for p in fp.Inputs(ROOT).order if p not in posted)
        self.assertEqual(quiet(D.main, ["build", "--page", unposted, "--out", "/nonexistent-never-written"])[0], 2)
        self.assertEqual(quiet(D.main, ["build", "--page", "no-such-page", "--date", DATE, "--out",
                                        tempfile.gettempdir() + "/deposit-unused"])[0], 2)
        code, out = quiet(D.main, ["missing"])
        self.assertEqual(code, 0)

    def test_released_reads_posted_json(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "release" / "facsimile"
            p.mkdir(parents=True)
            (p / "posted.json").write_text(json.dumps({"posted": {"diary1": "2026-12-01", "diary2": {"date": "2026-12-02"}}}))
            self.assertEqual(D.released(t), {"diary1": "2026-12-01", "diary2": "2026-12-02"})
            (p / "posted.json").write_text(json.dumps({"posted": {}}))
            self.assertEqual(D.released(t), {})

    def test_default_builds_the_posted_pages_only(self):
        with tempfile.TemporaryDirectory() as t:
            code, out = quiet(D.main, ["build", "--out", t])
            self.assertEqual(code, 0)
            built = sorted(p.name for p in Path(t).glob("*/vf-*") if p.is_dir())
            inp = fp.Inputs(ROOT)
            self.assertEqual(built, sorted(inp.vf(p) for p in D.released(ROOT)))


class PolicyTest(unittest.TestCase):
    def test_no_network_and_no_upload(self):
        src = (ROOT / "tools" / "deposit.py").read_text(encoding="utf-8")
        for mod in ("urllib", "requests", "http.client", "socket", "subprocess", "internetarchive"):
            self.assertIsNone(re.search(rf"^\s*(import|from)\s+{re.escape(mod)}\b", src, re.M), mod)

    def test_settings_file_names_every_author_field(self):
        doc = json.loads((ROOT / D.SETTINGS).read_text(encoding="utf-8"))
        for k in D.AUTHOR_FIELDS:
            self.assertIn(k, doc)

    def test_bundles_are_git_ignored(self):
        self.assertIn("/release/deposits/", (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines())


if __name__ == "__main__":
    unittest.main()
