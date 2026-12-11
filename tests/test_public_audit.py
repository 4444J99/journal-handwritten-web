"""public_audit: public lines against the author's reading, site findings, facsimile package checks.

Line fixtures are synthetic; no poem text is used or printed."""
import json
import shutil
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_post as fp  # noqa: E402
import public_audit as pa  # noqa: E402

MACHINE = ["mline a", "mline b", "mline c", "mline d", "mline e", "mline f"]


def repo_page():
    return {"id": "pg1", "B": [{"t": 0, "L": list(MACHINE[:3])}, {"t": 0, "L": list(MACHINE[3:])},
                               {"t": 4, "L": ["qline"]}, {"t": 0, "L": ["other piece"]}]}


REVIEWS = {
    "pg1-0-0": {"status": "corrected", "original": "mline a", "text": "fixed a"},
    "pg1-0-1": {"status": "confirmed", "original": "mline b"},
    "pg1-0-2": {"status": "corrected", "original": "an older machine line", "text": "stale fix"},
    "pg1-1-0": {"status": "corrected", "original": "mline d", "text": "fixed d"},
}
ACCEPTED = {"pg1-1-1": "accepted e"}


class Lines(unittest.TestCase):
    def test_statuses(self):
        pub = {"id": "pg1", "B": [{"t": 0, "L": ["fixed a", "mline b", "mline c"]},
                                  {"t": 0, "L": ["mline d", "accepted e", "something else"]},
                                  {"t": 4, "L": ["qline"]}, {"t": 0, "L": []}]}
        rows, findings = pa.audit_lines([pub], {"pg1": repo_page()}, REVIEWS, ACCEPTED)
        self.assertEqual(findings, [])
        self.assertEqual(dict(rows), {
            "pg1-0-0": "author",       # corrected, correction live
            "pg1-0-1": "author",       # confirmed
            "pg1-0-2": "unreviewed",   # review made against another machine line does not count
            "pg1-1-0": "superseded",   # author corrected it, site still shows the machine line
            "pg1-1-1": "author",       # accepted reading
            "pg1-1-2": "differs",      # neither
            "pg1-2-0": "withheld",     # quotation block
        })

    def test_quotation_block_must_stay_withheld(self):
        pub = {"id": "pg1", "B": [{"t": 0, "L": []}, {"t": 0, "L": []}, {"t": 4, "L": ["exposed"]}, {"t": 0, "L": []}]}
        rows, _ = pa.audit_lines([pub], {"pg1": repo_page()}, {}, {})
        self.assertEqual(rows, [("pg1-2-0", "differs")])
        pub["B"][2]["t"] = 0
        rows, findings = pa.audit_lines([pub], {"pg1": repo_page()}, {}, {})
        self.assertEqual(rows, [])
        self.assertIn("quotation", findings[0])

    def test_layout_findings(self):
        pub = {"id": "pg1", "B": [{"t": 0, "L": ["fixed a"]}, {"t": 0, "L": []}, {"t": 4, "L": []}, {"t": 0, "L": []}]}
        rows, findings = pa.audit_lines([pub], {"pg1": repo_page()}, REVIEWS, ACCEPTED)
        self.assertEqual(rows, [])
        self.assertEqual(findings, ["block pg1-0: the site has 1 lines, the repository 3"])
        rows, findings = pa.audit_lines([{"id": "pg1", "B": []}, {"id": "nope", "B": []}], {"pg1": repo_page()}, {}, {})
        self.assertEqual(len(findings), 2)

    def test_accepted_reading_wins_over_a_confirmation(self):
        block = {"t": 0, "L": ["mline z"]}
        reviews = {"pg1-0-0": {"status": "confirmed", "original": "mline z"}}
        self.assertEqual(pa.author_reading("pg1", 0, 0, "mline z", block, reviews, {"pg1-0-0": "accepted z"}),
                         ("accepted z", "accepted"))
        self.assertEqual(pa.author_reading("pg1", 0, 0, "mline z", block, reviews, {}), ("mline z", "confirmed"))

    def test_line_ids_follow_the_block(self):
        page = repo_page()
        page["B"][1]["lineIds"] = ["x-1", "x-2", "x-3"]
        reading, basis = pa.author_reading("pg1", 1, 1, "mline e", page["B"][1], {}, {"x-2": "accepted by id"})
        self.assertEqual((reading, basis), ("accepted by id", "accepted"))


def write_site(d, pages, pieces, prov, html="<title>versforms</title>"):
    (d / "data").mkdir(parents=True, exist_ok=True)
    (d / "data" / "j.json").write_text(json.dumps({"pages": pages, "pieces": pieces, "prov": prov}))
    (d / "index.html").write_text(html)


