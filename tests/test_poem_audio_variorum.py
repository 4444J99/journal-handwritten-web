"""Variorum counts and the revisions / witnesses layers of tools/poem_audio.py (#204): counts only,
phase-locked to the syllable pulse, reproducible, and no line of a page in any written file."""
import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import poem_audio as pa  # noqa: E402

MEAS = ROOT / "audio_build" / "measurements"
OPT62 = ROOT / "audio_build" / "options" / "diary62a" / "option-5"


def load(page):
    return json.loads((MEAS / f"{page}.json").read_text())


class RevisionCounts(unittest.TestCase):
    def test_each_kind(self):
        c = pa.revision_counts("a [[struck: bc d]] [[ins: [[?]]]] [[ins: ?]] [[? ef]] [[?]] [[struck: x [[ins: y]]]]")
        self.assertEqual(c, {"struck": 2, "inserted": 3, "illegible": 3, "uncertain": 1,
                             "struck_chars": 5, "inserted_chars": 1})

    def test_short_forms_count_as_illegible(self):
        self.assertEqual(pa.revision_counts("[[struck: ?]]")["illegible"], 1)
        self.assertEqual(pa.revision_counts("[[struck: ?]]")["struck_chars"], 0)

    def test_uncertain_reading_holding_a_revision(self):
        c = pa.revision_counts("[[? [[struck: ab]] c]]")
        self.assertEqual((c["uncertain"], c["struck"], c["struck_chars"]), (1, 1, 2))

    def test_plain_text_and_unclosed(self):
        self.assertEqual(sum(pa.revision_counts("no marks here").values()), 0)
        self.assertEqual(pa.revision_counts("[[ins: a]] [[struck: open")["inserted"], 1)
        self.assertEqual(pa.revision_counts("[[ins: a]] [[struck: open")["struck"], 0)


class Measurements(unittest.TestCase):
    def test_diary1_has_no_marks_and_one_piece_on_two_pages(self):
        v = load("diary1")["variorum"]
        self.assertTrue(all(n == 0 for n in v["totals"].values()))
        self.assertEqual(v["pieces"], [{"id": "p001", "kind": "poem", "versions": 2, "pages": 2}])

    def test_diary62a_witness(self):
        m = load("diary62a")
        pa.check_measurements(m)
        self.assertEqual(m["vf"], "vf-0121")
        self.assertEqual((m["variorum"]["totals"]["struck"], m["variorum"]["totals"]["inserted"]), (2, 1))
        self.assertIn({"id": "p001", "kind": "poem", "versions": 2, "pages": 2}, m["variorum"]["pieces"])

    def test_measure_reproduces_the_committed_files(self):
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("Pillow is needed to re-measure")
        for page in ("diary1", "diary62a"):
            self.assertEqual(pa.dump(pa.measure(page)), (MEAS / f"{page}.json").read_bytes(), page)

    def test_refusals(self):
        def refused(change):
            m = load("diary62a")
            change(m)
            with self.assertRaises(pa.Refused):
                pa.check_measurements(m)

        refused(lambda m: m["variorum"]["lines"][0].update(text="anything"))
        refused(lambda m: m["variorum"]["lines"].pop())
        refused(lambda m: m["variorum"]["lines"][0].update(struck=-1))
        refused(lambda m: m["variorum"]["lines"][0].update(struck=True))
        refused(lambda m: m["variorum"]["lines"][0].update(struck=m["variorum"]["lines"][0]["struck"] + 1))
        refused(lambda m: m["variorum"]["pieces"][0].update(id="a line of words"))
        refused(lambda m: m["variorum"]["pieces"][0].update(pages=0))
        refused(lambda m: m["variorum"]["pieces"][0].update(note="x"))
        refused(lambda m: m["variorum"].update(extra=1))
        refused(lambda m: m.update(variorum=[]))

    def test_witnesses_count_canonical_versions_not_legacy_page_entries(self):
        # Studio's legacy item.versions has one entry per continuation page.
        item = {"id": "p900", "kind": "poem", "versions": [{"page": "a"}, {"page": "b"}]}
        canon = {"pieces": [{"id": "p900", "versionIds": ["p900-a-0"]}],
                 "versions": [{"id": "p900-a-0", "members": [{"pageId": "a"}, {"pageId": "b"}]}]}
        self.assertEqual(pa.piece_witnesses(item, canon), {"id": "p900", "kind": "poem", "versions": 1, "pages": 2})
        canon["pieces"][0]["versionIds"].append("p900-c-0")
        canon["versions"].append({"id": "p900-c-0", "members": [{"pageId": "c"}]})
        self.assertEqual(pa.piece_witnesses(item, canon)["versions"], 2)
        self.assertEqual(pa.piece_witnesses(item, canon)["pages"], 3)

    def test_one_version_across_two_pages_is_one_witness(self):
        # p028 has one canonical version whose members are diary19 and diary19a.
        v = pa.measure_with_ids("diary19")[0]["variorum"]
        piece = next(p for p in v["pieces"] if p["id"] == "p028")
        self.assertEqual((piece["versions"], piece["pages"]), (1, 2))
        m = load("diary62a")
        m["variorum"]["pieces"][0].update(versions=1, pages=2)
        pa.check_measurements(m)  # more pages than versions is a valid count

    def test_older_measurements_still_build_the_other_options(self):
        m = load("diary1")
        del m["variorum"]
        pa.check_measurements(m)
        for key in ("1", "2", "3", "4"):
            pa.build_score(m, key)
        with self.assertRaises(pa.Refused):
            pa.build_score(m, "5")


