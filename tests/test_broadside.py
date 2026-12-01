"""Broadside (journal-handwritten-web #343): a printable sheet of a released piece, on Letter and A4."""
import html
import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from html.parser import HTMLParser
from pathlib import Path
from unittest import mock
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import broadside as bs  # noqa: E402
import build_edition as be  # noqa: E402

J = json.loads((ROOT / "site" / "data" / "j.json").read_text(encoding="utf-8"))
PIECES = {p["id"]: p for p in J["pieces"]}
PAGES = {p["id"]: p for p in J["pages"]}
# p016: one portrait page holding both an uncertain reading and an illegible mark;
# p020: three pages (one a landscape strip) and many lines; p023: a page small enough to print at true size.
RELEASE = ["p016", "p020", "p023"]


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = bs.main([str(a) for a in argv])
    return code, out.getvalue(), err.getvalue()


def top_lines(pid):
    """[(line id, reader text)] of the piece's top version, as the reader shows it."""
    v = PIECES[pid]["V"][PIECES[pid]["top"]]
    acc = J.get("acceptedReadings") or {}
    out = []
    for page_id, blocks in v["P"]:
        page = PAGES[page_id]
        for bi in blocks:
            if page["B"][bi].get("t") == 5:
                continue
            for li, raw in enumerate(page["B"][bi]["L"]):
                lid = be.line_id(page, bi, li)
                out.append((lid, acc[lid] if isinstance(acc.get(lid), str) else raw))
    return out


class Sheet(HTMLParser):
    """Visible text split into the poem, the colophon and everything else; images; @page rule."""

    def __init__(self):
        super().__init__()
        self.stack, self.poem, self.cards, self.other, self.imgs, self.lines = [], [], [], [], [], {}
        self.domains, self.skip, self.page = [], 0, None
        self.ill = self.gs = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag not in ("img", "meta"):
            self.stack.append((tag, a))
        if tag in ("style", "title"):
            self.skip += 1
        if tag == "img":
            self.imgs.append(a)
        if tag == "div" and (a.get("class") or "").split()[:1] == ["line"]:
            self.lines[a["id"]] = ""
            self.cur = a["id"]
        if tag == "div" and "data-paper" in a:
            self.page = a
        if tag == "pre" and a.get("class") == "domain":
            self.domains.append("")
        if tag == "span" and a.get("class") == "ill":
            self.ill += 1
            assert a.get("aria-label") == "illegible" and a.get("role") == "img"
        if tag == "span" and a.get("class") == "gs":
            self.gs += 1
            assert a.get("aria-description") == "uncertain reading"

    def handle_endtag(self, tag):
        while self.stack:
            t, _ = self.stack.pop()
            if t in ("style", "title"):
                self.skip -= 1
            if t == tag:
                break

    def handle_data(self, data):
        if self.skip:
            return
        classes = {c for _, a in self.stack for c in (a.get("class") or "").split()}
        if "text" in classes:
            self.poem.append(data)
            if "line" in classes:
                self.lines[self.cur] += data
        elif "domain" in classes:
            self.cards.append(data)
            self.domains[-1] += data
        elif data.strip():
            self.other.append(data.strip())


def parsed(text):
    p = Sheet()
    p.feed(text)
    p.css = re.search(r"<style>\n(.*?)\n</style>", text, re.S).group(1)
    return p