class Site(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        self.src = SimpleNamespace(j={"acceptedReadings": ACCEPTED}, jpages={"pg1": repo_page()}, public=[])

    def tearDown(self):
        self.tmp.cleanup()

    def pub_page(self, notes=()):
        return {"id": "pg1", "u": list(notes), "B": [{"t": 0, "L": ["fixed a", "mline b"] + ["mline c"]},
                                                     {"t": 0, "L": []}, {"t": 4, "L": []}, {"t": 0, "L": []}]}

    def test_release_list_notes_and_prov(self):
        html = "<title>versforms</title><script>'Machine transcription ('</script>"
        write_site(self.d, [self.pub_page(["a note"])], [{"id": "p9"}], {"verified": False}, html)
        res = pa.audit_site(self.d, self.src, {"reviews": REVIEWS}, strings=False)
        text = "\n".join(res["findings"])
        self.assertIn("1 public line(s) unreviewed: pg1-0-2", text)
        self.assertIn("page reading notes on the site: 1 note(s)", text)
        self.assertIn("on the site but not in release/public.json: p9", text)
        self.assertIn("will stop the next post", text)
        self.assertNotIn("info panel", text)  # not every line is the author's, so 'not yet checked' is true

    def test_release_list_stop_warning_only_for_unapproved_live_drops(self):
        write_site(self.d, [], [{"id": "p001"}], {})
        self.src.public = ["p001", "p002"]
        text = "\n".join(pa.audit_site(self.d, self.src, {"reviews": {}}, strings=False)["findings"])
        self.assertIn("in release/public.json but not on the site: p002", text)
        self.assertNotIn("will stop the next post", text)

        write_site(self.d, [], [{"id": "p001"}], {})
        self.src.public = []
        text = "\n".join(pa.audit_site(self.d, self.src, {"reviews": {}}, strings=False)["findings"])
        self.assertIn("on the site but not in release/public.json: p001", text)
        self.assertIn("will stop the next post", text)

        self.src.release_doc = {"changes": [{"op": "withdrawn", "piece": "p001", "recorded": "2026-12-02"}]}
        text = "\n".join(pa.audit_site(self.d, self.src, {"reviews": {}}, strings=False)["findings"])
        self.assertIn("on the site but not in release/public.json: p001", text)
        self.assertNotIn("will stop the next post", text)

    def test_prov_false_although_every_line_is_the_authors(self):
        reviews = dict(REVIEWS, **{"pg1-0-2": {"status": "confirmed", "original": "mline c"}})
        html = "<script>'Machine transcription ('</script>"
        write_site(self.d, [self.pub_page()], [{"id": "p9"}], {"verified": False}, html)
        self.src.public = ["p9"]
        res = pa.audit_site(self.d, self.src, {"reviews": reviews}, strings=False)
        self.assertEqual(res["counts"]["author"], 3)
        self.assertEqual(len(res["findings"]), 1)
        self.assertIn("not yet checked by the author", res["findings"][0])

    def test_alt_text_must_follow_the_template(self):
        good = ('<img alt="Page ${esc(label(p.id))}"><img alt="Spread, page ${esc(label(p.id))}">'
                '<img alt="Photograph, version ${(p.B[0].v ?? 0) + 1}">')
        write_site(self.d, [], [], {}, good)
        self.assertEqual(pa.audit_site(self.d, self.src, {"reviews": {}}, strings=False)["findings"], [])
        write_site(self.d, [], [], {}, good + '<img alt="Spread"><img alt="Composite photograph">')
        text = "\n".join(pa.audit_site(self.d, self.src, {"reviews": {}}, strings=False)["findings"])
        self.assertIn("alt text outside the uniform template: 'Spread'", text)
        self.assertIn("'Composite photograph'", text)
        # literal text after the interpolation, and a script-set alt outside the template
        bad = good + '<img alt="Page ${esc(label(p.id))} extra ${1}"><script>image.alt=v.photo?.label||\'Composite photograph\';</script>'
        write_site(self.d, [], [], {}, bad)
        text = "\n".join(pa.audit_site(self.d, self.src, {"reviews": {}}, strings=False)["findings"])
        self.assertIn("extra ${1}", text)
        self.assertIn("v.photo?.label", text)
        write_site(self.d, [], [], {}, good + "<script>image.alt='Photograph, version '+(pc.V.indexOf(v)+1);</script>")
        self.assertEqual(pa.audit_site(self.d, self.src, {"reviews": {}}, strings=False)["findings"], [])

    def test_empty_source_line_in_the_info_panel(self):
        old = "<script>x = `Scans: ${repoLink}, commit`</script>"
        write_site(self.d, [], [], {"tdate": "d"}, old)
        text = "\n".join(pa.audit_site(self.d, self.src, {"reviews": {}}, strings=False)["findings"])
        self.assertIn("empty link, commit and path", text)
        write_site(self.d, [], [], {"repo": "r"}, old)
        self.assertEqual(pa.audit_site(self.d, self.src, {"reviews": {}}, strings=False)["findings"], [])
        # guarded however the condition is spelled; an unconditional clause elsewhere still counts
        for guarded in ("x = (src.length ? `Scans: ${a}. ` : '')", "x = (src.length > 0 ? `Scans: ${a}. ` : '')",
                        "x = src.length && `Scans: ${a}`"):
            self.assertFalse(pa.post_poem.scans_line_unguarded(guarded), guarded)
        self.assertTrue(pa.post_poem.scans_line_unguarded("a = (src.length ? `Scans: x` : ''); b = `Scans: ${repoLink}`"))
        # a condition that renders the clause when the parts are absent is not a guard
        for wrong in ("x = src.length === 0 ? `Scans: ${a}` : ''", "x = !src.length ? `Scans: ${a}` : ''", "x = ! src.length ? `Scans: ${a}` : ''", "x = !( src.length) ? `Scans: ${a}` : ''",
                      "x = true ? `Scans: ${a}` : ''"):
            self.assertTrue(pa.post_poem.scans_line_unguarded(wrong), wrong)

    def test_report_has_no_line_text(self):
        write_site(self.d, [self.pub_page(["a note"])], [{"id": "p9"}], {})
        res = pa.audit_site(self.d, self.src, {"reviews": REVIEWS}, strings=False)
        text, n = pa.render(res, None, "fixture", "export")
        self.assertGreater(n, 0)
        for s in MACHINE + ["fixed a", "fixed d", "accepted e", "stale fix", "a note"]:
            self.assertNotIn(s, text)

    def test_missing_data_is_a_stop(self):
        with self.assertRaises(pa.Stop):
            pa.audit_site(self.d, self.src, {"reviews": {}}, strings=False)
        write_site(self.d, [], [], {})
        (self.d / "index.html").unlink()
        with self.assertRaises(pa.Stop):
            pa.audit_site(self.d, self.src, {"reviews": {}}, strings=False)

    def test_version_with_its_own_text_is_reported(self):
        write_site(self.d, [], [{"id": "p9", "V": [{"id": "p9-typeset", "lines": [{"text": "t"}]}]}], {})
        self.src.public = ["p9"]
        res = pa.audit_site(self.d, self.src, {"reviews": {}}, strings=False)
        self.assertEqual(len(res["findings"]), 1)
        self.assertIn("version p9-typeset: carries its own text", res["findings"][0])


class Packages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.clean = Path(cls.tmp.name) / "posts" / "2026-11-30" / "vf-0001"
        fp.build(fp.Inputs(ROOT, ROOT / "exports" / "studio-db-delta-2026-11-14"), "diary1", "2026-11-30", cls.clean)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def copy(self):
        d = Path(self.tmp.name) / "work" / self.id().rsplit(".", 1)[-1] / "vf-0001"
        shutil.copytree(self.clean, d)
        return d

    def test_clean_package_and_card_fields(self):
        self.assertEqual(pa.audit_package(self.clean), [])
        rec = json.loads((self.clean / "card.json").read_text())
        self.assertEqual({d: tuple(rec[d]) for d in fp.DOMAINS}, fp.CARD_FIELDS)

    def test_edited_caption(self):
        d = self.copy()
        with open(d / "caption.txt", "a", encoding="utf-8") as f:
            f.write("a line someone added\n")
        out = pa.audit_package(d)
        self.assertIn("caption.txt: changed since the build (sha256 differs from the manifest)", out)
        self.assertIn("caption.txt: not the opening line, the card text and the tags", out)

    def test_extra_card_field_and_alt(self):
        d = self.copy()
        rec = json.loads((d / "card.json").read_text())
        rec["text"]["mood"] = "x"
        (d / "card.json").write_text(json.dumps(rec))
        self.assertIn("card.json: fields are not exactly the card's fields (facsimile_post.CARD_FIELDS)", pa.audit_package(d))
        d2 = d.parent.parent / "alt" / "vf-0001"
        shutil.copytree(self.clean, d2)
        (d2 / "alt.txt").write_text((d2 / "alt.txt").read_text().replace("Slide 1: Scan", "Slide 1: A lovely scan"))
        self.assertIn("alt.txt: not the machine template filled from card.json", pa.audit_package(d2))

    def test_record_must_keep_its_provenance(self):
        d = self.copy()
        rec = json.loads((d / "card.json").read_text())
        del rec["record"]["prosody"]["metre"]["provenance"]
        del rec["record"]["card"]["prosody.metre"]
        (d / "card.json").write_text(json.dumps(rec))
        out = pa.audit_package(d)
        self.assertIn("card.json: record.prosody.metre: missing provenance (schemas/card-record.schema.json)", out)
        self.assertIn("card.json: record.card does not give the provenance of every displayed field", out)
        d3 = d.parent.parent / "badcard" / "vf-0001"
        shutil.copytree(self.clean, d3)
        rec = json.loads((d3 / "card.json").read_text())
        rec["record"]["card"] = 1
        (d3 / "card.json").write_text(json.dumps(rec))
        out = pa.audit_package(d3)
        self.assertIn("card.json: record.card does not give the provenance of every displayed field", out)
        d2 = d.parent.parent / "norecord" / "vf-0001"
        shutil.copytree(self.clean, d2)
        rec = json.loads((d2 / "card.json").read_text())
        del rec["record"]
        (d2 / "card.json").write_text(json.dumps(rec))
        self.assertIn("card.json: fields are not exactly the card's fields (facsimile_post.CARD_FIELDS)", pa.audit_package(d2))

    def test_gate_fail_stray_file_and_superseded_skipped(self):
        d = self.copy()
        g = (d / "gate.txt").read_text().replace("2 people    PASS", "2 people    FAIL")
        (d / "gate.txt").write_text(g)
        (d / "notes.txt").write_text("x")
        out = pa.audit_package(d)
        self.assertIn("gate.txt: check 2 people FAIL", out)
        self.assertIn("notes.txt: not in the manifest", out)
        root = Path(self.tmp.name) / "tree"
        shutil.copytree(self.clean, root / "2026-12-01" / "vf-0001")
        shutil.copytree(self.clean, root / "_superseded" / "2026-11-30" / "vf-0001")
        self.assertEqual([p.relative_to(root).as_posix() for p in pa.package_dirs(root)], ["2026-12-01/vf-0001"])


    def test_one_slide_and_one_alt_line(self):
        """#253: one image per page, one alt line."""
        d = Path(self.tmp.name) / "cut" / "vf-0001"
        shutil.copytree(self.clean, d)
        alt = (d / "alt.txt").read_text().splitlines()
        self.assertEqual(len(alt), 1)
        (d / "alt.txt").write_text("\n".join(alt + ["Slide 2: top half of the same page, blocks 1 to 3."]) + "\n")
        self.assertIn("alt.txt: not the machine template filled from card.json", pa.audit_package(d))
        d2 = Path(self.tmp.name) / "two" / "vf-0001"
        shutil.copytree(self.clean, d2)
        shutil.copy(d2 / "vf-0001_01.jpg", d2 / "vf-0001_02.jpg")
        self.assertIn("2 slides: expected 1 (one image per page, #253)", pa.audit_package(d2))

    def test_a_note_too_long_for_the_alt_is_a_finding_not_a_crash(self):
        d = Path(self.tmp.name) / "long-note" / "vf-0001"
        shutil.copytree(self.clean, d)
        with mock.patch.object(pa.fp, "load_visuals", return_value={"vf-0001": "d" * 90}):
            findings = pa.audit_package(d)
        self.assertTrue(any(f.startswith("alt.txt: visual: ") for f in findings), findings)

    def test_tags_must_be_derived_from_the_record(self):
        d = Path(self.tmp.name) / "tags" / "vf-0001"
        shutil.copytree(self.clean, d)
        (d / "tags.txt").write_text("#manuscript\n#handwriting\n#notebook\n#archive\n#poetry\n")
        self.assertIn("tags.txt: not the tags derived from the record", pa.audit_package(d))

    def test_fixity_and_bad_manifest(self):
        d = Path(self.tmp.name) / "fix" / "vf-0001"
        shutil.copytree(self.clean, d)
        rec = json.loads((d / "card.json").read_text())
        rec["object"]["fixity"] = "sha256:0000000000000000"
        (d / "card.json").write_text(json.dumps(rec))
        self.assertIn("card.json: fixity is not this repository's scan of the page", pa.audit_package(d))
        (d / "manifest.json").write_text(json.dumps({"files": ["x"]}))
        self.assertEqual(pa.audit_package(d), ["manifest.json: 'files' is not a map of file names to sha256"])


class Cli(unittest.TestCase):
    def test_usage(self):
        self.assertEqual(pa.main([]), pa.EXIT_USAGE)
        self.assertEqual(pa.main(["--site", "x"]), pa.EXIT_USAGE)
        self.assertEqual(pa.main(["--url", "https://example.invalid", "--db", "x"]), pa.EXIT_USAGE)
        self.assertEqual(pa.main(["--posts", str(ROOT / "no-such-posts-root")]), pa.EXIT_STOP)

    def test_posts_only_run_exit_codes(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(pa.main(["--posts", t, "--out", str(Path(t) / "r.txt")]), pa.EXIT_OK)
            self.assertIn("facsimile packages: 0", (Path(t) / "r.txt").read_text())


if __name__ == "__main__":
    unittest.main()
