"""Caption opening-line options (journal-handwritten-web #427): tools/caption_options.py and the
facsimile_post refactor it reuses (opening_fields, opening_line(template=...), before_gate)."""
import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    import PIL  # noqa: F401
    HAVE_PIL = True
except ImportError:
    HAVE_PIL = False

if HAVE_PIL:
    import caption_options as co
    import facsimile_gate as gate
    import facsimile_post as fp
    import no_rulings


@unittest.skipUnless(HAVE_PIL, "Pillow required")
class TemplateRules(unittest.TestCase):
    def test_no_template_holds_a_word(self):
        for o in co.OPTIONS:
            if o["template"] is not None:
                self.assertEqual(co.literal_words(o["template"]), [], o["key"])

    def test_literal_words_catches_words_and_digits(self):
        self.assertEqual(co.literal_words("p.{place}"), ["p"])
        self.assertEqual(co.literal_words("{id} 1"), ["1"])
        self.assertEqual(co.literal_words("{class}, {range}."), [])

    def test_templates_use_only_known_fields(self):
        card = {"object": [("id", "vf-0009"), ("locus", "p.9 · left · spread 5"), ("class", "c"), ("medium", "m")],
                "prosody": [("form", "null")], "time": [("earliest", "2014-01-01"), ("latest", "2014-01-01")]}
        fields = fp.opening_fields(card)
        self.assertEqual((fields["place"], fields["range"], fields["form"]), ("p.9", "2014-01-01", None))
        for o in co.OPTIONS:
            for name in co.PLACEHOLDER.findall(o["template"] or ""):
                self.assertIn(name, fields, o["key"])

    def test_missing_field_is_unavailable_not_filled(self):
        card = {"object": [("id", "vf-0009"), ("locus", "null"), ("class", "c"), ("medium", "m")],
                "prosody": [("form", "null")], "time": [("earliest", "null"), ("latest", "2015")]}
        with self.assertRaises(fp.MissingField):
            fp.opening_line(card, {}, "{range}")
        with self.assertRaises(fp.MissingField):
            fp.opening_line(card, {}, "{place}")
        self.assertEqual(fp.opening_line(card, {}, "{id}"), "vf-0009")
        self.assertEqual(fp.opening_line(card, {}, ""), "")


