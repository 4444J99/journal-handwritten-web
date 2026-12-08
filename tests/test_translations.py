"""tools/translations.py: contributor files, validation and the reader sidecar
(journal-handwritten-web #227).

Every translation here is an obvious placeholder in tests/fixtures/translations
(language ``zxx``, "no linguistic content"; text ``[placeholder L01]``). The
real repository's source/translations/ and site/data/translations.json are only
read, never written.
"""
import copy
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
import translations as T  # noqa: E402
import variorum_ast  # noqa: E402

FIXTURES = TESTS / "fixtures" / "translations"
VERSION = "p001-diary1-0"
LITERAL = FIXTURES / VERSION / f"{VERSION}.zxx.literal.placeholder.json"
CREATIVE = FIXTURES / VERSION / f"{VERSION}.zxx.creative.placeholder.json"
CANONICAL, READER = T.load_repo(ROOT)
CURRENT_FP = T.binding(READER, "p001", VERSION)


def fixture(path):
    """A fixture record bound to the current source (the fixture file records the
    fingerprint at the time it was written; a later reading change must not turn
    every shape test into a staleness test)."""
    rec = json.loads(path.read_text(encoding="utf-8"))
    rec["sourceFingerprint"] = CURRENT_FP
    return rec


def problems(rec, allow_fixture=True):
    return T.validate_record(rec, CANONICAL, READER, "t", allow_fixture=allow_fixture)


class FixtureFilesTest(unittest.TestCase):
    def test_fixtures_are_placeholders_never_poem_text(self):
        for path in FIXTURES.rglob("*.json"):
            rec = json.loads(path.read_text(encoding="utf-8"))
            self.assertIs(rec.get("fixture"), True, path)
            self.assertEqual(rec["language"], "zxx", path)
            for ln in rec["lines"]:
                self.assertRegex(ln["text"], r"^\[placeholder [^\]]+\]$", path)

    def test_no_fixture_in_site_data_or_source(self):
        side = json.loads((ROOT / T.SIDECAR).read_text(encoding="utf-8"))
        self.assertNotIn("placeholder", json.dumps(side))
        self.assertNotIn("zxx", json.dumps(side))
        for path in T.contributor_files(ROOT / T.SOURCE_DIR):
            self.assertNotIn('"fixture"', path.read_text(encoding="utf-8"), path)


class LineCoordinatesTest(unittest.TestCase):
    def test_line_coordinates_match_the_variorum_ast(self):
        for vid in (VERSION, "p001-diary62a-0", "p002-diary2-0"):
            piece = vid.split("-")[0]
            lines, _ = variorum_ast.load_canonical_piece(ROOT, piece, vid)
            ours = T.version_lines(CANONICAL, vid)
            self.assertEqual([(p, l) for p, l, _ in lines], [(x["P"], x["L"]) for x in ours], vid)

    def test_reader_text_uses_accepted_reading(self):
        line_id, accepted = next(iter(READER["acceptedReadings"].items()))
        self.assertEqual(T.reader_text(READER, line_id), accepted)
        self.assertIsNone(T.reader_text(READER, "nopage-0-0"))


