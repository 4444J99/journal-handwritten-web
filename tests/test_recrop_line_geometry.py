#!/usr/bin/env python3
"""Line geometry follows the recropped page frames (issue #826).

    python3 -m unittest tests.test_recrop_line_geometry -v

diary48 and diary53a carry line boxes. Their frames were enlarged to the whole
page, so each normalized box must still land on the same spread pixels as
before the recrop. The expected spread pixels come from the pre-recrop frames
and boxes (diary48 frame 280,210..1665,1859 and first box y 0.0289; diary53a
frame 1793,657..3178,2418 and first box y 0.0125).
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOLERANCE = 3.0  # spread pixels; boxes are rounded to four decimals


def page(pid):
    j = json.loads((ROOT / "site/data/j.json").read_text(encoding="utf-8"))
    return next(p for p in j["pages"] if p["id"] == pid)


class RecropLineGeometry(unittest.TestCase):
    def spread_y(self, pid, row):
        cb = page(pid)["sp"]["cb"]
        return cb[1] + row[3] * (cb[3] - cb[1])

    def test_diary48_first_line_stays_on_its_handwriting(self):
        p = page("diary48")
        self.assertEqual(p["sp"]["cb"], [215, 12, 1790, 2461])
        self.assertAlmostEqual(self.spread_y("diary48", p["x"][0]), 210 + 0.0289 * 1649, delta=TOLERANCE)

    def test_diary53a_first_line_stays_on_its_handwriting(self):
        p = page("diary53a")
        self.assertEqual(p["sp"]["cb"], [1784, 9, 3289, 2458])
        self.assertAlmostEqual(self.spread_y("diary53a", p["x"][0]), 657 + 0.0125 * 1761, delta=TOLERANCE)

    def test_boxes_are_inside_the_frame_in_all_three_records(self):
        review = json.loads((ROOT / "studio/data/review.json").read_text(encoding="utf-8"))
        canonical = json.loads((ROOT / "source/canonical.json").read_text(encoding="utf-8"))
        for pid in ("diary48", "diary53a"):
            rows = {f"{pid}-{r[0]}-{r[1]}": r for r in page(pid)["x"]}
            boxes = {ln["id"]: ln["box"] for pg in review["pages"] if pg["id"] == pid
                     for bl in pg["blocks"] for ln in bl["lines"] if ln.get("box")}
            geo = {ln["id"]: ln["geometry"] for ln in canonical["lines"]
                   if ln["pageId"] == pid and ln["geometry"].get("readerRow")}
            self.assertEqual(set(rows), set(boxes))
            self.assertEqual(set(rows), set(geo))
            for lid, row in rows.items():
                self.assertEqual(row[2:6], boxes[lid], lid)
                self.assertEqual(geo[lid]["readerRow"], row, lid)
                self.assertEqual(geo[lid]["studioBox"], boxes[lid], lid)
                self.assertTrue(0 <= row[3] < row[5] <= 1 and 0 <= row[2] < row[4] <= 1.001, lid)

    def test_atlas_sprites_show_the_whole_page(self):
        j = json.loads((ROOT / "site/data/j.json").read_text(encoding="utf-8"))
        from PIL import Image
        for pid in ("diary37", "diary37a", "diary43", "diary48", "diary53a", "diary59", "diary59a", "diary60a"):
            p = page(pid)
            n, x, y, w, h = p["a"]
            self.assertLessEqual(x + w, j["atlas"][n][0], pid)
            self.assertLessEqual(y + h, j["atlas"][n][1], pid)
            self.assertAlmostEqual(w / h, p["iw"] / p["ih"], delta=0.01, msg=pid)
        for kind in ("t", "k"):
            with Image.open(ROOT / f"site/img/a/{kind}1.jpg") as im:
                self.assertEqual(list(im.size), j["atlas"][1])


if __name__ == "__main__":
    unittest.main()