class Build(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = bs.build(ROOT, release=RELEASE)

    def test_two_papers_per_released_piece(self):
        self.assertEqual(sorted(self.files), sorted(f"{p}-{paper}.html" for p in RELEASE for paper in ("letter", "a4")))

    def test_deterministic(self):
        self.assertEqual(self.files, bs.build(ROOT, release=list(reversed(RELEASE))))
        for text in self.files.values():
            self.assertNotIn(str(ROOT), text)

    def test_paper_sizes_and_margins(self):
        for pid in RELEASE:
            for paper, size, width in (("letter", "letter", "215.9"), ("a4", "A4", "210.0")):
                p = parsed(self.files[f"{pid}-{paper}.html"])
                self.assertIn(f"@page{{size:{size};margin:18.0mm 16.0mm}}", p.css)
                self.assertIn(f"main{{width:{width}mm;", p.css)
                self.assertEqual(p.page["data-paper"], paper)
                self.assertEqual(p.page["data-piece"], pid)
                self.assertEqual(p.page["data-version"], PIECES[pid]["V"][PIECES[pid]["top"]]["id"])

    def test_facsimile_true_size_or_smaller_and_inside_the_page(self):
        for name, text in self.files.items():
            pid, paper = name[:-5].rsplit("-", 1)
            p = parsed(text)
            pw, ph = bs.printable(paper)
            v = PIECES[pid]["V"][PIECES[pid]["top"]]
            self.assertEqual([i["src"] for i in p.imgs], [f"../img/p/{pg}.jpg" for pg, _ in v["P"]])
            for img in p.imgs:
                w, h = map(float, img["data-mm"].split("x"))
                tw, th = map(float, img["data-true"].split("x"))
                self.assertLessEqual(w, tw, name)
                self.assertLessEqual(h, th, name)
                self.assertLessEqual(w, pw, name)
                self.assertLessEqual(h, ph, name)
                self.assertEqual(img["style"], f"width:{w}mm")
                self.assertAlmostEqual(w / h, int(img["width"]) / int(img["height"]), delta=0.02)
                self.assertTrue(img["alt"].startswith("scan of a handwritten notebook page, vf-"))
            total = sum(float(i["data-mm"].split("x")[0]) for i in p.imgs) + bs.GAP * (len(p.imgs) - 1)
            self.assertLessEqual(total, pw, name)

    def test_true_size_is_the_paper_at_the_scan_resolution(self):
        data = be.Data(ROOT)
        self.assertEqual(bs.scan_dpi(data), 300.0)
        cb = data.inp.pages["diary11"]["reader"]["sp"]["cb"]
        w, h, basis = bs.true_size(data, "diary11", (1115, 1600))
        self.assertEqual(basis, "paper")
        self.assertAlmostEqual(w, (cb[2] - cb[0]) * 25.4 / 300)
        self.assertAlmostEqual(h, (cb[3] - cb[1]) * 25.4 / 300)
        # a page with no crop box: the reader scan's own pixels at 96 to the inch
        data.inp.pages["diary11"]["reader"]["sp"].pop("cb")
        w, h, basis = bs.true_size(data, "diary11", (1115, 1600))
        self.assertEqual((basis, round(w, 3), round(h, 3)), ("pixels", round(1115 * 25.4 / 96, 3), round(1600 * 25.4 / 96, 3)))

    def test_small_page_prints_at_true_size(self):
        for paper in bs.PAPERS:
            img = parsed(self.files[f"p023-{paper}.html"]).imgs[0]
            self.assertEqual(img["data-mm"], img["data-true"])

    def test_fit_never_enlarges(self):
        self.assertEqual(bs.fit(50.0, 60.0, 100.0, 200.0), (50.0, 60.0))
        self.assertEqual(bs.fit(200.0, 100.0, 100.0, 200.0), (100.0, 50.0))
        self.assertEqual(bs.fit(100.0, 400.0, 100.0, 200.0), (50.0, 200.0))

    def test_layouts(self):
        self.assertEqual(parsed(self.files["p016-letter.html"]).page["data-layout"], "beside")
        p = parsed(self.files["p020-a4.html"])
        self.assertEqual(p.page["data-layout"], "below")
        self.assertNotIn("\n\n", p.css)
        # a long piece is set in two columns when its widest line fits half the width
        sh = bs.sheet_of(be.Data(ROOT), PIECES["p020"])
        sh["stanzas"] = [[dict(ln, em=10.0) for ln in st] for st in sh["stanzas"]]
        self.assertEqual(bs.plan("a4", sh), {"mode": "below", "columns": 2, "pt": 10.5, "fits": True})
        self.assertIn(".below .text{columns:2;", bs.css("a4", "below", 2))
        self.assertEqual(bs.layout([(1468, 409)]), "below")
        self.assertEqual(bs.layout([(1000, 1600), (1000, 1600)]), "below")

    def test_text_is_the_readers_lineation(self):
        for pid in RELEASE:
            p = parsed(self.files[f"{pid}-letter.html"])
            want = top_lines(pid)
            self.assertEqual(list(p.lines), [lid for lid, _ in want])
            for lid, raw in want:
                nodes = be.parse(raw)
                # the visible words of the line: its text with every mark's own words, no brackets
                words = "" if bs.is_quote(nodes) else html.unescape(re.sub(r"<[^>]+>", "", bs.render_nodes(nodes)))
                self.assertEqual(" ".join(p.lines[lid].split()), " ".join(words.split()), lid)
                self.assertNotIn("[[", p.lines[lid])

    def test_uncertain_readings_keep_their_marking(self):
        for pid in RELEASE:
            text = " ".join(t for _, t in top_lines(pid))
            ill = text.count("[[?]]") + text.count("[[struck: ?]]") + text.count("[[ins: ?]]")
            gs = len(re.findall(r"\[\[\? ", text))
            p = parsed(self.files[f"{pid}-a4.html"])
            self.assertEqual((p.ill, p.gs), (ill, gs), pid)
            self.assertNotIn("[[", "".join(p.poem))
        p = parsed(self.files["p016-a4.html"])
        self.assertGreater(p.ill, 0)
        self.assertGreater(p.gs, 0)
        self.assertIn(".ill{", p.css)
        self.assertIn(".gs{text-decoration:underline dotted", p.css)

    def test_colophon_is_the_catalogue_card_and_nothing_else_is_shown(self):
        data = be.Data(ROOT)
        for name, text in self.files.items():
            pid = name.rsplit("-", 1)[0]
            p = parsed(text)
            self.assertEqual(p.other, [], name)
            want = []
            for page_id, _ in PIECES[pid]["V"][PIECES[pid]["top"]]["P"]:
                card = be.page_card(data, page_id)
                want += ["\n".join(f"{k}  {v}" for k, v in card[d]) for d in be.fp.DOMAINS]
            self.assertEqual(p.domains, want, name)
            self.assertIn('<footer class="colophon">', text)
            self.assertLess(text.index('class="text"'), text.index('class="colophon"'))


ROWS_JS = r"""
const {chromium} = require('playwright'); const fs = require('fs');
(async () => {
  const b = await chromium.launch(); const p = await b.newPage(); await p.emulateMedia({media: 'print'});
  const dir = process.argv[2], out = {};
  for (const f of fs.readdirSync(dir).sort()) {
    const mm = f.endsWith('-a4.html') ? %(a4)s : %(letter)s;   // the printable width of the paper
    await p.setViewportSize({width: Math.floor(mm * 96 / 25.4), height: 1000});
    await p.goto('file://' + dir + '/' + f);
    out[f] = await p.evaluate(() => [...document.querySelectorAll('.line:not(.q)')]
      .filter(el => { const h = el.getBoundingClientRect().height, lh = parseFloat(getComputedStyle(el).lineHeight);
                      return h > lh * 1.5 || h < lh * 0.9; })   // more than one row, or an empty line collapsed
      .map(el => el.id));
  }
  await b.close(); console.log(JSON.stringify(out));
})().catch(e => { console.log(JSON.stringify({error: String(e)})); });
"""


class Lineation(unittest.TestCase):
    """Every manuscript line prints on one row (Codex and CodeRabbit review of #383)."""

    @classmethod
    def setUpClass(cls):
        cls.data = be.Data(ROOT)
        cls.sheets = {}
        for p in J["pieces"]:
            try:
                cls.sheets[p["id"]] = bs.sheet_of(cls.data, p)
            except bs.Unbuildable:
                pass

    def test_every_piece_fits_its_column(self):
        self.assertGreater(len(self.sheets), 100)
        for pid, sh in self.sheets.items():
            for paper in bs.PAPERS:
                pl = bs.plan(paper, sh)
                self.assertTrue(pl["fits"], (pid, paper))
                widest = max(ln["em"] for st in sh["stanzas"] for ln in st if ln["html"] is not None)
                self.assertLessEqual(widest * pl["pt"] * bs.PT_MM, bs.text_width(paper, pl["mode"], pl["columns"]))

    def test_a_long_line_moves_the_facsimile_above_then_shrinks_the_text(self):
        sh = json.loads(json.dumps(self.sheets["p016"]))
        line = sh["stanzas"][0][0]
        self.assertEqual(bs.plan("a4", sh)["mode"], "beside")
        line["em"] = bs.text_width("a4", "beside", 1) / (10.5 * bs.PT_MM) + 1      # too wide beside the facsimile
        self.assertEqual(bs.plan("a4", sh), {"mode": "below", "columns": 1, "pt": 10.5, "fits": True})
        line["em"] = bs.text_width("a4", "below", 1) / (9.0 * bs.PT_MM) - 0.1      # fits full width at 9 pt only
        self.assertEqual(bs.plan("a4", sh), {"mode": "below", "columns": 1, "pt": 9.0, "fits": True})
        line["em"] = bs.text_width("a4", "below", 1) / (8.0 * bs.PT_MM) + 1        # wider than the page at 8 pt
        self.assertEqual(bs.plan("a4", sh)["fits"], False)
        page = parsed(bs.render(self.data, sh, "a4")).page
        self.assertEqual((page["data-layout"], page["data-pt"], page["data-fits"]), ("below", "8.0", "no"))

    def test_an_empty_manuscript_line_keeps_its_row(self):
        p = parsed(bs.build(ROOT, release=["p048"])["p048-a4.html"])
        self.assertIn("diary30-3-1", p.lines)
        self.assertEqual(p.lines["diary30-3-1"], "")
        self.assertRegex(p.css, r"\.line\{[^}]*min-height:1\.4em")

    def test_line_width_estimate(self):
        self.assertAlmostEqual(bs.line_em("abc", 0), 3 * bs.CHAR_EM)
        self.assertAlmostEqual(bs.line_em('a<del>b</del> &amp;', 2), 4 * bs.CHAR_EM + 0.6)
        self.assertAlmostEqual(bs.line_em('<span class="ill" role="img" aria-label="illegible"></span>', 0), bs.ILL_EM)

    def test_printed_rows_in_a_browser(self):
        """The widest lines, set in Chromium at each paper's printable width, take one row each; an empty
        manuscript line (p048, diary30-3-1) keeps one row's height."""
        import shutil
        import subprocess
        if not shutil.which("node"):
            self.skipTest("node is not installed")
        widest = sorted(self.sheets, key=lambda pid: -max(ln["em"] for st in self.sheets[pid]["stanzas"]
                                                           for ln in st if ln["html"] is not None))[:6] + ["p048"]
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "broadside"
            out.mkdir()
            (Path(td) / "img").symlink_to(ROOT / "site" / "img")
            for name, text in bs.build(ROOT, release=widest).items():
                (out / name).write_text(text, encoding="utf-8")
            js = Path(td) / "rows.cjs"
            js.write_text(ROWS_JS % {"a4": bs.printable("a4")[0], "letter": bs.printable("letter")[0]})
            r = subprocess.run(["node", str(js), str(out)], capture_output=True, text=True, timeout=300)
            try:
                res = json.loads(r.stdout.strip().splitlines()[-1])
            except (IndexError, ValueError):
                self.skipTest(f"playwright did not run: {r.stderr.strip()[:200]}")
            if "error" in res:
                self.skipTest(f"playwright/Chromium not available: {res['error'][:200]}")
            self.assertEqual(len(res), 2 * len(widest))
            self.assertEqual({f: ids for f, ids in res.items() if ids}, {})


class Refusals(unittest.TestCase):
    def test_repository_release_list(self):
        released = sorted(set(json.loads((ROOT / "release" / "public.json").read_text())["pieces"]))
        names = bs.build(ROOT)
        self.assertEqual(sorted(names), sorted(f"{p}-{paper}.html" for p in released for paper in bs.PAPERS))

    def test_committed_sheets_match_a_fresh_build(self):
        code, out, _ = run("--check")
        self.assertEqual(code, 0, out)

    def test_unreleased_piece_is_refused(self):
        with self.assertRaises(bs.Refused):
            bs.build(ROOT, release=["p016"], pieces=["p023"])
        with self.assertRaises(bs.Refused):
            bs.build(ROOT, release=[], pieces=["p001"])
        self.assertEqual(sorted(bs.build(ROOT, release=["p016"], pieces=["p016"])), ["p016-a4.html", "p016-letter.html"])

    def test_cli_refuses_unreleased_and_unknown(self):
        with tempfile.TemporaryDirectory() as td:
            rel = Path(td) / "public.json"
            rel.write_text(json.dumps({"pieces": ["p016"]}))
            out = Path(td) / "out"
            code, _, err = run("--release", rel, "--out", out, "--piece", "p023")
            self.assertEqual(code, 3)
            self.assertIn("not released", err)
            self.assertFalse(out.exists())
            rel.write_text(json.dumps({"pieces": ["p016", "nope"]}))
            code, _, err = run("--release", rel, "--out", out)
            self.assertEqual(code, 2)
            self.assertIn("nope", err)
            self.assertFalse(out.exists())

    def test_a_missing_or_malformed_release_list_is_refused_and_nothing_removed(self):
        with tempfile.TemporaryDirectory() as td:
            rel, out = Path(td) / "public.json", Path(td) / "out"
            rel.write_text(json.dumps({"pieces": ["p023"]}))
            self.assertEqual(run("--release", rel, "--out", out)[0], 0)
            before = sorted(p.name for p in out.iterdir())
            for body in (None, {}, {"pieces": "p023"}, ["p023"]):
                if body is None:
                    rel.unlink()
                else:
                    rel.write_text(json.dumps(body))
                code, _, err = run("--release", rel, "--out", out)
                self.assertEqual(code, 2, body)
                self.assertIn("refused", err)
                self.assertEqual(sorted(p.name for p in out.iterdir()), before, body)
            rel.write_text(json.dumps({"pieces": []}))          # an explicit empty list withdraws every sheet
            self.assertEqual(run("--release", rel, "--out", out)[0], 0)
            self.assertEqual(list(out.iterdir()), [])

    def test_write_removes_sheets_no_longer_released(self):
        with tempfile.TemporaryDirectory() as td:
            rel, out = Path(td) / "public.json", Path(td) / "out"
            rel.write_text(json.dumps({"pieces": ["p016", "p023"]}))
            self.assertEqual(run("--release", rel, "--out", out)[0], 0)
            self.assertEqual(sorted(p.name for p in out.iterdir()),
                             ["p016-a4.html", "p016-letter.html", "p023-a4.html", "p023-letter.html"])
            self.assertEqual(run("--release", rel, "--out", out, "--check")[0], 0)
            rel.write_text(json.dumps({"pieces": ["p023"]}))
            self.assertEqual(run("--release", rel, "--out", out, "--check")[0], 1)
            self.assertEqual(run("--release", rel, "--out", out)[0], 0)
            self.assertEqual(sorted(p.name for p in out.iterdir()), ["p023-a4.html", "p023-letter.html"])

    def test_a_release_list_that_is_not_json_exits_2_without_a_traceback(self):
        with tempfile.TemporaryDirectory() as td:
            rel, out = Path(td) / "public.json", Path(td) / "out"
            for raw in (b'{"pieces": ["p023",]}', b"", b"\xff\xfe not text"):
                rel.write_bytes(raw)
                code, _, err = run("--release", rel, "--out", out)
                self.assertEqual(code, 2, raw)
                self.assertIn("refused: public.json: not valid JSON", err)
                self.assertNotIn("Traceback", err)
                self.assertFalse(out.exists())
            rel.write_text('{"pieces": [')
            with self.assertRaisesRegex(bs.Unbuildable, r"public\.json: not valid JSON \(line 1, column 13"):
                bs.load_release(rel)

    def test_out_elsewhere_keeps_every_image_path_working(self):
        with tempfile.TemporaryDirectory() as td:
            rel = Path(td) / "public.json"
            rel.write_text(json.dumps({"pieces": ["p020"]}))
            for out in (Path(td) / "out", Path(td) / "a" / "b" / "c", ROOT / "site" / "broadside"):
                if out == ROOT / "site" / "broadside":
                    self.assertEqual(bs.img_base(ROOT, out), bs.IMG_BASE)  # the committed sheets keep ../img/p
                    continue
                self.assertEqual(run("--release", rel, "--out", out)[0], 0)
                sheets = sorted(out.iterdir())
                self.assertEqual([p.name for p in sheets], ["p020-a4.html", "p020-letter.html"])
                for sheet in sheets:
                    srcs = re.findall(r'<img src="([^"]+)"', sheet.read_text(encoding="utf-8"))
                    self.assertEqual(len(srcs), len(PIECES["p020"]["V"][PIECES["p020"]["top"]]["P"]))
                    for src in srcs:
                        self.assertFalse(src.startswith("/"), src)  # relative, never an absolute local path
                        target = (out / unquote(html.unescape(src))).resolve()
                        self.assertTrue(target.is_file(), src)
                        self.assertEqual(target.parent, (ROOT / "site" / "img" / "p").resolve())
                self.assertEqual(run("--release", rel, "--out", out, "--check")[0], 0)

    def test_out_with_spaces_in_the_path_is_url_encoded(self):
        with tempfile.TemporaryDirectory() as td:
            # a root whose path holds a space: the link encodes it, and decoding it finds the directory
            spaced = Path(td) / "my root"
            (spaced / "site" / "img" / "p").mkdir(parents=True)
            self.assertEqual(bs.img_base(spaced, Path(td) / "out"), "../my%20root/site/img/p")
            self.assertTrue((Path(td) / "out" / unquote("../my%20root/site/img/p")).resolve().is_dir())
            rel = Path(td) / "public.json"
            rel.write_text(json.dumps({"pieces": ["p023"]}))
            out = Path(td) / "with space" / "out"
            self.assertEqual(run("--release", rel, "--out", out)[0], 0)
            for sheet in sorted(out.iterdir()):
                for src in re.findall(r'<img src="([^"]+)"', sheet.read_text(encoding="utf-8")):
                    self.assertNotIn(" ", src)
                    self.assertTrue((out / unquote(html.unescape(src))).resolve().is_file(), src)

    def test_out_on_another_drive_is_refused_without_a_traceback(self):
        with tempfile.TemporaryDirectory() as td:
            rel, out = Path(td) / "public.json", Path(td) / "out"
            rel.write_text(json.dumps({"pieces": ["p023"]}))
            with mock.patch.object(bs.os.path, "relpath", side_effect=ValueError("path is on mount 'D:', start on mount 'C:'")):
                code, _, err = run("--release", rel, "--out", out)
            self.assertEqual(code, 2)
            self.assertIn("refused: --out", err)
            self.assertIn("another drive", err)
            self.assertNotIn("Traceback", err)
            self.assertFalse(out.exists())

    def test_a_released_piece_without_a_notebook_facsimile_is_refused(self):
        data = be.Data(ROOT)
        piece = json.loads(json.dumps(PIECES["p016"]))
        piece["V"][piece["top"]]["s"] = "t"
        with self.assertRaises(bs.Unbuildable):
            bs.sheet_of(data, piece)


if __name__ == "__main__":
    unittest.main()