class ValidateRecordTest(unittest.TestCase):
    def test_placeholder_fixtures_are_valid(self):
        self.assertEqual(problems(fixture(LITERAL)), [])
        self.assertEqual(problems(fixture(CREATIVE)), [])

    def test_fixture_refused_outside_tests(self):
        self.assertTrue(any("tests/fixtures" in p for p in problems(fixture(LITERAL), allow_fixture=False)))

    def assertProblem(self, rec, pattern):
        found = problems(rec)
        self.assertTrue(any(__import__("re").search(pattern, p) for p in found), found)

    def test_required_and_unknown_fields(self):
        rec = fixture(LITERAL)
        del rec["translator"]
        self.assertProblem(rec, r"missing fields \['translator'\]")
        rec = fixture(LITERAL)
        rec["note"] = "x"
        self.assertProblem(rec, r"unknown fields \['note'\]")

    def test_enumerations(self):
        for field, value, pattern in (
            ("type", "loose", r"type must be"),
            ("status", "published", r"status must be"),
            ("direction", "ttb", r"direction must be"),
            ("language", "Greek", r"not a BCP 47 tag"),
            ("language", "en", r"is the source language"),
            ("language", "en-GB", r"is the source language"),
            ("date", "2026-02-30", r"not a real YYYY-MM-DD"),
        ):
            with self.subTest(field=field, value=value):
                rec = fixture(LITERAL)
                rec[field] = value
                self.assertProblem(rec, pattern)

    def test_language_tags_with_script_and_region_pass(self):
        for tag in ("el", "ja-Jpan", "sr-Cyrl-RS", "zh-Hant-TW", "es-419", "ar"):
            with self.subTest(tag=tag):
                rec = fixture(CREATIVE)
                rec["language"] = tag
                rec["id"] = T.expected_id(rec)
                self.assertEqual(problems(rec), [])

    def test_translator(self):
        rec = fixture(LITERAL)
        rec["translator"]["role"] = "editor"
        self.assertProblem(rec, r"translator.role")
        rec = fixture(LITERAL)
        rec["translator"]["name"] = " "
        self.assertProblem(rec, r"translator.name")
        rec = fixture(LITERAL)
        rec["translator"]["id"] = "Has Space"
        self.assertProblem(rec, r"translator.id")

    def test_id_names_version_language_type_translator(self):
        rec = fixture(LITERAL)
        rec["id"] = "something-else"
        self.assertProblem(rec, r"id must be 'p001-diary1-0\.zxx\.literal\.placeholder'")

    def test_version_and_piece(self):
        rec = fixture(LITERAL)
        rec["versionId"] = "p999-none-0"
        self.assertProblem(rec, r"no version 'p999-none-0'")
        rec = fixture(LITERAL)
        rec["pieceId"] = "p002"
        self.assertProblem(rec, r"belongs to 'p001', not 'p002'")

    def test_stale_fingerprint_is_refused(self):
        rec = fixture(LITERAL)
        rec["sourceFingerprint"] = "sha256:" + "0" * 64
        self.assertProblem(rec, r"^t: stale: the source of p001-diary1-0 has changed")
        rec["sourceFingerprint"] = "md5:abc"
        self.assertProblem(rec, r"sourceFingerprint must be sha256")

    def test_line_alignment(self):
        rec = fixture(CREATIVE)
        rec["lines"][0]["source"] = ["L99"]
        self.assertProblem(rec, r"line 1: L99 is not a line of p001-diary1-0 \(it has L01-L22\)")
        rec = fixture(CREATIVE)
        rec["lines"][0]["source"] = ["P01.S01.L01.W01"]
        self.assertProblem(rec, r"is not a line coordinate")
        rec = fixture(CREATIVE)
        rec["lines"][0]["source"] = ["L01", "L01"]
        self.assertProblem(rec, r"source repeats a coordinate")
        rec = fixture(CREATIVE)
        rec["lines"][0]["text"] = ""
        self.assertProblem(rec, r"line 1: text is empty")
        rec = fixture(CREATIVE)
        rec["lines"][0]["text"] = "[placeholder]\n[placeholder]"
        self.assertProblem(rec, r"holds a line break")
        rec = fixture(CREATIVE)
        rec["lines"] = []
        self.assertProblem(rec, r"lines must be a non-empty list")

    def test_creative_may_merge_add_and_reorder(self):
        self.assertEqual(problems(fixture(CREATIVE)), [])

    def test_literal_keeps_order_and_one_use_per_line(self):
        rec = fixture(LITERAL)
        rec["lines"][1]["source"], rec["lines"][2]["source"] = ["L03"], ["L02"]
        self.assertProblem(rec, r"literal translation goes back to L02")
        rec = fixture(LITERAL)
        rec["lines"][1]["source"] = ["L01"]
        self.assertProblem(rec, r"literal translation uses L01 again")
        rec = fixture(LITERAL)
        rec["lines"].append({"source": [], "text": "[placeholder extra]"})
        self.assertProblem(rec, r"only a creative translation may add lines")

    def test_literal_must_cover_every_line_unless_draft(self):
        rec = fixture(LITERAL)
        del rec["lines"][3]
        self.assertProblem(rec, r"leaves L04 untranslated")
        rec["status"] = "draft"
        self.assertEqual(problems(rec), [])


