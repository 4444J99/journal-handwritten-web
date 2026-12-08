"""Intake tables against the registries (journal-handwritten-web #719). Synthetic fixture trees only."""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import check as chk  # noqa: E402
import intake_check as ic  # noqa: E402

SIGLA = "| Letter | Names | Where |\n|---|---|---|\n| `C` | notebook | x |\n| `N` | notes | x |\n| `P` | photos | x |\n"
WITNESSES = ("| field | values |\n|---|---|\n| `kind` | `scan`, `photo`, `note`, `notebook` |\n"
             "| `link.relation` | `shows`, `predates` |\n")
HEAD = "| proposed | page | image | kind | reworks | piece |\n|---|---|---|---|---|---|\n"
ROWS = ("| vf-0004 | p. 1 | IMG_1 | verse | diary1 | p001 |\n| vf-0005 | p. 2 | IMG_2 | drawing |  |  |\n"
        "| vf-0006 | p. 3 | IMG_3 | verse | none found | new |\n")


def make(root: Path, intake: str, extra=None):
    (root / "source").mkdir(parents=True)
    (root / "site" / "data").mkdir(parents=True)
    (root / "docs" / "intake").mkdir(parents=True)
    (root / "source" / "canonical.json").write_text(json.dumps({
        "pages": [{"id": "diary1"}, {"id": "diary2"}], "pieces": [{"id": "p001"}, {"id": "p002"}],
        "lines": [{"originalText": "synthetic placeholder line"}, {"originalText": "short"}, {"originalText": None}]}))
    (root / "site" / "data" / "ids.json").write_text(json.dumps({"ids": {
        f"vf-{n:04d}": {"kind": "page", "native": f"d{n}"} for n in (1, 2, 3)} | {"vf-p001": {"kind": "piece"}}}))
    (root / "docs" / "sigla.md").write_text(SIGLA)
    (root / "docs" / "witnesses.md").write_text(WITNESSES)
    (root / "docs" / "intake" / "a.md").write_text(intake)
    for name, data in (extra or {}).items():
        (root / "docs" / "intake" / name).write_bytes(data)
    return root


class IntakeCheck(unittest.TestCase):
    def run_case(self, intake, extra=None):
        with tempfile.TemporaryDirectory() as t:
            return ic.check(make(Path(t), intake, extra))

    def test_valid_passes(self):
        r = self.run_case("# Intake\n\nlane `N` and `kind` `photo`, `relation` `shows`.\n\n" + HEAD + ROWS)
        self.assertEqual(r["problems"], [])
        self.assertEqual(r["proposed"], ["vf-0004", "vf-0005", "vf-0006"])

    def test_collision_with_registered(self):
        r = self.run_case(HEAD + ROWS.replace("vf-0004", "vf-0003"))
        self.assertTrue(any("already registered" in p for p in r["problems"]))

    def test_registered_status_skips_collision(self):
        r = self.run_case("Status: **registered**\n\n" + HEAD + ROWS.replace("vf-0004", "vf-0003"))
        self.assertEqual(r["problems"], [])

    def test_gap_and_malformed_and_duplicate(self):
        self.assertTrue(any("breaks the sequence" in p for p in
                            self.run_case(HEAD + ROWS.replace("vf-0005", "vf-0009"))["problems"]))
        self.assertTrue(any("not vf-NNNN" in p for p in
                            self.run_case(HEAD + ROWS.replace("vf-0005", "vf-5"))["problems"]))
        self.assertTrue(any("proposed twice" in p for p in
                            self.run_case(HEAD + ROWS.replace("vf-0006", "vf-0005"))["problems"]))

    def test_unknown_page_and_piece(self):
        r = self.run_case(HEAD + ROWS.replace("diary1", "diary99 (guess)").replace("p001", "p777 (possible)"))
        self.assertTrue(any("diary99" in p for p in r["problems"]))
        self.assertTrue(any("p777" in p for p in r["problems"]))

    def test_camera_roll_shows_column(self):
        t = "| image | shows | piece |\n|---|---|---|\n| IMG_9 | notebook C, `diary77` | p001 |\n"
        self.assertTrue(any("diary77" in p for p in self.run_case(t)["problems"]))

    def test_terminology(self):
        r = self.run_case("lane `Z` here; `kind` `video`; `relation` `echoes`.\n")
        self.assertEqual(len(r["problems"]), 3)

    def test_media_and_poem(self):
        r = self.run_case("[scan](pics/a.JPG) and ![x](b.png)\n", {"c.heic": b"x"})
        self.assertEqual(len(r["problems"]), 3)
        r = self.run_case("Quoted: Synthetic   Placeholder line.\nshort\n")
        self.assertEqual(len(r["problems"]), 1)
        self.assertIn("line of the poem", r["problems"][0])

    def test_reference_style_media_links(self):
        r = self.run_case("[scan][raw] and ![pic][raw2]\n\n[raw]: https://example.org/a.jpg\n[raw2]: <b.PNG> \"t\"\n[ok]: https://example.org/page\n")
        self.assertEqual(len(r["problems"]), 2)

    def test_untranscribed_line_does_not_crash(self):
        self.assertEqual(self.run_case("# Intake\n")["problems"], [])

    def test_cli_json_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as t:
            root = make(Path(t), HEAD + ROWS)
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(ic.main(["--json", "--root", str(root)]), 0)
            self.assertEqual(json.loads(out.getvalue())["problems"], [])
            (root / "docs" / "intake" / "a.md").write_text(HEAD + ROWS.replace("vf-0005", "vf-0009"))
            with redirect_stdout(io.StringIO()):
                self.assertEqual(ic.main(["--root", str(root)]), 1)
    def test_repository_intake_is_clean(self):
        self.assertEqual(ic.check(ROOT)["problems"], [])

    def test_wired_into_check(self):
        spec = {c.name: c for c in chk.CHECKS}["intake"]
        self.assertIs(spec.run, chk.run_intake_check)
        self.assertEqual([c.name for c in chk.select_changed_checks(["docs/intake/x.md"], root=ROOT)
                          if c.name == "intake"], ["intake"])


if __name__ == "__main__":
    unittest.main()
