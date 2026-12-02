"""Tests for tools/public_guard.py (#299): one fixture per rule, plus a clean pass.

Every test builds a small throwaway git repository with its own synthetic corpus, credit and
release lists, commits a base on main, then makes a change on a work branch. No real poem text,
name or path appears here; the path and address samples are assembled at run time so this file
itself passes the guard.
"""
import io
import json
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import public_guard as pg  # noqa: E402

CREDIT = "Ada Quill Marrow"
# synthetic lines: piece q1 (released, page pa), q2 (unreleased, page pb), q3 (released but flagged, page pc)
RELEASED = "the lantern keeps its slow orange counsel"
UNRELEASED = "a heron folds the river into seven quiet pages"
FLAGGED = "under the stair the clocks rehearse their weather"
SHORT = "small grey moth"
VOL = "/" + "Volumes" + "/Archive/intake/a.json"
HOME = "/" + "Users" + "/someone/Desktop/notes.txt"
MAIL = "someone" + "@" + "mailhost.net"
OTHER = "Jo" + " Someone"


def canonical():
    pages = [{"id": "pa"}, {"id": "pb"}, {"id": "pc"}]
    blocks = [{"id": f"{p}-block-0", "pageId": p} for p in ("pa", "pb", "pc")]
    lines = [
        {"id": "pa-0-0", "pageId": "pa", "blockId": "pa-block-0", "originalText": RELEASED, "readerOriginalText": RELEASED},
        {"id": "pb-0-0", "pageId": "pb", "blockId": "pb-block-0", "originalText": UNRELEASED, "readerOriginalText": UNRELEASED},
        {"id": "pb-0-1", "pageId": "pb", "blockId": "pb-block-0", "originalText": SHORT, "readerOriginalText": SHORT},
        {"id": "pc-0-0", "pageId": "pc", "blockId": "pc-block-0", "originalText": FLAGGED, "readerOriginalText": FLAGGED},
    ]
    pieces = [{"id": "q1", "versionIds": ["q1-pa-0"]}, {"id": "q2", "versionIds": ["q2-pb-0"]},
              {"id": "q3", "versionIds": ["q3-pc-0"]}]
    versions = [{"id": f"q{i}-{p}-0", "pieceId": f"q{i}", "members": [{"pageId": p, "blockIds": [f"{p}-block-0"]}]}
                for i, p in ((1, "pa"), (2, "pb"), (3, "pc"))]
    return {"pages": pages, "blocks": blocks, "lines": lines, "pieces": pieces, "versions": versions,
            "reviews": {"current": {"pb-0-0": {"status": "corrected", "original": UNRELEASED,
                                               "text": "a heron folds the river into eight quiet pages"}}}}


def jpeg(exif=False):
    from PIL import Image
    buf = io.BytesIO()
    im = Image.new("RGB", (8, 8), "white")
    if exif:
        ex = Image.Exif()
        ex[0x010F] = "SomeCamera"
        im.save(buf, "JPEG", exif=ex.tobytes())
    else:
        im.save(buf, "JPEG")
    return buf.getvalue()


def png(text_chunk=False):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    raw = b"".join(b"\0" + b"\xff" * 3 for _ in range(1))
    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
    if text_chunk:
        out += chunk(b"tEXt", b"Author\0someone")
    return out + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def webp(exif=False):
    from PIL import Image
    buf = io.BytesIO()
    im = Image.new("RGB", (8, 8), "white")
    if exif:
        ex = Image.Exif()
        ex[0x010F] = "SomeCamera"
        im.save(buf, "WEBP", exif=ex.tobytes())
    else:
        im.save(buf, "WEBP")
    return buf.getvalue()


def gif(comment=False):
    from PIL import Image
    buf = io.BytesIO()
    im = Image.new("P", (4, 4), 0)
    if comment:
        im.save(buf, "GIF", comment=b"made by someone")
    else:
        im.save(buf, "GIF")
    return buf.getvalue()