class RepoFilesTest(unittest.TestCase):
    """load_records / build over a temporary copy of the files the tool reads."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="translations-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        (self.tmp / "source").mkdir()
        (self.tmp / "site" / "data").mkdir(parents=True)
        shutil.copy2(ROOT / "source" / "canonical.json", self.tmp / "source" / "canonical.json")
        shutil.copy2(ROOT / "site" / "data" / "j.json", self.tmp / "site" / "data" / "j.json")
        self.dir = self.tmp / "source" / "translations"

    def put(self, rec, name=None, folder=None):
        rec = dict(rec)
        rec.pop("fixture", None)
        path = self.dir / (folder or rec["versionId"]) / (name or rec["id"] + ".json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(rec, ensure_ascii=False, indent=2))
        return path

    def run_tool(self, *args):
        return subprocess.run([sys.executable, str(TOOLS / "translations.py"), "--repo", str(self.tmp), *args],
                              capture_output=True, text=True)

    def test_empty_folder_builds_an_empty_sidecar(self):
        r = self.run_tool("build")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("stale", r.stdout)
        r = self.run_tool("build", "--write")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        data = json.loads((self.tmp / T.SIDECAR).read_text())
        self.assertEqual(data, {"format": T.SIDECAR_FORMAT, "formatVersion": 1, "translations": []})
        self.assertEqual(T.check_sidecar(self.tmp), [])
        self.assertEqual(self.run_tool("build").returncode, 0)

    def test_sidecar_carries_preview_and_public_with_line_ids_never_drafts(self):
        self.put(fixture(LITERAL))
        self.put(fixture(CREATIVE))
        draft = fixture(CREATIVE)
        draft.update(language="el", status="draft")
        draft["id"] = T.expected_id(draft)
        self.put(draft)
        r = self.run_tool("build", "--write")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        data = json.loads((self.tmp / T.SIDECAR).read_text())
        self.assertEqual([t["id"] for t in data["translations"]],
                         [f"{VERSION}.zxx.literal.placeholder", f"{VERSION}.zxx.creative.placeholder"])
        lit = data["translations"][0]
        self.assertEqual(lit["translator"], {"name": "Placeholder Translator", "role": "collaborator"})
        self.assertEqual(lit["lines"][0]["lineIds"], ["diary1-0-0"])
        self.assertEqual(len(lit["lines"]), 22)
        self.assertNotIn("fixture", json.dumps(data))
        self.assertEqual(T.check_sidecar(self.tmp), [])

    def test_check_reports_an_out_of_step_sidecar(self):
        self.run_tool("build", "--write")
        self.put(fixture(LITERAL))
        found = T.check_sidecar(self.tmp)
        self.assertEqual(len(found), 1)
        self.assertIn("out of step", found[0])

    def test_build_refuses_while_a_file_is_invalid(self):
        self.run_tool("build", "--write")
        before = (self.tmp / T.SIDECAR).read_text()
        bad = fixture(LITERAL)
        bad["sourceFingerprint"] = "sha256:" + "1" * 64
        self.put(bad)
        r = self.run_tool("build", "--write")
        self.assertEqual(r.returncode, 1)
        self.assertIn("stale", r.stdout)
        self.assertEqual((self.tmp / T.SIDECAR).read_text(), before)
        self.assertEqual(self.run_tool("validate").returncode, 1)

    def test_file_name_folder_and_duplicate_ids(self):
        rec = fixture(LITERAL)
        self.put(rec, name="wrong.json")
        self.put(rec, folder="p001-diary62a-0")
        _, found = T.load_records(self.tmp)
        text = "\n".join(found)
        self.assertIn("file name must be", text)
        self.assertIn("folder named for its version", text)
        self.assertIn("already used by", text)

    def test_unreadable_json(self):
        path = self.dir / VERSION / "broken.json"
        path.parent.mkdir(parents=True)
        path.write_text("{")
        _, found = T.load_records(self.tmp)
        self.assertIn("unreadable JSON", found[0])

    def test_template_has_one_empty_line_per_source_line_and_fails_until_filled(self):
        r = self.run_tool("template", "--version", VERSION, "--language", "el", "--type", "literal",
                          "--translator-id", "placeholder", "--translator-name", "Placeholder Translator",
                          "--role", "collaborator", "--date", "2026-12-01", "--write")
        self.assertEqual(r.returncode, 0, r.stderr)
        path = self.dir / VERSION / f"{VERSION}.el.literal.placeholder.json"
        rec = json.loads(path.read_text())
        self.assertEqual(rec["status"], "draft")
        self.assertEqual(rec["sourceFingerprint"], CURRENT_FP)
        self.assertEqual([ln["source"] for ln in rec["lines"]], [[f"L{i:02d}"] for i in range(1, 23)])
        self.assertTrue(all(ln["text"] == "" for ln in rec["lines"]))
        _, found = T.load_records(self.tmp)
        self.assertEqual(len(found), 22)
        self.assertTrue(all("text is empty" in p for p in found))
        for i, ln in enumerate(rec["lines"]):
            ln["text"] = f"[placeholder {i}]"
        path.write_text(json.dumps(rec))
        records, found = T.load_records(self.tmp)
        self.assertEqual((len(records), found), (1, []))
        # A second template over the same file is refused, not overwritten.
        r = self.run_tool("template", "--version", VERSION, "--language", "el", "--type", "literal",
                          "--translator-id", "placeholder", "--translator-name", "X", "--role", "author", "--write")
        self.assertEqual(r.returncode, 2)
        self.assertIn("exists", r.stderr)

    def test_template_refuses_bad_arguments(self):
        for args in (("--language", "en"), ("--language", "greek"), ("--translator-id", "A B"), ("--date", "2026-13-01")):
            with self.subTest(args=args):
                base = {"--language": "el", "--translator-id": "x", "--date": "2026-12-01"}
                base[args[0]] = args[1]
                flat = [x for kv in base.items() for x in kv]
                r = self.run_tool("template", "--version", VERSION, "--type", "creative",
                                  "--translator-name", "X", "--role", "author", *flat)
                self.assertEqual(r.returncode, 2, r.stdout)

    def test_show_prints_coordinates_and_fingerprint(self):
        r = self.run_tool("show", "--version", VERSION)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = r.stdout.splitlines()
        self.assertEqual(out[1], f"sourceFingerprint {CURRENT_FP}")
        self.assertEqual(len(out), 2 + 22)
        self.assertTrue(out[2].startswith("L01  P01  "))
        self.assertEqual(self.run_tool("show", "--version", "nope").returncode, 2)


class PublicSidecarTest(unittest.TestCase):
    def setUp(self):
        side = T.build_sidecar([fixture(LITERAL), fixture(CREATIVE)], CANONICAL, statuses=("preview", "public"))
        self.side = side

    def test_only_public_translations_of_published_matching_versions(self):
        bindings = {f"p001/{VERSION}": {"sourceFingerprint": CURRENT_FP}}
        out = T.public_sidecar(self.side, bindings)
        self.assertEqual([t["id"] for t in out["translations"]], [f"{VERSION}.zxx.literal.placeholder"])

    def test_unpublished_or_changed_version_publishes_nothing(self):
        self.assertEqual(T.public_sidecar(self.side, {})["translations"], [])
        changed = {f"p001/{VERSION}": {"sourceFingerprint": "sha256:" + "2" * 64}}
        self.assertEqual(T.public_sidecar(self.side, changed)["translations"], [])
        self.assertEqual(T.public_sidecar(None, None)["translations"], [])


class BuildPublicTranslationsTest(unittest.TestCase):
    """tools/build_public.py ships translations only for what the release publishes."""

    def setUp(self):
        from test_post_poem import make_private, ready_db
        import build_public
        self.build_public = build_public
        self.tmp = Path(tempfile.mkdtemp(prefix="bp-translations-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "private"
        make_private(self.root, extra_public=())
        # p001's published page is shared with p002, so both are released (as in
        # test_build_public's Series-only whitelist case).
        ready_db(self.tmp / "db", pids=("p001", "p002"), _root=self.root)

    def build(self, out):
        return self.build_public.build(self.tmp / out, ["p001", "p002"], site=self.root / "site",
                                       select={"p001": [1], "p002": [0]}, rename_fonts=False,
                                       pool_db=self.tmp / "db")

    def test_public_build_filters_the_sidecar(self):
        first = self.build("first")
        self.assertEqual(first["translations"], 0)
        self.assertFalse((self.tmp / "first" / "data" / "translations.json").exists())
        pub = json.loads((self.tmp / "first" / "data" / "j.json").read_text())
        key = sorted(k for k in pub["sourceBindings"] if k.startswith("p001/"))[0]
        bound = pub["sourceBindings"][key]
        piece_id, version_id = key.split("/")
        base = {"pieceId": piece_id, "versionId": version_id, "sourceFingerprint": bound["sourceFingerprint"],
                "language": "zxx", "direction": "ltr", "type": "creative", "date": "2026-12-01",
                "translator": {"name": "Placeholder Translator", "role": "collaborator"},
                "lines": [{"source": ["L01"], "lineIds": ["x-0-0"], "text": "[placeholder L01]"}]}
        entries = [dict(base, id="keep", status="public"),
                   dict(base, id="preview", status="preview"),
                   dict(base, id="stale", status="public", sourceFingerprint="sha256:" + "3" * 64),
                   dict(base, id="other", status="public", pieceId="p009", versionId="p009-x-0")]
        (self.root / "site" / "data" / "translations.json").write_text(json.dumps(
            {"format": T.SIDECAR_FORMAT, "formatVersion": 1, "translations": entries}))
        second = self.build("second")
        out = json.loads((self.tmp / "second" / "data" / "translations.json").read_text())
        self.assertEqual([t["id"] for t in out["translations"]], ["keep"])
        self.assertEqual(second["translations"], 1)


class ReleasePacketFilesTest(unittest.TestCase):
    """tools/prepare_release_packet.py's exact-file whitelist knows the translations files."""

    def test_expected_files_include_the_layer_and_a_written_sidecar(self):
        from types import SimpleNamespace
        import build_public
        import prepare_release_packet
        self.assertIn("translations-layer.mjs", build_public.READER_ASSETS)
        src = SimpleNamespace(site=ROOT / "site", jpages={})
        none = prepare_release_packet.expected_files(src, {"pages": [], "translations": 0})
        self.assertIn("translations-layer.mjs", none)
        self.assertNotIn("data/translations.json", none)
        some = prepare_release_packet.expected_files(src, {"pages": [], "translations": 2})
        self.assertIn("data/translations.json", some)


