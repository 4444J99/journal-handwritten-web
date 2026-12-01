"""Book cipher, Key Sheet and answer locks (journal-handwritten-web #52, #53).

Synthetic fixtures only: invented pages, readings and reviews; no poem text. One test reads the
real repository data but asserts only counts and round trips, never words.
Run from anywhere:  python3 -m unittest discover -s tests -v
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS.parent / "tools"))
import book_cipher as bc  # noqa: E402


def page(pid, blocks, rows=True):
    a = []
    for bi, lines in enumerate(blocks):
        for li, _ in enumerate(lines):
            a.append([bi, li, 0.1, 0.1 * li, 0.9, 0.1 * li + 0.08, 0, 0])
    return {"id": pid, "B": [{"t": 0, "L": list(lines), "g": [0] * len(lines), "v": 0} for lines in blocks],
            "a": a if rows else []}


def fixture():
    pages = [
        page("pg1", [["Alpha bravo, charlie", "delta [[struck: echo]] foxtrot"], ["Golf hotel"]]),
        page("pg2", [["india juliet", "kilo alpha"]]),
        page("pg3", [["lima mike"]]),          # Reserve piece
        page("pg4", [["november oscar"]]),     # unreviewed machine reading
    ]
    pieces = [
        {"id": "s1", "V": [{"id": "s1-pg1-0", "s": "j", "P": [["pg1", [0, 1]]]}]},
        {"id": "s2", "V": [{"id": "s2-pg2-0", "s": "j", "P": [["pg2", [0]]]}]},
        {"id": "r1", "V": [{"id": "r1-pg3-0", "s": "j", "P": [["pg3", [0]]]}]},
        {"id": "s4", "V": [{"id": "s4-pg4-0", "s": "j", "P": [["pg4", [0]]]}]},
    ]
    # A corrected line is shown with the author's text (as site/data/j.json carries it).
    data = {"pages": pages, "pieces": pieces, "acceptedReadings": {"pg1-1-0": "Golf [[ins: quebec]] hotel"}}
    ok = lambda o: {"original": o, "status": "confirmed"}
    reviews = {
        "pg1-0-0": ok("Alpha bravo, charlie"),
        "pg1-0-1": ok("delta [[struck: echo]] foxtrot"),
        "pg1-1-0": {"original": "Golf hotel", "status": "corrected", "text": "Golf [[ins: quebec]] hotel"},
        "pg2-0-0": ok("india juliet"),
        "pg2-0-1": ok("kilo alpha"),
        "pg3-0-0": ok("lima mike"),
    }
    pools = {"s1": {"pool": "series"}, "s2": {"pool": "series"}, "r1": {"pool": "reserve"}, "s4": {"pool": "series"}}
    return data, reviews, pools


def book(veto=None):
    return bc.Book(*fixture(), veto=veto)


class Words(unittest.TestCase):
    def test_norm_word(self):
        self.assertEqual(bc.norm_word("You’ve,"), "youve")
        self.assertEqual(bc.words_of("  Alpha,  BRAVO! "), ["alpha", "bravo"])

    def test_struck_left_out_inserted_kept(self):
        self.assertEqual(bc.reading_words("delta [[struck: echo]] foxtrot"), ["delta", "foxtrot"])
        self.assertEqual(bc.reading_words("Golf [[ins: quebec]] hotel"), ["golf", "quebec", "hotel"])


class BookIndex(unittest.TestCase):
    def test_only_settled_shown_lines(self):
        b = book()
        ids = {r["line_id"] for r in b.lines.values()}
        self.assertEqual(ids, {"pg1-0-0", "pg1-0-1", "pg1-1-0", "pg2-0-0", "pg2-0-1"})
        self.assertNotIn("lima", b.sources)       # Reserve pool never a source
        self.assertNotIn("november", b.sources)   # unreviewed reading never a source
        self.assertNotIn("echo", b.sources)       # struck word never a source

    def test_coordinates(self):
        b = book()
        # page = notebook order, line = across blocks on the page, word = in the author's reading
        self.assertEqual(b.word_at(1, 1, 3), "charlie")
        self.assertEqual(b.word_at(1, 2, 2), "foxtrot")
        self.assertEqual(b.word_at(1, 3, 2), "quebec")
        self.assertEqual(b.word_at(2, 2, 2), "alpha")
        self.assertIsNone(b.word_at(1, 1, 4))
        self.assertIsNone(b.word_at(3, 1, 1))
        self.assertEqual(b.sources["alpha"], [(1, 1, 1), (2, 2, 2)])

    def test_veto_removes_line(self):
        b = book(veto={"pg2-0-1"})
        self.assertEqual(b.sources["alpha"], [(1, 1, 1)])
        self.assertNotIn("kilo", b.sources)

    def test_corrected_line_not_yet_shown_is_left_out(self):
        data, reviews, pools = fixture()
        data["acceptedReadings"] = {}
        self.assertNotIn("quebec", bc.Book(data, reviews, pools).sources)

    def test_corrected_review_must_match_reading(self):
        data, reviews, pools = fixture()
        reviews["pg2-0-0"] = {"original": "something else", "status": "confirmed"}
        b = bc.Book(data, reviews, pools)
        self.assertNotIn("india", b.sources)


class BookCipher(unittest.TestCase):
    def test_round_trip(self):
        b = book()
        coords = bc.encode(b, "Alpha, kilo; HOTEL quebec.", seed=7)
        self.assertEqual(bc.decode(b, coords), ["alpha", "kilo", "hotel", "quebec"])
        self.assertEqual(bc.parse_coords(" ".join(bc.fmt(c) for c in coords)), coords)

    def test_seed_reproducible_and_spreads(self):
        b = book()
        self.assertEqual(bc.encode(b, "alpha alpha", seed="x"), bc.encode(b, "alpha alpha", seed="x"))
        self.assertEqual(set(bc.encode(b, "alpha alpha", seed=1)), {(1, 1, 1), (2, 2, 2)})

    def test_gap_stops_without_guessing(self):
        with self.assertRaises(bc.Stop) as cm:
            bc.encode(book(), "alpha zulu yankee echo")
        msg = str(cm.exception)
        for w in ("zulu", "yankee", "echo"):
            self.assertIn(w, msg)

    def test_decode_bad_coordinate(self):
        with self.assertRaises(bc.Stop):
            bc.decode(book(), [(9, 9, 9)])
        with self.assertRaises(bc.Stop):
            bc.parse_coords("1:2 x")


def key(**kw):
    k = {"key_id": "synthetic-key", "alphabet": ["a", "b"],
         "entries": [{"symbol": "a", "page_id": "pg1", "line_id": "pg1-0-0", "word_ordinal": 0},
                     {"symbol": "b", "page_id": "pg1", "line_id": "pg1-0-0", "word_ordinal": 1}]}
    k.update(kw)
    return k


class KeySheet(unittest.TestCase):
    def test_sound_key(self):
        self.assertEqual(bc.check_key(book(), key()), [])

    def test_contract_invariants(self):
        b = book()
        bad = key(entries=[{"symbol": "a", "page_id": "pg3", "line_id": "pg3-0-0", "word_ordinal": 0},
                           {"symbol": "b", "page_id": "pg2", "line_id": "pg1-0-0", "word_ordinal": 5},
                           {"symbol": "c", "page_id": "pg1", "line_id": "pg1-0-0", "word_ordinal": 0}])
        errs = "\n".join(bc.check_key(b, bad))
        self.assertIn("'pg3-0-0' is not a settled", errs)        # Reserve line refused
        self.assertIn("not 'pg2'", errs)                         # wrong page
        self.assertIn("word_ordinal 5", errs)                    # outside the line
        self.assertIn("'c' is not in the alphabet", errs)
        self.assertIn("no entry for symbol(s): b", "\n".join(bc.check_key(b, key(entries=key()["entries"][:1]))))

    def test_vetoed_line_refused(self):
        self.assertTrue(bc.check_key(book(veto={"pg1-0-0"}), key()))

    def test_no_solution_fields(self):
        errs = bc.check_key(book(), key(meta={"Clue": "x"}, plaintext="x"))
        self.assertEqual(sum("solution or clue" in e for e in errs), 2)

    def test_duplicates_need_rule(self):
        k = key()
        k["entries"].append({"symbol": "a", "page_id": "pg2", "line_id": "pg2-0-0", "word_ordinal": 0})
        self.assertTrue(any("disambiguation" in e for e in bc.check_key(book(), k)))
        k["disambiguation"] = "first entry"
        self.assertEqual(bc.check_key(book(), k), [])

    def test_encode_sequence(self):
        seq = bc.keysheet_encode(book(), key(), "Ab a")
        self.assertEqual([s["coordinate"] for s in seq], ["1:1:1", "1:1:2", "1:1:1"])
        self.assertEqual(len(seq[0]["line_box"]), 4)

    def test_encode_gap_stops(self):
        with self.assertRaises(bc.Stop):
            bc.keysheet_encode(book(), key(), "abc")
        with self.assertRaises(bc.Stop):
            bc.keysheet_encode(book(), key(alphabet=["a"]), "a")


class Locks(unittest.TestCase):
    def test_round_trip_and_normalisation(self):
        env = bc.lock(b"synthetic extra", "  The Right  ANSWER! ", iterations=100_000)
        self.assertNotIn("synthetic", json.dumps(env))
        self.assertEqual(bc.unlock(env, "the right answer"), b"synthetic extra")
        self.assertIsNone(bc.unlock(env, "the wrong answer"))
        self.assertEqual(bc.norm_answer("You’ve  GOT—it"), "youve got it")

    def test_fresh_salt_each_time(self):
        a = bc.lock(b"x", "k", iterations=100_000)
        b = bc.lock(b"x", "k", iterations=100_000)
        self.assertNotEqual(a["salt"], b["salt"])
        self.assertNotEqual(a["ct"], b["ct"])

    def test_refusals(self):
        with self.assertRaises(bc.Stop):
            bc.lock(b"x", "k", iterations=1000)
        with self.assertRaises(bc.Stop):
            bc.lock(b"x", " !! ", iterations=100_000)
        with self.assertRaises(bc.Stop):
            bc.unlock({"v": 2}, "k")
        env = bc.lock(b"x", "k", iterations=100_000)
        env["ct"] = env["ct"][:-4] + "AAA="
        self.assertIsNone(bc.unlock(env, "k"))


class Cli(unittest.TestCase):
    def test_lock_unlock_files(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "answer").write_text("synthetic answer\n")
            (d / "wrong").write_text("nope\n")
            (d / "extra").write_bytes(b"synthetic extra")
            self.assertEqual(bc.main(["lock", "--answer-file", str(d / "answer"), "--in", str(d / "extra"),
                                      "--out", str(d / "lock.json"), "--iterations", "100000"]), 0)
            self.assertEqual(bc.main(["unlock", "--answer-file", str(d / "answer"), "--lock", str(d / "lock.json"),
                                      "--out", str(d / "back")]), 0)
            self.assertEqual((d / "back").read_bytes(), b"synthetic extra")
            self.assertEqual(bc.main(["unlock", "--answer-file", str(d / "wrong"), "--lock", str(d / "lock.json")]), 1)

    def test_refuses_sentence_inside_repository(self):
        inside = bc.ROOT / "tests" / "test_book_cipher.py"
        self.assertEqual(bc.main(["encode", "--plaintext-file", str(inside)]), 2)


class RealData(unittest.TestCase):
    def test_every_source_round_trips(self):
        b = bc.Book.load()
        s = b.summary()
        self.assertEqual(s["words"], sum(len(v) for v in b.sources.values()))
        for w, coords in b.sources.items():
            for c in coords:
                self.assertEqual(b.word_at(*c), w)


if __name__ == "__main__":
    unittest.main()
