"""tools/image_metadata_audit.py (#692): synthetic images only, no real scans."""
import io
import struct
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import image_metadata_audit as audit  # noqa: E402


def pixels():
    return Image.new("RGB", (8, 8), (200, 190, 170))


def save(fmt, **kw):
    buf = io.BytesIO()
    pixels().save(buf, fmt, **kw)
    return buf.getvalue()


def jpeg_with(marker, payload=b"synthetic"):
    data = save("JPEG")
    seg = b"\xff" + bytes([marker]) + struct.pack(">H", len(payload) + 2) + payload
    return data[:2] + seg + data[2:]


def png_with(kind, payload=b"k\x00synthetic"):
    data = save("PNG")
    chunk = struct.pack(">I", len(payload)) + kind + payload + b"\0\0\0\0"
    i = data.index(b"IDAT") - 4
    return data[:i] + chunk + data[i:]


def riff(chunks):
    body = b"WEBP" + b"".join(k + struct.pack("<I", len(v)) + v + (b"\0" if len(v) & 1 else b"") for k, v in chunks)
    return b"RIFF" + struct.pack("<I", len(body)) + body


def webp_with(kind, flag=0):
    clean = save("WEBP", lossless=True)
    image = clean[12:]  # the VP8L chunk
    vp8x = b"VP8X" + struct.pack("<I", 10) + bytes([flag, 0, 0, 0]) + b"\x07\0\0\x07\0\0"
    extra = kind + struct.pack("<I", 9) + b"synthetic" + b"\0" if kind else b""
    body = b"WEBP" + vp8x + image + extra
    return b"RIFF" + struct.pack("<I", len(body)) + body


class AuditBytes(unittest.TestCase):
    def test_clean_images_pass(self):
        self.assertEqual([], audit.audit_bytes(save("JPEG"), "jpeg"))
        self.assertEqual([], audit.audit_bytes(save("PNG"), "png"))
        self.assertEqual([], audit.audit_bytes(save("WEBP"), "webp"))
        self.assertEqual([], audit.audit_bytes(save("WEBP", lossless=True), "webp"))

    def test_jpeg_segment_kinds(self):
        for marker, word in ((0xE1, "APP1"), (0xE2, "APP2"), (0xED, "APP13"), (0xFE, "COM"), (0xEB, "APP11")):
            with self.subTest(marker=hex(marker)):
                found = audit.audit_bytes(jpeg_with(marker), "jpeg")
                self.assertTrue(any(word in f for f in found), found)

    def test_jpeg_segment_after_the_scan_is_found(self):
        data = save("JPEG")
        self.assertEqual(b"\xff\xd9", data[-2:])
        com = b"\xff\xfe" + struct.pack(">H", 11) + b"synthetic"
        self.assertEqual(["COM (comment)"], audit.audit_bytes(data[:-2] + com + data[-2:], "jpeg"))
        self.assertEqual([], audit.audit_bytes(save("JPEG", progressive=True), "jpeg"))

    def test_jpeg_cut_before_eoi_is_an_error(self):
        with self.assertRaises(ValueError):
            audit.audit_bytes(save("JPEG")[:-2], "jpeg")

    def test_webp_cut_at_a_chunk_boundary_is_an_error(self):
        whole = save("WEBP", lossless=True)
        for cut in (12, 16, len(whole) - 1):
            with self.subTest(cut=cut), self.assertRaises(ValueError):
                audit.audit_bytes(whole[:cut], "webp")

    def test_png_chunk_kinds(self):
        for kind in (b"tEXt", b"iTXt", b"zTXt", b"eXIf", b"iCCP"):
            with self.subTest(kind=kind):
                found = audit.audit_bytes(png_with(kind), "png")
                self.assertEqual(1, len(found))
                self.assertIn(kind.decode(), found[0])

    def test_pillow_written_png_text_is_found(self):
        from PIL import PngImagePlugin
        info = PngImagePlugin.PngInfo()
        info.add_text("Software", "synthetic-camera-app")
        buf = io.BytesIO()
        pixels().save(buf, "PNG", pnginfo=info)
        self.assertTrue(audit.audit_bytes(buf.getvalue(), "png"))

    def test_webp_chunk_kinds(self):
        for kind, word in ((b"EXIF", "EXIF"), (b"XMP ", "XMP"), (b"ICCP", "ICCP")):
            with self.subTest(kind=kind):
                found = audit.audit_bytes(webp_with(kind), "webp")
                self.assertTrue(any(word in f for f in found), found)

    def test_webp_extended_header_flags(self):
        found = audit.audit_bytes(webp_with(b"", flag=0x20 | 0x08 | 0x04), "webp")
        self.assertEqual({"VP8X ICC flag", "VP8X Exif flag", "VP8X XMP flag"}, set(found))
        self.assertEqual([], audit.audit_bytes(webp_with(b""), "webp"))

    def test_pillow_written_webp_exif_is_found(self):
        buf = io.BytesIO()
        pixels().save(buf, "WEBP", exif=b"Exif\0\0synthetic")
        self.assertTrue(audit.audit_bytes(buf.getvalue(), "webp"))

    def test_wrong_or_cut_files_are_errors(self):
        for data, kind in ((b"not an image", "jpeg"), (b"not an image", "png"), (b"not an image", "webp"),
                           (save("PNG")[:40], "png"), (save("WEBP", lossless=True)[:-9], "webp")):
            with self.subTest(kind=kind, size=len(data)):
                with self.assertRaises(ValueError):
                    audit.audit_bytes(data, kind)


