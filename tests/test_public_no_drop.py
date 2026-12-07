#!/usr/bin/env python3
"""Live-piece drop refusal for build_public --no-drop-against and post_poem (issue #720).

Synthetic non-poem fixtures only. No poem text.
"""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))
import build_public  # noqa: E402


def write_site(folder: Path, ids: list[str]) -> Path:
    data = folder / "data"
    data.mkdir(parents=True)
    (data / "j.json").write_text(
        json.dumps({"pages": [], "pieces": [{"id": p} for p in ids]}),
        encoding="utf-8",
    )
    return folder


class NoDropAgainstTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="public-no-drop-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))

    def run_main(self, argv, after_build=None):
        """Run build_public.main. Optional after_build(out_path) mutates the output during build()."""
        buf = io.StringIO()
        err = io.StringIO()

        def fake_build(out, want, **kwargs):
            if after_build is not None:
                after_build(Path(out))
            return {"pages": [], "shared": {}, "font_error": None, "scans": None}

        with mock.patch.object(sys, "argv", ["build_public.py", *argv]), \
             mock.patch.object(build_public, "load_release", return_value={"pieces": ["p002"]}), \
             mock.patch.object(build_public, "build", side_effect=fake_build), \
             contextlib.redirect_stdout(buf), \
             contextlib.redirect_stderr(err):
            try:
                build_public.main()
                code = 0
            except SystemExit as e:
                code = e.code if isinstance(e.code, int) else 1
        return code, buf.getvalue(), err.getvalue()

    def test_missing_already_live_piece_refuses(self):
        against = write_site(self.tmp / "against", ["p001", "p002"])
        built = write_site(self.tmp / "built", ["p002"])
        code, out, _ = self.run_main([str(built), "--no-drop-against", str(against)])
        self.assertEqual(code, 3, out)
        self.assertIn("refused: would drop live pieces: p001", out)
        self.assertIn("--allow-remove", out)

    def test_allow_remove_permits_intentional_removal(self):
        against = write_site(self.tmp / "against", ["p001", "p002"])
        built = write_site(self.tmp / "built", ["p002"])
        code, out, _ = self.run_main([
            str(built), "--no-drop-against", str(against), "--allow-remove", "p001",
        ])
        self.assertEqual(code, 0, out)
        self.assertIn("allowed drop of live pieces: p001", out)

    def test_matching_or_expanding_release_list_succeeds(self):
        against = write_site(self.tmp / "against", ["p002"])
        built = write_site(self.tmp / "built", ["p002", "p003"])
        code, out, _ = self.run_main([str(built), "--no-drop-against", str(against)])
        self.assertEqual(code, 0, out)
        self.assertIn("no-drop-against: the new build keeps every live piece", out)

    def test_unreadable_baseline_refuses(self):
        against = self.tmp / "bad"
        (against / "data").mkdir(parents=True)
        (against / "data" / "j.json").write_text(json.dumps({"pieces": None}), encoding="utf-8")
        built = write_site(self.tmp / "built", ["p002"])
        code, out, _ = self.run_main([str(built), "--no-drop-against", str(against)])
        self.assertEqual(code, 3, out)
        self.assertIn("refused: cannot compare against", out)

    def test_against_still_reports_without_failing(self):
        against = write_site(self.tmp / "against", ["p001", "p002"])
        built = write_site(self.tmp / "built", ["p002"])
        code, out, _ = self.run_main([str(built), "--against", str(against)])
        self.assertEqual(code, 0, out)
        self.assertIn("would drop live pieces: p001", out)

    def test_in_place_rebuild_uses_pre_build_snapshot(self):
        """Rebuilding into the baseline itself must still see the pre-build live ids (#720)."""
        site = write_site(self.tmp / "site", ["p001", "p002"])

        def wipe_to_p002_only(out: Path):
            import shutil
            shutil.rmtree(out / "data")
            write_site(out, ["p002"])

        code, out, _ = self.run_main(
            [str(site), "--no-drop-against", str(site)],
            after_build=wipe_to_p002_only,
        )
        self.assertEqual(code, 3, out)
        self.assertIn("refused: would drop live pieces: p001", out)

    def test_missing_baseline_inventory_refuses_before_build(self):
        built = write_site(self.tmp / "built", ["p002"])
        missing = self.tmp / "no-such-clone"
        built_called = {"n": 0}

        def count_build(out):
            built_called["n"] += 1

        code, out, _ = self.run_main(
            [str(built), "--no-drop-against", str(missing)],
            after_build=count_build,
        )
        self.assertEqual(code, 3, out)
        self.assertIn("refused: cannot compare against", out)
        self.assertIn("has no data/j.json", out)
        self.assertEqual(built_called["n"], 0)

    def test_explicitly_empty_pieces_list_is_a_valid_baseline(self):
        against = write_site(self.tmp / "against", [])
        built = write_site(self.tmp / "built", ["p002"])
        code, out, _ = self.run_main([str(built), "--no-drop-against", str(against)])
        self.assertEqual(code, 0, out)
        self.assertIn("no-drop-against: the new build keeps every live piece", out)


if __name__ == "__main__":
    unittest.main()
