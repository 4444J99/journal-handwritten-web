"""tools/season_cards.py on invented data only: no line of the journal appears here."""
import datetime as dt
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import season_cards as sc  # noqa: E402

IDS = {"vf-9001": {"kind": "page", "native": "pageA"}, "vf-9002": {"kind": "page", "native": "pageB"}}


STAND_IN = """
const fs = require('node:fs');
let html = '';
const page = {
  setContent: async value => { html = value; },
  evaluate: async () => ({font: 30, fits: !html.includes('TOO-LONG')}),
  locator: () => ({screenshot: async ({path}) => fs.writeFileSync(path, html)}),
  close: async () => {},
};
const context = {addInitScript: async () => {}, newPage: async () => page, close: async () => {}};
exports.chromium = {name: () => 'chromium', launch: async () => ({newContext: async () => context, close: async () => {}})};
"""


def canon(current: dict, second: str = "gamma") -> dict:
    return {
        "pages": [{"id": "pageA", "blockIds": ["b1"], "uncertainty": ["x"]}, {"id": "pageB", "blockIds": ["b2"]}],
        "blocks": [{"id": "b1", "lineIds": ["l1", "l2"]}, {"id": "b2", "lineIds": ["l3"]}],
        "lines": [{"id": "l1", "originalText": "alpha beta"}, {"id": "l2", "originalText": second},
                  {"id": "l3", "originalText": "delta"}],
        "reviews": {"current": current},
    }


def review(status: str, original: str, text: str | None = None) -> dict:
    return {"status": status, "original": original, **({"text": text} if text is not None else {})}


def first_stanza(data: dict) -> list:
    return sc.season_pages(data, IDS)[0][0]["stanzas"][0]


class SeasonCards(unittest.TestCase):
    def test_a_correction_replaces_the_transcription(self):
        data = canon({"l1": review("corrected", "alpha beta", "alpha theta")})
        self.assertEqual(first_stanza(data), ["alpha theta", "gamma"])
        card = sc.plate(sc.season_pages(data, IDS)[0][0])
        self.assertIn("alpha theta", card)
        self.assertNotIn("alpha beta", card)

    def test_confirmed_and_unreviewed_lines_are_unchanged(self):
        self.assertEqual(first_stanza(canon({"l1": review("confirmed", "alpha beta")})), ["alpha beta", "gamma"])

    def test_a_correction_of_an_older_transcription_stops_the_run(self):
        with self.assertRaisesRegex(ValueError, "l1"):
            sc.season_pages(canon({"l1": review("corrected", "alpha", "theta")}), IDS)

    def test_markup_inside_a_correction_is_drawn(self):
        data = canon({"l2": review("corrected", "gamma", "[[struck: <a>]] [[ins: ?]] [[? eta]]")})
        self.assertEqual(first_stanza(data)[1],
                         '<s>&lt;a&gt;</s> <span class="ins">[?]</span> <span class="q">[eta?]</span>')

    def test_unbalanced_markup_names_the_line_and_not_its_text(self):
        with self.assertRaises(ValueError) as caught:
            sc.season_pages(canon({}, second="[[struck: zeta"), IDS)
        self.assertEqual(str(caught.exception), "l2: unbalanced markup")

    def test_quoted_pages_are_left_out(self):
        pages, quoted = sc.season_pages(canon({}, second="[[quoted passage]]"), IDS)
        self.assertEqual(([p["id"] for p in pages], quoted), (["vf-9002"], ["vf-9001"]))

    def test_skip_and_page_order(self):
        self.assertEqual([p["id"] for p in sc.season_pages(canon({}), IDS)[0]], ["vf-9001", "vf-9002"])
        self.assertEqual([p["id"] for p in sc.season_pages(canon({}), IDS, frozenset({"vf-9001"}))[0]], ["vf-9002"])

    def test_arguments_are_read_forgivingly_or_refused(self):
        self.assertEqual(sc.skipped("vf-9001, vf-9002,"), frozenset({"vf-9001", "vf-9002"}))
        with self.assertRaises(SystemExit):
            sc.main(["--start", "2027-01-10", "--count", "-1"])
        self.assertEqual(sc.playwright_package("pkg"), str(Path("pkg").resolve()))

    def test_the_first_day_holds_two_cards(self):
        start = dt.date(2027, 1, 10)
        self.assertEqual([sc.slot(start, n) for n in range(3)],
                         [(start, 2), (start, 3), (start + dt.timedelta(days=1), 1)])

    def test_cards_are_never_written_into_a_published_or_tracked_folder(self):
        for name in ("site", "release/posts", "docs"):
            with self.assertRaises(ValueError):
                sc.output_dir(str(ROOT / name))
        self.assertEqual(sc.output_dir(None), ROOT / "release" / "season-cards")

    @unittest.skipUnless(shutil.which("node"), "needs Node")
    def test_the_drawing_script_draws_what_fits(self):
        """tools/season_cards_draw.cjs, on invented plates and a stand-in for Playwright (no browser)."""
        entries = sc.season_pages(canon({}), IDS)[0]
        entries[1]["stanzas"] = [["TOO-LONG"]]
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "stand-in.cjs"
            package.write_text(STAND_IN, encoding="utf-8")
            out = Path(tmp) / "out"
            (out / "cards").mkdir(parents=True)
            (out / "cards" / "vf-9002.png").write_text("from an earlier run")
            (out / "cards" / "kept.png").write_text("not this tool's")
            (out / "manifest.json").write_text('{"cards": [{"id": "vf-9002"}]}')
            rows, too_long = sc.draw(entries, dt.date(2027, 1, 10), 93, out, str(package))
            self.assertEqual(([r["id"] for r in rows], too_long), (["vf-9001"], ["vf-9002"]))
            self.assertEqual(sorted(p.name for p in (out / "cards").iterdir()), ["kept.png", "vf-9001.png"])

    def test_a_failed_run_leaves_the_earlier_cards(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / "cards").mkdir()
            (out / "cards" / "vf-9001.png").write_text("earlier")
            with self.assertRaises((ValueError, OSError)):
                sc.draw(sc.season_pages(canon({}), IDS)[0], dt.date(2027, 1, 10), 93, out, str(out / "absent"))
            self.assertEqual((out / "cards" / "vf-9001.png").read_text(), "earlier")


if __name__ == "__main__":
    unittest.main()
