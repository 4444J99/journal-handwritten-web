"""Facsimile post package and the lighter four-check gate (journal-handwritten-web #207)."""
import hashlib
import io
import json
import re
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_gate as gate  # noqa: E402
import facsimile_post as fp  # noqa: E402


sys.path.insert(0, str(Path(__file__).resolve().parent))
import no_rulings  # noqa: E402
import posted_isolation  # noqa: E402


def setUpModule():
    posted_isolation.isolate()   # these tests were written for an empty posting log (#253)


def tearDownModule():
    posted_isolation.restore()


def tree(d):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(d).iterdir())}


class Package(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = ROOT / "exports" / "studio-db-delta-2026-11-14"
        cls.inp = fp.Inputs(ROOT, cls.db)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.a = Path(cls.tmp.name) / "a"
        cls.b = Path(cls.tmp.name) / "b"
        cls.res = fp.build(cls.inp, "diary1", "2026-11-30", cls.a)
        fp.build(fp.Inputs(ROOT, cls.db), "diary1", "2026-11-30", cls.b)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_deterministic_bytes(self):
        self.assertEqual(tree(self.a), tree(self.b))

    def test_files(self):
        names = set(tree(self.a))
        self.assertTrue({"caption.txt", "alt.txt", "tags.txt", "card.json", "gate.txt", "limits.txt", "manifest.json"} <= names)
        # #253: one image per page, 1080 x 1350; no halves, no card slides
        self.assertEqual(sorted(n for n in names if n.endswith(".jpg")), ["vf-0001_01.jpg"])
        with Image.open(self.a / "vf-0001_01.jpg") as im:
            self.assertEqual(im.size, (1080, 1350))

    def test_grey_look_with_a_soft_shadow(self):
        """#253: flat mid grey rgb(128,128,128), soft natural shadow, no coloured shadow or sliver."""
        with Image.open(self.a / "vf-0001_01.jpg") as im:
            im = im.convert("RGB")
            for xy in ((5, 5), (1074, 5), (5, 1344), (1074, 1344)):
                self.assertTrue(all(abs(c - 128) <= 2 for c in im.getpixel(xy)), xy)
            # every pixel outside the page is a neutral grey no lighter than the ground: no colour
            man = json.loads((self.a / "manifest.json").read_text())
            w, h = man["slides"][0]["drawn"]
            x, y = (1080 - w) // 2, (1350 - h) // 2
            for xy in ((x - 4, y + h // 2), (x + w // 2, y + h + 8), (x + w + 4, y + h // 2), (x + w // 2, y - 6)):
                r, g, b = im.getpixel(xy)
                self.assertLessEqual(max(r, g, b) - min(r, g, b), 3, xy)
                self.assertLessEqual(r, 130, xy)
            below = im.getpixel((x + w // 2, y + h + 8))[0]
            above = im.getpixel((x + w // 2, y - 6))[0]
            self.assertLess(below, above)          # the shadow falls below the page
            self.assertLess(below, 126)            # it is visible
            self.assertGreater(below, 60)          # and soft, not a hard black edge

    def test_card_measurements_match_the_record(self):
        card = json.loads((self.a / "card.json").read_text())
        # #207's record for diary1: 6 stanzas, 22 lines, 90 words, 357 characters, related vf-0121
        self.assertEqual(card["text"]["stanzas"], "6")
        self.assertEqual(card["text"]["lines"], "22")
        self.assertEqual(card["text"]["words"], "90")
        self.assertEqual(card["text"]["characters"], "357")
        self.assertEqual(card["text"]["related"], "vf-0121")
        self.assertEqual(card["object"]["frame.page"], "1390 x 1959 px")
        self.assertEqual(card["time"]["entered"], "2026-11-30")

    def test_card_json_carries_the_computed_record(self):
        import card_fields
        card = json.loads((self.a / "card.json").read_text())
        self.assertEqual(list(card), list(fp.DOMAINS) + ["record"])
        self.assertEqual(card_fields.validate(card["record"]), [])
        self.assertEqual(card["record"]["prosody"]["lines"]["value"], 22)
        man = json.loads((self.a / "manifest.json").read_text())
        self.assertIn("release/facsimile/weather-cache.json", man["inputs"])
        self.assertEqual(man["tool"], "facsimile-post/5")
        self.assertIn("release/facsimile/related.json", man["inputs"])
        self.assertIn("release/facsimile/judgement.json", man["inputs"])
        self.assertEqual(card["record"]["judgement"]["form"]["value"], None)

    def test_displayed_card_shows_the_computed_record(self):
        card = json.loads((self.a / "card.json").read_text())
        rec = card["record"]
        # prosody
        self.assertEqual(card["prosody"]["syllables.total"], str(rec["prosody"]["syllables_total"]["value"]))
        self.assertEqual(card["prosody"]["per.stanza"],
                         " ".join(str(n) for n in rec["prosody"]["syllables_per_stanza"]["value"]))
        self.assertEqual(card["prosody"]["syllables"], "".join(
            "[" + ",".join(map(str, st)) + "]" for st in rec["prosody"]["syllables_per_line"]["value"]))
        self.assertEqual(card["prosody"]["metre"], rec["prosody"]["metre"]["value"]["guess"])
        self.assertEqual(card["prosody"]["confidence"], "%.3f" % rec["prosody"]["metre"]["value"]["confidence"])
        self.assertTrue(card["prosody"]["shape"].startswith(rec["prosody"]["stanza_shape"]["value"]["kind"]))
        # scan date
        self.assertEqual(card["scan"]["date"], rec["scan"]["date"]["value"])
        self.assertEqual(card["scan"]["date"], "2015-09-17")
        self.assertEqual(card["scan"]["time"], "21:50")
        self.assertEqual(card["scan"]["zone"], "null")   # unknown is shown as null
        # date estimate with its evidence
        self.assertEqual(card["time"]["earliest"], rec["date_estimate"]["earliest"]["value"])
        self.assertEqual(card["time"]["latest"], rec["date_estimate"]["latest"]["value"])
        self.assertEqual(card["time"]["precision"], rec["date_estimate"]["precision"]["value"])
        self.assertEqual(card["time"]["earliest.basis"], "set estimate")
        self.assertEqual(card["time"]["weather"], "null")
        # planetary block: the scan's chart (the writing is not dated to the day)
        chart = rec["planets"]["scanned"]["value"]
        self.assertEqual(card["planets"]["event"], "scanned " + chart["stamp"])
        for body in fp.BODIES:
            b = chart["bodies"][body]
            self.assertEqual(card["planets"][body.lower()],
                             f"{b['sign']} {b['degree_in_sign']:.2f}° ±{b['uncertainty']:.2f}°")
        self.assertEqual(card["planets"]["moon.lit"], "%d%%" % round(100 * chart["moon_illuminated"]))
        # permanent identifier, and where it came from
        self.assertEqual(card["object"]["id"], "vf-0001")
        self.assertTrue(rec["card"]["object.id"]["provenance"].startswith("permanent identifier: site/data/ids.json"))
        # the caption carries every displayed domain, but no provenance or method text
        cap = (self.a / "caption.txt").read_text()
        for d in fp.DOMAINS:
            self.assertIn(f"domain  {d}\n", cap)
        # syllables.total sits under syllables (#253)
        self.assertIn("syllables  " + card["prosody"]["syllables"] + "\nsyllables.total  ", cap)
        # piece, readers and "link in bio" are gone; form and quoted only where set
        for gone in ("piece  ", "readers  ", "link in bio", "form  ", "quoted  "):
            self.assertNotIn(gone, cap)
        self.assertIn("sun  " + card["planets"]["sun"], cap)
        for word in ("provenance", "Schlyter", "Two-Clock", "unknown"):
            self.assertNotIn(word, cap)

    def test_card_layout(self):
        """#207: black with white text, equal margins, about ten fields a card grouped into domains,
        uniform across cards, syllables one numbered row, no heat map."""
        self.assertEqual(tuple(fp.CARD_FIELDS), fp.DOMAINS)
        for d, keys in fp.CARD_FIELDS.items():
            self.assertEqual(keys[0], "domain")
            self.assertLessEqual(len(keys), 13, d)
            self.assertGreaterEqual(len(keys), 5, d)   # state lost readers and text (#253)
            self.assertTrue(all(len(k) < fp.VAL_COL - fp.KEY_COL for k in keys), d)
        self.assertNotIn("heat", json.dumps(fp.CARD_FIELDS))
        card = json.loads((self.a / "card.json").read_text())
        rows = {d: list(card[d].items()) for d in fp.DOMAINS}
        panels = [fp.card_panel(rows[d]) for d in fp.DOMAINS]
        self.assertEqual(len({p.width for p in panels}), 1)        # uniform
        font = fp._font()
        ch = font.getlength("0")
        self.assertEqual(panels[0].width, round(2 * fp.PAD + (fp.VAL_COL + fp.WRAP) * ch))  # equal margins on the grid
        for p in panels:
            self.assertEqual(p.getpixel((2, 2)), fp.PANEL_BG)      # black panel
            colours = {c for _, c in p.getcolors(1 << 16)}
            self.assertIn(fp.INK, colours)                        # white text
        # syllables: one numbered row; a wrapped value continues with no number of its own
        n = len(fp.CARD_FIELDS["prosody"])
        lines = [w for _, v in rows["prosody"] for w in fp.wrap_value(v)]
        self.assertGreater(len(lines), n)                          # diary1's syllables wrap
        self.assertEqual(sum(1 for _ in rows["prosody"]), n)

    def test_every_page_fits_and_captions_stay_in_limit(self):
        inp = fp.Inputs(ROOT)
        for pid in inp.order:
            scan = inp.scan_path(pid)
            with Image.open(scan) as im:
                img = im.convert("RGB")
            card = fp.build_card(inp, pid, "2026-12-01", scan.read_bytes(), img)
            self.assertEqual({d: tuple(k for k, _ in card[d]) for d in fp.DOMAINS}, fp.CARD_FIELDS, pid)
            tags = fp.tags_for(inp.set, card)
            self.assertEqual(len(tags), 5, pid)
            self.assertLessEqual(len(fp.caption_text(card, tags, inp.set)), gate.CAPTION_MAX, pid)
            alt = fp.post_alt_lines(card)
            self.assertEqual(len(alt), 1, pid)
            self.assertTrue(gate.check_alt(alt, 1)[0], (pid, alt))

    def test_visual_notes_reach_the_alt_text_and_change_nothing_else(self):
        # every noted page fits the composer's limit, says its note whole, and quotes no line of the page
        # Use the repository readings that match the stored prosody, as the all-page card test does.
        inp = fp.Inputs(ROOT)
        notes = fp.load_visuals()
        self.assertTrue(notes)
        seen = set()
        for pid in inp.order:
            vf = inp.vf(pid)
            if vf not in notes:
                continue
            seen.add(vf)
            scan = inp.scan_path(pid)
            with Image.open(scan) as im:
                img = im.convert("RGB")
            card = fp.build_card(inp, pid, "2026-12-01", scan.read_bytes(), img)
            alt = fp.post_alt_lines(card)[0]
            self.assertIn(f"; {notes[vf]}. {vf}.", alt)
            self.assertTrue(gate.check_alt([alt], 1)[0], alt)
            self.assertNotIn(notes[vf], fp.caption_text(card, fp.tags_for(inp.set, card), inp.set))
            words = " " + " ".join(re.findall(r"[a-z0-9']+", notes[vf].lower())) + " "
            for line in inp.canon["lines"]:
                if line["pageId"] == pid:
                    said = re.findall(r"[a-z0-9']+", line["originalText"].lower())
                    for i in range(len(said) - 2):
                        self.assertNotIn(" " + " ".join(said[i:i + 3]) + " ", words, vf)
        self.assertEqual(seen, set(notes))   # no note names a page that does not exist

    def test_visual_note_gives_way_in_order_and_is_never_cut(self):
        card = {"text": [("lines", "3"), ("stanzas", "1")], "object": [("id", "vf-0001"), ("medium", "ink on ruled paper")]}
        plain = "Slide 1: Scan of a handwritten page, ink on ruled paper, 3 lines in 1 block. vf-0001."
        self.assertEqual(fp.post_alt_lines(card, {}), [plain])
        self.assertEqual(fp.post_alt_lines(card, {"vf-0002": "a drawing"}), [plain])
        for note, head in (("a" * 20, "Scan of a handwritten page, ink on ruled paper"),
                           ("b" * 40, "Scan of a handwritten page"), ("c" * 50, "Handwritten page")):
            self.assertEqual(fp.post_alt_lines(card, {"vf-0001": note}),
                             [f"Slide 1: {head}, 3 lines in 1 block; {note}. vf-0001."])
        with self.assertRaises(fp.Refused):
            fp.post_alt_lines(card, {"vf-0001": "d" * 90})

    def test_malformed_visual_file_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "visual.json"
            self.assertEqual(fp.load_visuals(path), {})
            for body in ("{", "[]", '{"schema": "x", "pages": {}}'):
                path.write_text(body, encoding="utf-8")
                with self.assertRaises(fp.Refused):
                    fp.load_visuals(path)
            for pages in ({"diary1": "a"}, {"vf-0001": ""}, {"vf-0001": "a."}, {"vf-0001": "a\nb"}, {"vf-0001": 1}):
                path.write_text(json.dumps({"schema": fp.VISUAL_SCHEMA, "pages": pages}), encoding="utf-8")
                with self.assertRaises(fp.Refused):
                    fp.load_visuals(path)

    def test_permanent_identifier_from_the_registry(self):
        import permanent_ids
        reg = permanent_ids.load(ROOT, permanent_ids.REGISTRY)
        pages = {e["native"]: i for i, e in reg["ids"].items() if e.get("kind") == "page" and not e.get("forward")}
        card = json.loads((self.a / "card.json").read_text())
        self.assertEqual(card["object"]["id"], pages["diary1"])
        self.assertIn(str(permanent_ids.REGISTRY), card["record"]["card"]["object.id"]["provenance"])

    def test_numbering_is_notebook_order(self):
        self.assertEqual(self.inp.vf("diary1"), "vf-0001")
        self.assertEqual(self.inp.vf("diary62a"), "vf-0121")

    def test_gate_passes_and_report_has_four_lines(self):
        lines = (self.a / "gate.txt").read_text().splitlines()
        self.assertEqual(len(lines), 4)
        self.assertTrue(all("PASS" in l for l in lines), lines)

    def test_no_poem_text_in_caption_or_alt(self):
        texts = (self.a / "caption.txt").read_text() + (self.a / "alt.txt").read_text()
        for l in self.inp.canon["lines"]:
            if l["pageId"] == "diary1" and len(l["originalText"].split()) > 1:
                self.assertNotIn(l["originalText"], texts)

    def test_caption_is_opening_line_card_then_tags(self):
        cap = (self.a / "caption.txt").read_text()
        # one plain opening line from the set's template and the card's own values (no form set)
        self.assertTrue(cap.startswith("manuscript page, ink on ruled paper.\n\ndomain  object\nid  vf-0001\n"), cap[:80])
        # five tags derived from the record: no form set by the author, so #inkonpaper
        self.assertTrue(cap.rstrip().endswith("#manuscript #handwriting #notebook #archive #inkonpaper"))
        self.assertEqual((self.a / "tags.txt").read_text().split(),
                         ["#manuscript", "#handwriting", "#notebook", "#archive", "#inkonpaper"])
        self.assertNotIn("#versforms", cap)

    def test_alt_is_one_line_from_the_metadata(self):
        alt = (self.a / "alt.txt").read_text().splitlines()
        self.assertEqual(alt, ["Slide 1: Scan of a handwritten page, ink on ruled paper, 22 lines in 6 blocks. vf-0001."])
        self.assertLessEqual(len(alt[0]) - len("Slide 1: "), gate.ALT_MAX)

    def test_without_export_exposure_fails(self):
        with tempfile.TemporaryDirectory() as d:
            res = fp.build(fp.Inputs(ROOT), "diary1", "2026-11-30", Path(d))
            self.assertFalse(res["gate"]["exposure"][0])

    def test_tampered_caption_fails(self):
        with tempfile.TemporaryDirectory() as d:
            fp.build(self.inp, "diary1", "2026-11-30", Path(d))
            cap = (Path(d) / "caption.txt").read_text()
            (Path(d) / "caption.txt").write_text(cap.replace("unlocated", "located"))
            ok, _ = gate.check_caption((Path(d) / "caption.txt").read_text(), fp.caption_from_files(Path(d)),
                                       {"time": {"written": "2014/2015 est.", "written.basis": "null"}},
                                       ["#a", "#b", "#c", "#d", "#e"])
            self.assertFalse(ok)

    def test_rebuild_removes_stale_slides(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "vf-0001_11.jpg").write_bytes(b"stale")
            fp.build(self.inp, "diary1", "2026-11-30", Path(d))
            self.assertFalse((Path(d) / "vf-0001_11.jpg").exists())

    def test_backdrop_never_enlarged(self):
        small = Image.new("RGB", (300, 400), "white")
        self.assertEqual(fp.backdrop(small).size, (1080, 1080))

    def test_page_never_enlarged(self):
        small = Image.new("RGB", (300, 400), "white")
        self.assertEqual(fp.contain_no_enlarge(small, (900, 900)).size, (300, 400))
        big = Image.new("RGB", (1135, 1600), "white")
        out = fp.contain_no_enlarge(big, (900, 900))
        self.assertLessEqual(out.width, 900)
        self.assertEqual(out.height, 900)

    def test_manifest_has_no_absolute_paths(self):
        m = (self.a / "manifest.json").read_text()
        self.assertNotIn(str(ROOT), m)
        self.assertIn('"pillow"', m)


class LaunchDecisions(unittest.TestCase):
    """#253: judgement fields, author-confirmed related links, derived tags, the quoted line."""

    def card(self, inp, pid):
        scan = inp.scan_path(pid)
        with Image.open(scan) as im:
            img = im.convert("RGB")
        return fp.build_card(inp, pid, "2026-12-01", scan.read_bytes(), img)

    def write(self, d, name, doc):
        p = Path(d) / name
        p.write_text(json.dumps(doc))
        return p

    def test_judgement_file_is_checked(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(fp.load_judgement(Path(d) / "none.json"), {})
            ok = {"schema": fp.JUDGEMENT_SCHEMA, "pages": {"diary1": {"form": {"value": " free verse ", "by": "author"},
                                                                     "mode": None}}}
            self.assertEqual(fp.load_judgement(self.write(d, "j.json", ok)),
                             {"diary1": {"form": {"value": "free verse", "by": "author"}}})
            for bad in ({"schema": "x", "pages": {}},
                        {"schema": fp.JUDGEMENT_SCHEMA, "pages": []},
                        {"schema": fp.JUDGEMENT_SCHEMA, "pages": {"diary1": {"metre": {"value": "x", "by": "author"}}}},
                        {"schema": fp.JUDGEMENT_SCHEMA, "pages": {"diary1": {"form": {"value": "x", "by": "claude"}}}},
                        {"schema": fp.JUDGEMENT_SCHEMA, "pages": {"diary1": {"form": {"value": "", "by": "author"}}}},
                        {"schema": fp.JUDGEMENT_SCHEMA, "pages": {"diary1": "free verse"}}):
                with self.assertRaises(fp.Refused, msg=bad):
                    fp.load_judgement(self.write(d, "j.json", bad))
            (Path(d) / "broken.json").write_text("{")
            with self.assertRaises(fp.Refused):
                fp.load_judgement(Path(d) / "broken.json")

    def test_committed_judgement_is_empty_and_related_is_the_confirmed_pair(self):
        self.assertEqual(fp.load_judgement(), {})
        self.assertEqual(fp.load_related(), {"diary1": ["diary62a"], "diary62a": ["diary1"]})

    def test_related_file_is_checked(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(fp.load_related(Path(d) / "none.json"), {})
            for bad in ({"schema": fp.RELATED_SCHEMA},
                        {"schema": fp.RELATED_SCHEMA, "confirmed": [{"pages": ["a"], "by": "author"}]},
                        {"schema": fp.RELATED_SCHEMA, "confirmed": [{"pages": ["a", "a"], "by": "author"}]},
                        {"schema": fp.RELATED_SCHEMA, "confirmed": [{"pages": ["a", "b"], "by": "readers"}]}):
                with self.assertRaises(fp.Refused, msg=bad):
                    fp.load_related(self.write(d, "r.json", bad))

    def test_related_shows_only_confirmed_links(self):
        inp = fp.Inputs(ROOT)
        self.assertEqual(dict(self.card(inp, "diary1")["text"])["related"], "vf-0121")
        self.assertEqual(dict(self.card(inp, "diary62a")["text"])["related"], "vf-0001")
        inp.related = {}
        self.assertEqual(dict(self.card(inp, "diary1")["text"])["related"], "null")

    def test_form_set_by_the_author_gives_poetry_and_the_form_opening(self):
        inp = fp.Inputs(ROOT)
        inp.judgement = {"diary1": {"form": {"value": "free verse", "by": "author"}}}
        card = self.card(inp, "diary1")
        self.assertEqual(dict(card["prosody"])["form"], "free verse")
        self.assertEqual(card["record"]["judgement"]["form"]["value"], {"value": "free verse", "by": "author"})
        tags = fp.tags_for(inp.set, card)
        self.assertEqual(tags, ["#manuscript", "#handwriting", "#notebook", "#archive", "#poetry"])
        cap = fp.caption_text(card, tags, inp.set)
        self.assertTrue(cap.startswith("free verse. manuscript page, ink on ruled paper.\n\n"), cap[:60])
        self.assertIn("\nform  free verse\n", cap)

    def test_form_set_by_readers_is_shown_but_does_not_set_the_tag(self):
        inp = fp.Inputs(ROOT)
        inp.judgement = {"diary1": {"form": {"value": "free verse", "by": "readers"}}}
        card = self.card(inp, "diary1")
        self.assertEqual(dict(card["prosody"])["form"], "free verse · readers")
        self.assertEqual(fp.tags_for(inp.set, card)[-1], "#inkonpaper")

    def test_tags_need_the_set_shape(self):
        with self.assertRaises(fp.Refused):
            fp.tags_for({"tags": ["#a"]}, {})
        with self.assertRaises(fp.Refused):
            fp.tags_for({"tags": {"base": ["#a"], "form_set": "#b", "form_unset": "#c"}}, {})

    def test_quoted_line_names_the_sources_only(self):
        import prosody
        inp = fp.Inputs(ROOT)
        page = next(pid for pid in inp.order if any(
            prosody.quoted_sources(fp.line_text(inp, ln)[0]) for ls in fp.page_blocks(inp, pid) for ln in ls))
        card = self.card(inp, page)
        quoted = dict(card["text"])["quoted"]
        self.assertNotEqual(quoted, "null")
        self.assertNotIn("begins", quoted)
        tags = fp.tags_for(inp.set, card)
        self.assertIn("\nquoted  " + quoted + "\n", fp.caption_text(card, tags, inp.set))



class StudioJudgement(unittest.TestCase):
    """#410: the form and mode the author records in the Studio (decisions form-<page>, mode-<page>)."""

    EXPORT = ROOT / "exports" / "studio-db-delta-2026-11-14"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def export(self, decisions):
        """A copy of the committed export with these decision documents added."""
        import shutil
        out = self.d / "export"
        shutil.copytree(self.EXPORT, out)
        for key, doc in decisions.items():
            (out / "decisions" / f"{key}.json").write_text(json.dumps(doc))
        return out

    def package(self, inp, name):
        out = self.d / name
        fp.build(inp, "diary2", "2026-12-01", out)
        return out

    def test_author_form_from_the_export_sets_poetry_and_the_caption(self):
        db = self.export({"form-diary2": {"choice": " free verse ", "by": "author", "at": "2026-12-01T00:00:00Z"},
                          "mode-diary2": {"choice": "aphorism", "by": "author"}})
        inp = fp.Inputs(ROOT, db)
        self.assertEqual(inp.judgement["diary2"], {"form": {"value": "free verse", "by": "author"},
                                                   "mode": {"value": "aphorism", "by": "author"}})
        out = self.package(inp, "with")
        tags = (out / "tags.txt").read_text().split()
        self.assertEqual(tags[-1], "#poetry")
        self.assertEqual(len(tags), fp.TAG_COUNT)
        cap = (out / "caption.txt").read_text()
        self.assertTrue(cap.startswith("free verse. "), cap[:40])
        self.assertIn("\nform  free verse\n", cap)
        self.assertNotIn("aphorism", cap)  # the judgement mode is on the record; the card's mode row is the syllable mode
        card = json.loads((out / "card.json").read_text())
        self.assertEqual(card["record"]["judgement"]["form"]["provenance"], "Studio decision form-diary2 (author)")
        self.assertEqual(card["record"]["judgement"]["mode"]["value"], {"value": "aphorism", "by": "author"})
        self.assertRegex((out / "gate.txt").read_text(), r"\n4 caption +PASS ")

    def test_studio_entry_takes_precedence_over_a_reader_assignment(self):
        db = self.export({"form-diary2": {"choice": "blank verse", "by": "author"}})
        jf = self.d / "judgement.json"
        jf.write_text(json.dumps({"schema": fp.JUDGEMENT_SCHEMA, "pages": {
            "diary2": {"form": {"value": "stress", "by": "readers"}, "mode": {"value": "romantic", "by": "readers"}}}}))
        orig = fp.load_judgement
        readers = fp.load_judgement(jf)
        try:
            fp.load_judgement = lambda path=None: readers
            inp = fp.Inputs(ROOT, db)
        finally:
            fp.load_judgement = orig
        self.assertEqual(inp.judgement["diary2"]["form"], {"value": "blank verse", "by": "author"})
        self.assertEqual(inp.judgement["diary2"]["mode"], {"value": "romantic", "by": "readers"})

    def test_empty_unrelated_and_malformed_decisions(self):
        pages = {"diary2": {}, "diary3": {}}
        self.assertEqual(fp.studio_judgement({"form-diary2": {"choice": "  ", "by": "author"},
                                              "form-nopage": {"choice": "x"},
                                              "release-numbering": {"choice": "fixed"}}, pages), {})
        for bad in ({"choice": 3, "by": "author"}, {"choice": "iambic"}, {"choice": "iambic", "by": "readers"}, "iambic"):
            with self.assertRaises(fp.Refused, msg=bad):
                fp.studio_judgement({"form-diary3": bad}, pages)

    def test_no_export_gives_the_current_output_byte_for_byte(self):
        # The export's form never reaches a build without --db: that build is the one judgement.json alone gives.
        plain = self.package(fp.Inputs(ROOT), "plain")
        self.export({"form-diary2": {"choice": "free verse", "by": "author"}})
        again = fp.Inputs(ROOT)
        self.assertEqual(again.studio_judgement, {})
        self.assertEqual(again.judgement, fp.load_judgement())
        self.assertEqual(tree(plain), tree(self.package(again, "again")))
        self.assertEqual((plain / "tags.txt").read_text().split()[-1], "#inkonpaper")
        card = json.loads((plain / "card.json").read_text())
        self.assertEqual(card["record"]["judgement"]["form"]["provenance"], fp.JUDGEMENT_PROVENANCE)
        self.assertNotIn("\nform  ", (plain / "caption.txt").read_text())

    def test_judgement_command_is_a_dry_run_until_write(self):
        db = self.export({"form-diary2": {"choice": "iambic", "by": "author"},
                          "mode-diary1": {"choice": "modernist", "by": "author"}})
        jf = self.d / "judgement.json"
        committed = fp.JUDGEMENT_FILE.read_text(encoding="utf-8")
        jf.write_text(committed, encoding="utf-8")
        inp = fp.Inputs(ROOT, db)
        doc, changes = fp.judgement_from_export(inp, jf)
        self.assertEqual(changes, ["diary1  mode  set  by author", "diary2  form  set  by author"])
        self.assertEqual(list(doc["pages"]), ["diary1", "diary2"])
        self.assertEqual(doc["pages"]["diary2"], {"form": {"value": "iambic", "by": "author"}})
        self.assertEqual(doc["_doc"], json.loads(committed)["_doc"])
        self.assertEqual(jf.read_text(encoding="utf-8"), committed, "judgement_from_export writes nothing")
        jf.write_text(json.dumps(doc), encoding="utf-8")
        self.assertEqual(fp.load_judgement(jf), {"diary1": {"mode": {"value": "modernist", "by": "author"}},
                                                 "diary2": {"form": {"value": "iambic", "by": "author"}}})
        self.assertEqual(fp.judgement_from_export(inp, jf)[1], [], "a second run has nothing to record")

    def test_judgement_cli_dry_run_leaves_the_file(self):
        import contextlib
        db = self.export({"form-diary2": {"choice": "iambic", "by": "author"}})
        before = fp.JUDGEMENT_FILE.read_bytes()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(fp.main(["judgement", "--db", str(db)]), 0)
        self.assertIn("diary2  form  set  by author", buf.getvalue())
        self.assertIn("dry run: 1 change(s)", buf.getvalue())
        self.assertEqual(fp.JUDGEMENT_FILE.read_bytes(), before)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(fp.main(["judgement"]), 64)

class Gate(unittest.TestCase):
    def jpeg(self, **kw):
        b = io.BytesIO()
        Image.new("RGB", (8, 8), "white").save(b, "JPEG", **kw)
        return b.getvalue()

    def test_metadata_clean_jpeg(self):
        self.assertEqual(gate.jpeg_metadata_segments(self.jpeg()), [])

    def test_metadata_exif_found(self):
        exif = Image.Exif()
        exif[0x010F] = "maker"
        self.assertIn("APP1 (Exif/XMP)", gate.jpeg_metadata_segments(self.jpeg(exif=exif.tobytes())))

    def test_metadata_comment_and_icc_found(self):
        segs = gate.jpeg_metadata_segments(self.jpeg(comment=b"hello", icc_profile=b"\0" * 16))
        self.assertIn("COM (comment)", segs)
        self.assertIn("APP2 (ICC profile)", segs)

    def test_metadata_check_fails_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.jpg"
            p.write_bytes(self.jpeg(comment=b"x"))
            ok, why = gate.check_metadata([p])
            self.assertFalse(ok)
            self.assertIn("COM", why)

    def test_people_flagged_page_fails_unless_public(self):
        self.assertFalse(gate.check_people("diary19", {"diary19"}, {})[0])
        self.assertFalse(gate.check_people("diary19", {"diary19"}, {"vis-diary19": {"choice": "later"}})[0])
        self.assertTrue(gate.check_people("diary19", {"diary19"}, {"vis-diary19": {"choice": "public"}})[0])
        self.assertFalse(gate.check_people("diary2", set(), {"vis-diary2": {"choice": "private"}})[0])
        self.assertTrue(gate.check_people("diary2", set(), {})[0])

    def test_exposure(self):
        page = {"reader": {"sp": {"s": "right", "cb": [1, 2, 3, 4]}}}
        self.assertTrue(gate.check_exposure(page, [], {"p001": "series", "p002": "unsorted"})[0])
        self.assertFalse(gate.check_exposure({"reader": {"sp": {"s": "whole spread", "cb": None}}}, [], {})[0])
        self.assertFalse(gate.check_exposure(page, ["diary9"], {})[0])
        self.assertFalse(gate.check_exposure(page, [], {"p001": "archive"})[0])
        self.assertFalse(gate.check_exposure(page, [], {"p001": "unknown"})[0])

    def test_caption(self):
        card = {"time": {"written": "2014/2015 est.", "written.basis": "null"}}
        tags = ["#a", "#b", "#c", "#d", "#e"]
        self.assertTrue(gate.check_caption("x", "x", card, tags)[0])
        self.assertFalse(gate.check_caption("x", "y", card, tags)[0])
        self.assertFalse(gate.check_caption("x", "x", {"time": {"written": "2014-05-01", "written.basis": "null"}}, tags)[0])
        self.assertFalse(gate.check_caption("x", "x", {"time": {"written": "2014/2015 est."}}, tags)[0])
        self.assertFalse(gate.check_caption("x", "x", card, ["#a"] * 6)[0])
        self.assertFalse(gate.check_caption("x", "x", card, ["#versforms"])[0])
        self.assertFalse(gate.check_caption("see https://e.x", "see https://e.x", card, tags)[0])
        self.assertFalse(gate.check_caption("x" * 2201, "x" * 2201, card, tags)[0])

    def test_report_lines(self):
        r = {n: (True, "ok") for n in gate.NAMES}
        r["people"] = (False, "flagged")
        lines = gate.report_lines(r)
        self.assertEqual(len(lines), 4)
        self.assertIn("FAIL", lines[1])
        self.assertFalse(gate.passed(r))


class PaletteOptions(unittest.TestCase):
    """load_palette refuses a malformed card_set.options instead of crashing (#288)."""

    def load(self, mutate):
        doc = json.loads(fp.PALETTE_FILE.read_text(encoding="utf-8"))
        mutate(doc)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "palette.json"
            p.write_text(json.dumps(doc), encoding="utf-8")
            return fp.load_palette(p)

    def test_options_not_an_object_is_refused(self):
        for bad in ([{"label": "grey", "rgb": [128, 128, 128]}], [1], "grey", 3, None, []):
            with self.subTest(options=bad), self.assertRaisesRegex(fp.Refused, r"^palette: card_set.options is not an object$"):
                self.load(lambda d: d["card_set"].__setitem__("options", bad))
        with self.assertRaisesRegex(fp.Refused, r"^palette: card_set.options is not an object$"):
            self.load(lambda d: d["card_set"].pop("options"))

    def test_empty_option_lists_are_refused(self):
        for kind in ("background", "frame"):
            with self.subTest(kind=kind), self.assertRaisesRegex(fp.Refused, rf"card_set.options.{kind} is empty"):
                self.load(lambda d: d["card_set"]["options"].__setitem__(kind, []))
            with self.subTest(kind=kind, missing=True), \
                    self.assertRaisesRegex(fp.Refused, rf"card_set.options.{kind} is not a list"):
                self.load(lambda d: d["card_set"]["options"].pop(kind))

    def test_the_repository_palette_still_loads(self):
        pal = self.load(lambda d: None)
        self.assertTrue(pal["card"]["options"]["background"])
        self.assertTrue(pal["card"]["options"]["frame"])


class Queue(unittest.TestCase):
    def test_queue_slates_flagged_pages_in_notebook_order(self):
        inp = fp.Inputs(ROOT, ROOT / "exports" / "studio-db-delta-2026-11-14")
        with tempfile.TemporaryDirectory() as d:
            res = fp.queue(inp, "2026-12-01", 2, 8, Path(d))
            pages = [s["page"] for s in res["slots"]]
            self.assertEqual(pages, list(inp.order[:8]))
            self.assertTrue(set(pages) & inp.flagged)
            self.assertEqual(res["skipped"], [])

    def test_queue_skips_flagged_and_posted_and_paces(self):
        with no_rulings.patch():   # the rulings are merged when Inputs is built
            inp = fp.Inputs(ROOT, ROOT / "exports" / "studio-db-delta-2026-11-14")
        with tempfile.TemporaryDirectory() as d:
            res = fp.queue(inp, "2026-12-01", 2, 5, Path(d))
            pages = [s["page"] for s in res["slots"]]
            self.assertEqual(pages[0], "diary1")
            self.assertTrue(all(p not in inp.flagged for p in pages))
            self.assertEqual([s["day"] for s in res["slots"]][:3], ["2026-12-01", "2026-12-01", "2026-12-02"])
            # a package folder marked POSTED moves the queue on
            (Path(res["slots"][0]["dir"]) / "POSTED").write_text("")
            res2 = fp.queue(inp, "2026-12-02", 2, 2, Path(d))
            self.assertNotIn("diary1", [s["page"] for s in res2["slots"]])

    def test_slip_retires_stale_packages_but_never_a_posted_one(self):
        inp = fp.Inputs(ROOT, ROOT / "exports" / "studio-db-delta-2026-11-14")
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            first = fp.queue(inp, "2026-11-30", 2, 2, out)
            (Path(first["slots"][0]["dir"]) / "POSTED").write_text("2026-11-30\n")
            # an unrelated folder the tool did not build is left alone
            (out / "2026-11-30" / "vf-9999").mkdir()
            res = fp.queue(inp, "2026-12-01", 2, 2, out)
            self.assertEqual(len(res["retired"]), 1)
            old = out / "2026-11-30" / first["slots"][1]["id"]
            self.assertFalse(old.exists())
            moved = out / "_superseded" / "2026-12-01" / "2026-11-30" / first["slots"][1]["id"]
            self.assertTrue((moved / "manifest.json").exists())
            self.assertTrue((Path(first["slots"][0]["dir"]) / "POSTED").exists())
            self.assertTrue((out / "2026-11-30" / "vf-9999").is_dir())
            dirs = sorted(str(p) for p in fp._package_dirs(out))
            self.assertEqual(len(dirs), 3)  # the posted one and the two slated now
            # each page has one dated folder outside _superseded
            ids = [Path(p).name for p in dirs]
            self.assertEqual(len(ids), len(set(ids)))


    def test_retire_keeps_archives_posted_pages_and_rejects_empty_count(self):
        inp = fp.Inputs(ROOT, ROOT / "exports" / "studio-db-delta-2026-11-14")
        # no page is held: the queue slates diary1 (vf-0001) and diary2 (vf-0002)
        self._retire_twice(inp, ["diary1", "diary2"], "vf-0002")

    def test_retire_passes_over_a_held_page(self):
        with no_rulings.patch():
            inp = fp.Inputs(ROOT, ROOT / "exports" / "studio-db-delta-2026-11-14")
        # diary2 (vf-0002) is held for a copied passage (#409): the queue slates diary1
        # (vf-0001) and diary2a (vf-0003)
        self._retire_twice(inp, ["diary1", "diary2a"], "vf-0003")

    def _retire_twice(self, inp, slated, second):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            with self.assertRaises(ValueError):
                fp.queue(inp, "2026-12-01", 2, 0, out)
            first = fp.queue(inp, "2026-12-01", 2, 2, out)
            self.assertEqual([s["page"] for s in first["slots"]], slated)
            fp.queue(inp, "2026-12-01", 2, 1, out)   # retires the second page
            fp.queue(inp, "2026-12-01", 2, 2, out)   # rebuilds it
            res = fp.queue(inp, "2026-12-01", 2, 1, out)   # retires it again
            sup = out / "_superseded" / "2026-12-01" / "2026-12-01"
            self.assertEqual(sorted(p.name for p in sup.iterdir()), [second, second + "-2"])
            self.assertEqual(len(res["retired"]), 1)
            # page ids with no posting day are never retired, marker or not
            fp.queue(inp, "2026-12-01", 2, 2, out)
            moved = fp.retire_stale(out, set(), "2026-12-02", posted=set(slated))
            self.assertEqual(moved, [])

    def test_retire_moves_a_later_rebuild_of_a_posted_page(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)

            def stub(day, vf, page):
                folder = out / day / vf
                folder.mkdir(parents=True)
                (folder / "manifest.json").write_text(json.dumps({
                    "tool": "facsimile-post/5", "page": page, "id": vf, "date": day}))
                return folder

            later = stub("2026-12-03", "vf-0002", "diary2")
            same = stub("2026-12-01", "vf-0002", "diary2")
            marked = stub("2026-12-04", "vf-0002", "diary2")
            (marked / "POSTED").write_text("2026-12-01\n")
            recorded = stub("2026-12-05", "vf-0002", "diary2")
            moved = fp.retire_stale(
                out, set(), "2026-12-06",
                posted={"diary2": "2026-12-01"},
                first_days={"diary2": "2026-12-01"},
                recorded={"diary2": "2026-12-05/vf-0002"})
            self.assertEqual(len(moved), 1)
            self.assertFalse(later.exists())
            self.assertTrue((out / "_superseded" / "2026-12-06" / "2026-12-03" / "vf-0002" / "manifest.json").is_file())
            self.assertTrue((same / "manifest.json").is_file())
            self.assertTrue((marked / "POSTED").is_file())
            self.assertTrue((recorded / "manifest.json").is_file())

    def test_queue_passes_posting_days_into_retire(self):
        inp = fp.Inputs(ROOT, ROOT / "exports" / "studio-db-delta-2026-11-14")
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            days = {"diary2": "2026-12-01"}
            with mock.patch.object(fp, "posted_pages", return_value=dict(days)), \
                 mock.patch.object(fp, "before_gate", return_value=("posted", "2026-12-01")), \
                 mock.patch.object(fp, "first_posted_days", return_value=dict(days)), \
                 mock.patch.object(fp, "recorded_package_dirs", return_value={}), \
                 mock.patch.object(fp, "retire_stale", return_value=[]) as retire:
                res = fp.queue(inp, "2026-12-16", 2, 1, out)
            self.assertEqual(res["slots"], [])
            self.assertEqual(retire.call_args.args[3], days)
            self.assertEqual(retire.call_args.args[4], days)
            self.assertEqual(retire.call_args.args[5], {})

    def test_marker_on_a_retired_package_still_counts(self):
        inp = fp.Inputs(ROOT, ROOT / "exports" / "studio-db-delta-2026-11-14")
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            fp.queue(inp, "2026-11-30", 2, 2, out)
            res = fp.queue(inp, "2026-12-01", 2, 2, out)
            old = Path(res["retired"][0]["to"])
            (old / "POSTED").write_text("2026-11-30")
            page = json.loads((old / "manifest.json").read_text())["page"]
            res2 = fp.queue(inp, "2026-12-01", 2, 2, out)
            self.assertNotIn(page, [s["page"] for s in res2["slots"]])


class RebuildQueue(unittest.TestCase):
    def test_rebuilds_unposted_and_never_touches_posted(self):
        inp = fp.Inputs(ROOT, ROOT / "exports" / "studio-db-delta-2026-11-14")
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "posts"
            res = fp.queue(inp, "2026-12-01", 2, 3, out)
            posted_dir, open_dir, open2 = (Path(s["dir"]) for s in res["slots"])
            (posted_dir / "POSTED").write_text("2026-12-01\n")
            # the posted package was built by an earlier tool: its bytes must stay as they are
            (posted_dir / "card.json").write_text("{\"old\": true}\n")
            before = tree(posted_dir)
            mtimes = {p.name: p.stat().st_mtime_ns for p in posted_dir.iterdir()}
            fresh = tree(open_dir)
            # unposted packages from an older build: a stale card and an extra old slide
            (open_dir / "card.json").write_text("{}\n")
            (open_dir / f"{open_dir.name}_11.jpg").write_bytes(b"old")
            (open2 / "caption.txt").write_text("old\n")
            # an archived package is not the queue
            sup = out / "_superseded" / "2026-11-30" / "2026-11-30" / "vf-0009"
            sup.mkdir(parents=True)
            (sup / "manifest.json").write_text(json.dumps({"tool": "facsimile-post/1", "page": "diary9",
                                                           "date": "2026-11-30"}))
            # a folder whose manifest names no page is reported, not rebuilt
            odd = out / "2026-12-05" / "vf-0099"
            odd.mkdir(parents=True)
            (odd / "manifest.json").write_text(json.dumps({"tool": "facsimile-post/1", "page": "nope",
                                                           "date": "2026-12-05"}))
            r = fp.rebuild_queue(inp, out)
            self.assertEqual(sorted(x["dir"] for x in r["rebuilt"]), sorted([str(open_dir), str(open2)]))
            self.assertEqual([x["dir"] for x in r["posted"]], [str(posted_dir)])
            self.assertEqual([x["dir"] for x in r["left"]], [str(odd)])
            self.assertEqual(tree(open_dir), fresh)                       # identical bytes to the first build
            self.assertEqual(tree(posted_dir), before)
            self.assertEqual({p.name: p.stat().st_mtime_ns for p in posted_dir.iterdir()}, mtimes)
            self.assertEqual(sorted(p.name for p in sup.iterdir()), ["manifest.json"])

    def test_posted_json_page_is_left_alone(self):
        inp = fp.Inputs(ROOT, ROOT / "exports" / "studio-db-delta-2026-11-14")
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            res = fp.queue(inp, "2026-12-01", 2, 2, out)
            target = Path(res["slots"][1]["dir"])
            (target / "caption.txt").write_text("as posted\n")
            real = fp.posted_pages
            fp.posted_pages = lambda root=ROOT: {res["slots"][1]["page"]: "2026-12-01"}
            try:
                r = fp.rebuild_queue(inp, out)
            finally:
                fp.posted_pages = real
            self.assertEqual([x["dir"] for x in r["posted"]], [str(target)])
            self.assertEqual((target / "caption.txt").read_text(), "as posted\n")
            self.assertEqual(len(r["rebuilt"]), 1)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(fp.main(["queue", "--rebuild-queue", "--out-root", d]), 0)
            self.assertEqual(fp.main(["queue", "--out-root", d]), 64)


class Posted(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "release" / "facsimile").mkdir(parents=True)
        (self.root / "release" / "facsimile" / "posted.json").write_text(
            json.dumps({"_doc": "kept", "posted": {}}))
        self.out = self.root / "posts"
        self.inp = fp.Inputs(ROOT, ROOT / "exports" / "studio-db-delta-2026-11-14")

    def tearDown(self):
        self.tmp.cleanup()

    def doc(self):
        return json.loads((self.root / "release" / "facsimile" / "posted.json").read_text())

    def test_marker_with_date_is_recorded_once(self):
        res = fp.queue(self.inp, "2026-12-01", 2, 2, self.out)
        (Path(res["slots"][0]["dir"]) / "POSTED").write_text("2026-12-01\n")
        self.assertEqual(fp.record_posted(self.root, self.out), {"diary1": "2026-12-01"})
        self.assertEqual(self.doc()["posted"], {"diary1": "2026-12-01"})
        self.assertEqual(self.doc()["_doc"], "kept")
        self.assertEqual(fp.record_posted(self.root, self.out), {})
        self.assertEqual(fp.posted_pages(self.root), {"diary1": "2026-12-01"})

    def test_empty_marker_uses_its_own_day(self):
        res = fp.queue(self.inp, "2026-12-01", 2, 1, self.out)
        (Path(res["slots"][0]["dir"]) / "POSTED").write_text("")
        added = fp.record_posted(self.root, self.out)
        self.assertEqual(list(added), ["diary1"])
        self.assertRegex(added["diary1"], r"^\d{4}-\d{2}-\d{2}$")

    def test_author_word_by_page_and_never_overwrites(self):
        self.assertEqual(fp.record_posted(self.root, self.out, "diary2", "2026-12-02", self.inp.order),
                         {"diary2": "2026-12-02"})
        self.assertEqual(fp.record_posted(self.root, self.out, "diary2", "2026-12-09", self.inp.order), {})
        self.assertEqual(self.doc()["posted"]["diary2"], "2026-12-02")
        with self.assertRaises(ValueError):
            fp.record_posted(self.root, self.out, "nopage", "2026-12-02", self.inp.order)
        with self.assertRaises(ValueError):
            fp.record_posted(self.root, self.out, "diary3", "12/02", self.inp.order)
        for bad in ("20261202", "2026-13-45", None):
            with self.assertRaises(ValueError):
                fp.record_posted(self.root, self.out, "diary3", bad, self.inp.order)

    def test_impossible_marker_date_falls_back_and_missing_root_is_empty(self):
        self.assertEqual(fp.record_posted(self.root, self.root / "nope"), {})
        res = fp.queue(self.inp, "2026-12-01", 2, 1, self.out)
        (Path(res["slots"][0]["dir"]) / "POSTED").write_text("2026-13-45")
        added = fp.record_posted(self.root, self.out)
        self.assertNotEqual(added["diary1"], "2026-13-45")
        self.assertIsNotNone(fp._iso_day(added["diary1"]))

    def test_marker_on_retired_package_is_recorded(self):
        fp.queue(self.inp, "2026-11-30", 2, 1, self.out)
        res = fp.queue(self.inp, "2026-12-01", 2, 1, self.out)
        self.assertEqual(len(res["retired"]), 1)  # the 2026-11-30 folder for the same page
        old = self.out / "_superseded" / "2026-12-01" / "2026-11-30" / "vf-0001"
        self.assertTrue(old.is_dir())
        (old / "POSTED").write_text("2026-11-30")
        self.assertEqual(fp.record_posted(self.root, self.out, order=self.inp.order), {"diary1": "2026-11-30"})

    def test_cli_needs_page_and_date_together(self):
        self.assertEqual(fp.main(["posted", "--page", "diary1"]), 64)


if __name__ == "__main__":
    unittest.main()