class Layers(unittest.TestCase):
    def test_revisions_is_phase_locked_to_the_pulse(self):
        for page in ("diary1", "diary62a"):
            m = load(page)
            pulse, plen = pa.loop_pulse(m)
            events, length = pa.loop_revisions(m)
            self.assertEqual(length, plen, page)
            starts = {}
            for st in pulse:
                starts.setdefault(st["line"], st["start"])
            for e in events:
                line = e["line"]
                lo = starts[line]
                hi = starts.get(line + 1, plen)
                self.assertTrue(lo <= e["start"] and e["start"] + e["duration"] <= hi, e)

    def test_revisions_sound_only_marked_lines(self):
        self.assertEqual(pa.loop_revisions(load("diary1"))[0], [])
        m = load("diary62a")
        events = pa.loop_revisions(m)[0]
        marked = {i for i, r in enumerate(m["variorum"]["lines"]) if r["struck"] or r["inserted"] or r["illegible"] or r["uncertain"]}
        self.assertEqual({e["line"] for e in events}, marked)
        self.assertEqual(sorted(e["mark"] for e in events), ["inserted", "struck", "struck"])

    def test_revisions_order_pitch_and_cap(self):
        m = load("diary1")
        m = copy.deepcopy(m)
        m["variorum"]["lines"][0] = {"struck": 2, "inserted": 1, "illegible": 9, "uncertain": 1,
                                     "struck_chars": 4, "inserted_chars": 2}
        events = [e for e in pa.loop_revisions(m)[0] if e["line"] == 0]
        span = m["lines"][0]["syllables"] + 1
        self.assertEqual(len(events), span)  # at most one mark per step
        self.assertEqual([e["mark"] for e in events[:3]], ["struck", "struck", "inserted"])
        self.assertGreater(events[0]["pitch"], events[1]["pitch"])  # struck falls
        self.assertEqual([e["start"] for e in events], [k * pa.STEP for k in range(span)])

    def test_witnesses(self):
        events, length = pa.loop_witnesses(load("diary62a"))
        self.assertEqual([(e["piece"], e["duration"]) for e in events], [("p001", 8 * pa.STEP), ("p126", 4 * pa.STEP)])
        self.assertEqual(length, (8 + 4 + 4 + 4) * pa.STEP)
        m = load("diary1")
        m["variorum"]["pieces"] = []
        self.assertEqual(pa.loop_witnesses(m), ([], 4 * pa.STEP))

    def test_option_5_is_an_unchosen_option(self):
        s = pa.build_score(load("diary62a"), "5")
        self.assertEqual(s["status"], "option; not chosen")
        self.assertEqual(list(s["layers"]), ["line", "revisions", "witnesses"])
        self.assertEqual({s["layers"][k]["channel"] for k in s["layers"]} & {10}, set())  # never the drum channel
        self.assertTrue(all(v["completions"] >= 2 for v in s["layers"].values()))


class CommittedOutputs(unittest.TestCase):
    def test_diary62a_option_5_reproduces(self):
        m = load("diary62a")
        with tempfile.TemporaryDirectory() as d:
            r = pa.write_option(m, "5", Path(d))
            for name, digest in r["files"].items():
                self.assertEqual(hashlib.sha256((OPT62 / name).read_bytes()).hexdigest(), digest, name)
        self.assertEqual(sorted(r["files"]), sorted(p.name for p in OPT62.iterdir()))

    def test_no_line_of_the_page_in_any_written_text(self):
        import facsimile_post as fp
        inp = fp.Inputs(ROOT)
        for page, files in (("diary62a", [MEAS / "diary62a.json", OPT62 / "score.json"]),
                            ("diary1", [MEAS / "diary1.json"])):
            texts = []
            for ls in fp.page_blocks(inp, page):
                for ln in ls:
                    texts.append(" ".join(fp.line_text(inp, ln)[0].lower().split()))
            for f in files + [Path(pa.__file__)]:
                body = f.read_text().lower()
                for t in texts:
                    if len(t) >= 8:
                        self.assertNotIn(t, body, f"{f.name} carries a line of {page}")


if __name__ == "__main__":
    unittest.main()