class AuditBuild(unittest.TestCase):
    def build(self, files):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for rel, data in files.items():
            path = Path(tmp.name) / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        return Path(tmp.name)

    def test_clean_build_and_each_dirty_file_is_named(self):
        clean = {"img/a.jpg": save("JPEG"), "share/p001.png": save("PNG"), "img/w/a.webp": save("WEBP"),
                 "icons/icon.png": save("PNG"), "data/j.json": b"{}"}
        count, problems = audit.audit_build(self.build(clean))
        self.assertEqual((4, []), (count, problems))
        dirty = dict(clean, **{"img/b.jpg": jpeg_with(0xE1), "share/p002.png": png_with(b"tEXt"),
                               "img/w/b.webp": webp_with(b"XMP ")})
        count, problems = audit.audit_build(self.build(dirty))
        self.assertEqual(7, count)
        self.assertEqual(["img/b.jpg", "img/w/b.webp", "share/p002.png"], sorted(p.split(":")[0] for p in problems))

    def test_main_exit_codes(self):
        self.assertEqual(0, audit.main([str(self.build({"a.png": save("PNG")}))]))
        self.assertEqual(1, audit.main([str(self.build({"a.jpg": jpeg_with(0xFE)}))]))
        self.assertEqual(1, audit.main([str(self.build({"a.jpg": b"junk"}))]))
        self.assertEqual(1, audit.main([str(self.build({"data/j.json": b"{}"}))]))  # no images proves nothing
        self.assertEqual(2, audit.main([str(Path(tempfile.gettempdir()) / "no-such-build-dir-692")]))

    def test_reuses_the_facsimile_gate_marker_table(self):
        import facsimile_gate
        self.assertIs(audit.METADATA_MARKERS, facsimile_gate.METADATA_MARKERS)


class FixtureBuild(unittest.TestCase):
    def test_real_run_over_the_fixture_release_is_clean(self):
        import json
        release = json.loads(audit.FIXTURE_RELEASE.read_text(encoding="utf-8"))
        self.assertTrue(release["pieces"])
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            audit.build_fixture(out)
            count, problems = audit.audit_build(out)
        self.assertGreater(count, 0)
        self.assertEqual([], problems)


if __name__ == "__main__":
    unittest.main()