class Repo:
    def __init__(self, tmp):
        self.root = Path(tmp)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "guard-test" + "@" + "example.com")
        self.git("config", "user.name", "guard test")
        self.write("source/canonical.json", json.dumps(canonical(), indent=1))
        self.write("studio/data/review.json", json.dumps({"flagged": [{"key": "vis-pc", "page": "pc", "spread": False}]}))
        self.write("studio/notes.html", f'<input id="credit" required autocomplete="off" value="{CREDIT}">\n')
        self.write("release/public.json", json.dumps({"pieces": ["q1", "q3"]}))
        self.write("release/facsimile/posted.json", json.dumps({"posted": {}}))
        self.write("docs/notes.md", "# Notes\n\nkept line\n" + f"stored under {VOL}\n" + f"an old line: {UNRELEASED}\n")
        self.commit("base")
        self.git("checkout", "-q", "-b", "work")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True, text=True).stdout

    def write(self, rel, content):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            p.write_bytes(content)
        else:
            p.write_text(content, encoding="utf-8")

    def commit(self, msg):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg)

    def guard(self):
        findings, _ = pg.guard(self.root)
        return findings

    def rules(self):
        return sorted({(w, r) for w, r, _ in self.guard()})


class GuardTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Repo(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    # ---------------------------------------------------------- clean pass

    def test_clean_change_passes(self):
        self.repo.write("docs/plan.md", "# Plan\n\nA plain technical note about the build.\n")
        self.repo.write("site/img/p/pa.jpg", jpeg())
        self.repo.write("site/img/a.png", png())
        self.repo.commit("add a plan")
        self.assertEqual(self.repo.guard(), [])
        out = io.StringIO()
        with redirect_stdout(out):
            code = pg.main(["--root", str(self.repo.root)])
        self.assertEqual(code, pg.EXIT_OK)
        self.assertTrue(out.getvalue().endswith("1 commit(s): OK\n"), out.getvalue())

    def test_no_change_passes(self):
        self.assertEqual(self.repo.guard(), [])

    def test_committed_then_deleted_disclosure_is_still_found(self):
        self.repo.write("docs/transient.md", "temporary " + HOME + "\n")
        self.repo.commit("temporary file")
        (self.repo.root / "docs" / "transient.md").unlink()
        self.repo.commit("remove temporary file")
        self.assertIn("local-path", {r for _, r, _ in self.repo.guard()})

    def test_base_file_edited_then_deleted_reports_only_what_the_branch_added(self):
        notes = self.repo.root / "docs" / "notes.md"
        notes.write_text(notes.read_text(encoding="utf-8") + "a harmless note\n", encoding="utf-8")
        self.repo.commit("append a note")
        notes.unlink()
        self.repo.commit("remove the notes")
        self.assertEqual([w for w, _, _ in self.repo.guard() if "notes.md" in w], [])

    def test_renamed_then_deleted_file_compares_with_its_old_path(self):
        notes = self.repo.root / "docs" / "notes.md"
        moved = self.repo.root / "docs" / "kept" / "notes.md"
        moved.parent.mkdir()
        moved.write_text(notes.read_text(encoding="utf-8") + "a harmless note\n", encoding="utf-8")
        notes.unlink()
        self.repo.commit("move the notes")
        moved.unlink()
        self.repo.commit("remove the notes")
        self.assertEqual([w for w, _, _ in self.repo.guard() if "notes.md" in w], [])

    def test_disclosure_edited_out_of_a_kept_file_is_still_found(self):
        self.repo.write("docs/plan.md", "# Plan\n\nbuilt from " + HOME + "\n")
        self.repo.commit("plan")
        self.repo.write("docs/plan.md", "# Plan\n\nbuilt from the repository\n")
        self.repo.commit("drop the path")
        found = [(w, r) for w, r, _ in self.repo.guard()]
        self.assertTrue(any(w.startswith("commit:") and "docs/plan.md" in w and r == "local-path" for w, r in found), found)

    def test_line_still_in_the_final_file_is_reported_once(self):
        self.repo.write("docs/plan.md", "# Plan\n\nbuilt from " + HOME + "\n")
        self.repo.commit("plan")
        self.repo.write("docs/plan.md", "# Plan\n\nbuilt from " + HOME + "\nmore\n")
        self.repo.commit("more")
        found = [w for w, r, _ in self.repo.guard() if r == "local-path"]
        self.assertEqual(found, ["docs/plan.md:3"])

    def test_private_export_committed_then_deleted_is_found(self):
        self.repo.write("docs/notes.enex", "<en-export></en-export>\n")
        self.repo.commit("export")
        (self.repo.root / "docs" / "notes.enex").unlink()
        self.repo.commit("remove export")
        found = [(w, r) for w, r, _ in self.repo.guard()]
        self.assertIn("private-export", {r for _, r in found})
        self.assertTrue(all(w.startswith("commit:") for w, r in found if r == "private-export"))

    def test_image_metadata_in_a_replaced_version_is_found(self):
        self.repo.write("site/img/x.jpg", jpeg(exif=True))
        self.repo.commit("image with metadata")
        self.repo.write("site/img/x.jpg", jpeg())
        self.repo.commit("strip the metadata")
        found = [(w, r) for w, r, _ in self.repo.guard()]
        self.assertTrue(any(w.startswith("commit:") and r == "image-metadata" for w, r in found), found)

    def test_json_escaped_windows_path_is_found(self):
        value = "C:" + chr(92) + "Users" + chr(92) + "someone" + chr(92) + "notes.txt"
        self.repo.write("docs/config.json", json.dumps({"path": value}))
        self.repo.commit("configuration")
        self.assertIn("local-path", {r for _, r, _ in self.repo.guard()})

    # ---------------------------------------------------------- image-metadata

    def test_image_metadata(self):
        self.repo.write("site/img/x.jpg", jpeg(exif=True))
        self.repo.write("site/img/y.png", png(text_chunk=True))
        self.repo.write("site/img/z.webp", webp(exif=True))
        self.repo.write("site/img/w.gif", gif(comment=True))
        self.repo.write("site/img/clean.webp", webp())
        self.repo.write("site/img/clean.gif", gif())
        self.repo.commit("images")
        got = self.repo.guard()
        self.assertEqual([(w, r) for w, r, _ in got],
                         [(f"site/img/{n}:0", "image-metadata") for n in ("w.gif", "x.jpg", "y.png", "z.webp")])
        self.assertIn("APP1 (Exif/XMP)", dict((w, m) for w, _, m in got)["site/img/x.jpg:0"])
        self.assertIn("tEXt", dict((w, m) for w, _, m in got)["site/img/y.png:0"])

    def test_unreadable_image_is_a_finding(self):
        self.repo.write("site/img/broken.jpg", b"not an image at all")
        self.repo.commit("broken")
        self.assertEqual(self.repo.rules(), [("site/img/broken.jpg:0", "image-metadata")])

    # ---------------------------------------------------------- raw-photo

    def test_raw_photo(self):
        self.repo.write("docs/a.heic", b"\0\0\0\x18ftypheic")
        self.repo.write("docs/IMG_4821.jpg", jpeg())
        self.repo.write("docs/scan.tiff", b"II*\0")
        self.repo.commit("photos")
        self.assertEqual(self.repo.rules(), [("docs/IMG_4821.jpg:0", "raw-photo"), ("docs/a.heic:0", "raw-photo"),
                                             ("docs/scan.tiff:0", "raw-photo")])

    # ---------------------------------------------------------- private-export

    def test_private_export(self):
        self.repo.write("docs/ios_notes.json", "{}\n")
        self.repo.write("docs/page.hocr", "<html></html>\n")
        self.repo.write("docs/dump.json", '{\n  "photo_id": "x",\n  "ocr_text": "...",\n  "Folder": "y"\n}\n')
        self.repo.write("docs/backup.json", '{"format": "versforms-notes-backup", "version": 1}\n')
        self.repo.write("tools/fixture.py", 'ROW = {"ocr_text": "fixture in code is not a JSON export"}\n')
        self.repo.commit("exports")
        got = self.repo.guard()
        self.assertEqual([(w, r) for w, r, _ in got], [
            ("docs/backup.json:1", "private-export"),
            ("docs/dump.json:3", "private-export"), ("docs/dump.json:4", "private-export"),
            ("docs/ios_notes.json:0", "private-export"), ("docs/page.hocr:0", "private-export")])
        self.assertIn('"ocr_text"', got[1][2])
        self.assertIn('"folder"', got[2][2])

    # ---------------------------------------------------------- local-path

    def test_local_path(self):
        self.repo.write("docs/how.md", f"# How\n\nopen {HOME} first\nthen C:" + "\\" + "Users" + "\\someone\\x\n")
        self.repo.commit("how")
        self.assertEqual(self.repo.rules(), [("docs/how.md:3", "local-path"), ("docs/how.md:4", "local-path")])

    def test_local_path_already_in_the_base_tree_passes(self):
        self.repo.write("tools/x.py", f'DEFAULT = "{VOL}"\n')
        self.repo.commit("reuse a recorded path")
        self.assertEqual(self.repo.guard(), [])

    def test_local_path_in_an_untracked_file(self):
        self.repo.write("docs/scratch.md", f"see {HOME}\n")
        self.assertEqual(self.repo.rules(), [("docs/scratch.md:1", "local-path")])

    # ---------------------------------------------------------- unreleased-text

    def test_unreleased_text(self):
        self.repo.write("docs/essay.md", "# Essay\n\n" + UNRELEASED.upper() + ", it said.\n" + FLAGGED + "\n"
                        + RELEASED + "\n" + SHORT + "\n" + "A heron folds the river into eight quiet pages\n")
        self.repo.commit("essay")
        got = self.repo.guard()
        self.assertEqual([(w, r) for w, r, _ in got], [("docs/essay.md:3", "unreleased-text"),
                                                       ("docs/essay.md:4", "unreleased-text"),
                                                       ("docs/essay.md:7", "unreleased-text")])
        self.assertEqual(got[0][2], "carries line pb-0-0 (q2, unreleased)")
        self.assertEqual(got[1][2], "carries line pc-0-0 (q3, flagged)")

    def test_released_piece_publishes_its_top_version(self):
        # q1's stack is [an earlier draft on pb, the top on pa]: post_poem
        # publishes reader.top, so pa's line is public and pb's is not.
        canon = canonical()
        canon["pieces"] = [{"id": "q1", "versionIds": ["q1-pb-0", "q1-pa-0"], "reader": {"id": "q1", "top": 1}},
                           {"id": "q3", "versionIds": ["q3-pc-0"]}]
        canon["versions"].append({"id": "q1-pb-0", "pieceId": "q1",
                                  "members": [{"pageId": "pb", "blockIds": ["pb-block-0"]}]})
        canon["versions"] = [v for v in canon["versions"] if v["id"] != "q2-pb-0"]
        self.repo.write("source/canonical.json", json.dumps(canon, indent=1))
        self.repo.write("docs/essay.md", RELEASED + "\n" + UNRELEASED + "\n")
        self.repo.commit("essay")
        got = self.repo.guard()
        self.assertEqual([(w, r) for w, r, _ in got if r == "unreleased-text"], [("docs/essay.md:2", "unreleased-text")])

    def test_unreleased_text_in_the_corpus_folders_passes(self):
        self.repo.write("site/data/j.json", json.dumps({"lines": [UNRELEASED, FLAGGED]}) + "\n")
        self.repo.commit("rebuild")
        self.assertEqual(self.repo.guard(), [])

    def test_unreleased_text_in_a_commit_message(self):
        self.repo.write("docs/plan.md", "a plain note\n")
        self.repo.commit("quote\n\n" + UNRELEASED)
        sha = self.repo.git("rev-parse", "HEAD").strip()[:12]
        self.assertEqual(self.repo.rules(), [(f"commit:{sha}:3", "unreleased-text")])

    def test_a_line_already_in_the_base_file_is_not_new(self):
        self.repo.write("docs/notes.md", "# Notes\n\n" + f"an old line: {UNRELEASED}\n" + "kept line\nnew line\n"
                        + f"stored under {VOL}\n")
        self.repo.commit("reorder")
        self.assertEqual(self.repo.guard(), [])

    # ---------------------------------------------------------- personal-name

    def test_personal_name(self):
        self.repo.write("docs/people.md", "\n".join([
            f"write to {MAIL}",                                  # 1 e-mail
            "Co-Authored-By: a bot <no" + "reply@example.org>",  # 2 no-reply passes
            "thanks to Marrow for the scans",                    # 3 surname outside the credit
            f"(c) and © {CREDIT}.",                              # 4 the recorded credit passes
            "\u00a9 2026 " + OTHER,                              # 5 another name in a copyright line
        ]) + "\n")
        author, creator = '"author"', '"creator"'
        self.repo.write("docs/meta.json", "{\n" + f'{author}: "{CREDIT}",\n' + f'{creator}: "{OTHER}"\n' + "}\n")
        self.repo.commit("names")
        self.assertEqual(self.repo.rules(), [("docs/meta.json:3", "personal-name"), ("docs/people.md:1", "personal-name"),
                                             ("docs/people.md:3", "personal-name"), ("docs/people.md:5", "personal-name")])

    def test_personal_name_in_a_commit_message(self):
        self.repo.write("docs/plan.md", "a plain note\n")
        self.repo.commit(f"note\n\nasked {MAIL}")
        sha = self.repo.git("rev-parse", "HEAD").strip()[:12]
        self.assertEqual(self.repo.rules(), [(f"commit:{sha}:3", "personal-name")])

    # ---------------------------------------------------------- output

    def test_output_is_sorted_deterministic_and_quotes_nothing(self):
        self.repo.write("docs/z.md", f"{UNRELEASED}\n{HOME}\n{MAIL}\n")
        self.repo.write("docs/a.md", f"{HOME}\n")
        self.repo.write("docs/IMG_0001.jpg", jpeg(exif=True))
        self.repo.commit("mixed")
        runs = []
        for _ in range(2):
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(pg.main(["--root", str(self.repo.root)]), pg.EXIT_FINDINGS)
            runs.append(out.getvalue())
        self.assertEqual(runs[0], runs[1])
        lines = runs[0].splitlines()
        self.assertEqual(lines[:-1], [
            "docs/IMG_0001.jpg:0: image-metadata: carries APP1 (Exif/XMP)",
            "docs/IMG_0001.jpg:0: raw-photo: an image still carrying a camera's file name",
            "docs/a.md:1: local-path: a local filesystem path",
            "docs/z.md:1: unreleased-text: carries line pb-0-0 (q2, unreleased)",
            "docs/z.md:2: local-path: a local filesystem path",
            "docs/z.md:3: personal-name: an e-mail address",
        ])
        for secret in (UNRELEASED, HOME, MAIL, "someone"):
            self.assertNotIn(secret, runs[0])

    def test_explicit_base(self):
        self.repo.write("docs/a.md", f"{HOME}\n")
        self.repo.commit("one")
        head = self.repo.git("rev-parse", "HEAD").strip()
        self.assertEqual(pg.guard(self.repo.root, head)[0], [])
        self.assertEqual(len(pg.guard(self.repo.root, "main")[0]), 1)

    def test_unreadable_inputs_and_usage(self):
        (self.repo.root / "source" / "canonical.json").write_text("{", encoding="utf-8")
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(pg.main(["--root", str(self.repo.root)]), pg.EXIT_STOP)
            self.assertEqual(pg.main(["--root", str(self.repo.root), "--base", "no-such-ref"]), pg.EXIT_STOP)
            self.assertEqual(pg.main(["--bogus"]), pg.EXIT_USAGE)
        self.assertIn("STOP", err.getvalue())

    def test_missing_credit_stops(self):
        (self.repo.root / "studio" / "notes.html").write_text("<p></p>\n", encoding="utf-8")
        with self.assertRaises(pg.Stop):
            pg.guard(self.repo.root)


class SelfTest(unittest.TestCase):
    def test_the_guard_source_does_not_match_its_own_path_pattern(self):
        src = Path(pg.__file__).read_text(encoding="utf-8")
        self.assertIsNone(pg.LOCAL_PATH_RE.search(src))

    def test_private_keys_come_from_match_witnesses(self):
        import match_witnesses
        self.assertTrue(set(pg.PRIVATE_KEYS) < match_witnesses.FORBIDDEN_PUBLIC_KEYS)
        self.assertIn("ocr_text", pg.PRIVATE_KEYS)
        self.assertNotIn("text", pg.PRIVATE_KEYS)


if __name__ == "__main__":
    unittest.main()