class LiveRepoTest(unittest.TestCase):
    def test_this_checkout_is_clean(self):
        self.assertEqual(T.check_sidecar(ROOT), [])

    def test_reader_loads_the_layer_and_sidecar(self):
        html = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
        self.assertIn('import("./translations-layer.mjs")', html)
        self.assertIn('fetch("data/translations.json"', html)
        self.assertTrue((ROOT / "site" / "translations-layer.mjs").is_file())

    def test_ci_local_runs_these_suites(self):
        sys.path.insert(0, str(TOOLS))
        import ci_local
        names = {name: cmd for name, cmd, _ in ci_local.plan(ROOT)}
        self.assertIn("py-tests", names)
        self.assertIn(str(ROOT / "tests" / "test_translations_layer.mjs"), names["node-tests"])


class TransclusionTest(unittest.TestCase):
    """Build-time line reuse uses permanent version coordinates and fails clearly."""

    def base(self):
        rec = fixture(LITERAL)
        rec["lines"] = [{"source": ["L01"], "transclude": "vf-p001.2/L01"}]
        rec["status"] = "draft"
        return rec

    def test_resolves_another_version_line_without_copying_it(self):
        rec = self.base()
        resolved, errors = T.resolve_transclusions([rec], CANONICAL, READER, T.version_registry(ROOT))
        self.assertEqual(errors, [])
        target = T.version_registry(ROOT)["vf-p001.2"]
        line_id = T.version_lines(CANONICAL, target)[0]["lineId"]
        self.assertEqual(resolved[0]["lines"][0]["text"], T.reader_text(READER, line_id))
        self.assertNotIn("transclude", resolved[0]["lines"][0])

    def test_missing_target_names_the_coordinate(self):
        rec = self.base()
        rec["lines"][0]["transclude"] = "vf-p999.1/L01"
        _, errors = T.resolve_transclusions([rec], CANONICAL, READER, T.version_registry(ROOT))
        self.assertTrue(any("vf-p999.1/L01" in e and "does not exist" in e for e in errors), errors)

    def test_cycle_names_the_coordinate(self):
        a = self.base()
        b = copy.deepcopy(a)
        a["id"] = "a"; b["id"] = "b"
        a["versionId"] = T.version_registry(ROOT)["vf-p001.1"]
        b["versionId"] = T.version_registry(ROOT)["vf-p001.2"]
        a["lines"][0]["transclude"] = "vf-p001.2/L01"
        b["lines"][0]["transclude"] = "vf-p001.1/L01"
        _, errors = T.resolve_transclusions([a, b], CANONICAL, READER, T.version_registry(ROOT))
        self.assertTrue(any("cycle" in e and "vf-p001.2/L01" in e for e in errors), errors)

    def test_transclusion_without_a_source_line_is_unattributed(self):
        rec = self.base()
        rec["type"] = "creative"
        rec["lines"][0]["source"] = []
        _, errors = T.resolve_transclusions([rec], CANONICAL, READER, T.version_registry(ROOT))
        self.assertTrue(any("names no source line" in e and "vf-p001.2/L01" in e for e in errors), errors)

    def test_a_dangling_target_in_a_second_record_is_reported_once_per_line(self):
        a, b = self.base(), self.base()
        a["id"], b["id"] = "a", "b"
        b["lines"][0]["transclude"] = "vf-p999.9/L09"
        _, errors = T.resolve_transclusions([a, b], CANONICAL, READER, T.version_registry(ROOT))
        self.assertEqual([e for e in errors if "vf-p999.9/L09" in e and e.startswith("b:")].__len__(), 1, errors)
        self.assertFalse([e for e in errors if e.startswith("a:")], errors)

    def test_text_and_transclusion_are_mutually_exclusive(self):
        rec = self.base(); rec["lines"][0]["text"] = "[placeholder copied]"
        self.assertTrue(any("exactly one" in e for e in problems(rec)), problems(rec))

if __name__ == "__main__":
    unittest.main()