@unittest.skipUnless(HAVE_PIL, "Pillow required")
class Rendered(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inp = fp.Inputs()
        cls.set_before = hashlib.sha256(fp.SET_FILE.read_bytes()).hexdigest()
        cls.pages = co.next_set(cls.inp, 2)
        cls.doc = co.render(cls.inp, cls.pages, "2026-12-02")

    def test_pages_are_page_one_then_the_queue_order(self):
        self.assertEqual(self.pages[0]["page"], self.inp.order[0])
        self.assertEqual(len(self.pages), 3)
        posted = fp.posted_pages(self.inp.root)
        rest = [p["page"] for p in self.pages[1:]]
        expected = [pid for pid in self.inp.order[1:] if fp.before_gate(self.inp, pid, posted) is None][:2]
        self.assertEqual(rest, expected)

    def test_every_caption_is_within_the_limit(self):
        for o in self.doc["options"]:
            for c in o["captions"]:
                if "text" in c:
                    self.assertLessEqual(c["characters"], gate.CAPTION_MAX, (o["key"], c["id"]))
                    self.assertTrue(c["within_limit"])
                    self.assertEqual(c["characters"], len(c["text"]))

    def test_current_option_is_the_package_caption(self):
        """The current choice is unchanged: the 'current' option is exactly what the package carries."""
        current = next(o for o in self.doc["options"] if o["key"] == "current")
        for c, p in zip(current["captions"], self.doc["pages"]):
            self.assertEqual(c["text"], fp.page_texts(self.inp, p["page"], p["date"])["caption.txt"], p["page"])

    def test_options_differ_only_in_the_opening_line(self):
        by = {o["key"]: o["captions"] for o in self.doc["options"]}
        for i, cur in enumerate(by["current"]):
            body = cur["text"].split("\n\n", 1)[1]
            self.assertEqual(by["none"][i]["text"], body)
            for key in ("id", "place", "written", "class-written"):
                c = by[key][i]
                if "text" in c:
                    self.assertEqual(c["text"].split("\n\n", 1)[1], body, key)
            self.assertEqual(by["id"][i]["text"].split("\n", 1)[0], by["id"][i]["id"])

    def test_nothing_is_chosen_and_the_set_file_is_untouched(self):
        out = Path(tempfile.mkdtemp(prefix="capopt-"))
        self.addCleanup(shutil.rmtree, out, True)
        co.write(self.doc, out)
        doc = json.loads((out / "options.json").read_text())
        self.assertIsNone(doc["chosen"])
        self.assertIn("none chosen", (out / "index.html").read_text())
        self.assertEqual(hashlib.sha256(fp.SET_FILE.read_bytes()).hexdigest(), self.set_before)


@unittest.skipUnless(HAVE_PIL, "Pillow required")
class Refactor(unittest.TestCase):
    def test_default_opening_line_is_unchanged(self):
        inp = fp.Inputs()
        card, tags = co.page_card(inp, inp.order[0], "2026-11-30")
        self.assertEqual(fp.caption_text(card, tags, inp.set), fp.caption_text(card, tags, inp.set, None))
        cap = inp.set["caption"]
        obj = dict(card["object"])
        self.assertEqual(fp.opening_line(card, inp.set), cap["opening"].format(**{"class": obj["class"], "medium": obj["medium"]}))

    def test_every_option_adopted_in_the_set_file_renders_as_previewed(self):
        """Restating caption.opening in set-C.json with an offered template gives the previewed caption."""
        inp = fp.Inputs()
        card, tags = co.page_card(inp, inp.order[0], "2026-11-30")
        for o in co.OPTIONS:
            if o["template"] is None:
                continue
            adopted = {**inp.set, "caption": {**inp.set["caption"], "opening": o["template"], "opening_with_form": o["template"]}}
            self.assertEqual(fp.caption_text(card, tags, adopted), fp.caption_text(card, tags, inp.set, o["template"]), o["key"])
        self.assertTrue(fp.caption_text(card, tags, {**inp.set, "caption": {"opening": "", "opening_with_form": ""}})
                        .startswith("domain  object"))
        with self.assertRaises(fp.Refused):
            fp.opening_line(card, {"caption": {"opening": "{nosuch}", "opening_with_form": "{nosuch}"}})

    def test_before_gate_kinds(self):
        with no_rulings.patch():   # the rulings are merged when Inputs is built
            inp = fp.Inputs()
        first = inp.order[0]
        self.assertEqual(fp.before_gate(inp, first, {first: "2026-11-30"}), ("posted", "2026-11-30"))
        flagged = sorted(inp.flagged)
        if flagged:
            kind, why = fp.before_gate(inp, flagged[0], {})
            self.assertEqual(kind, "held")
            self.assertIn("flagged", why)
        # the repository as it stands: the standing rulings hold no flagged page
        ruled = fp.Inputs()
        self.assertTrue(ruled.flagged)
        for page in sorted(ruled.flagged):
            self.assertIsNone(fp.before_gate(ruled, page, {}), page)

    def test_before_gate_reads_the_flagged_ruling(self):
        # a flagged page ruled public (vis-<page> "public") passes the flagged hold, as in
        # facsimile_gate.check_people; any other value, or one that is not a document, keeps it held
        with no_rulings.patch():
            inp = fp.Inputs()
        flagged = sorted(p for p in inp.flagged if fp.quoted_hold(inp, p) is None)
        if not flagged:
            self.skipTest("no flagged page without a copied passage")
        page = flagged[0]
        decisions = dict(inp.db.get("decisions", {}))
        for value in ("public", None, [], {"choice": "private"}, {"choice": None}):
            inp.db = dict(inp.db, decisions=dict(decisions, **{f"vis-{page}": value}))
            self.assertEqual(fp.before_gate(inp, page, {}),
                             ("held", "flagged page, held until the author rules on it"), value)
        inp.db = dict(inp.db, decisions=dict(decisions, **{f"vis-{page}": {"choice": "public"}}))
        self.assertIsNone(fp.before_gate(inp, page, {}))
        inp.db = dict(inp.db, decisions=[])
        self.assertEqual(fp.before_gate(inp, page, {})[0], "held")


@unittest.skipUnless(HAVE_PIL, "Pillow required")
class OutFolder(unittest.TestCase):
    def test_out_rules(self):
        for bad in (ROOT / "site" / "x", ROOT / "studio" / "x", ROOT / "release" / "posts" / "x", ROOT / "docs" / "x"):
            with self.assertRaises(co.Refused):
                co.check_out(bad)
        co.check_out(ROOT / "release" / "caption-options" / "x")
        co.check_out(Path(tempfile.gettempdir()) / "capopt-x")

    def test_cli_refuses_a_bad_date(self):
        self.assertEqual(co.main(["--out", str(Path(tempfile.gettempdir()) / "capopt-y"), "--date", "tomorrow"]), 64)


if __name__ == "__main__":
    unittest.main()
