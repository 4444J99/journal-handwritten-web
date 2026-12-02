"""Pronunciation pipeline: lexicon, Sound review queue, diphone needs (journal-handwritten-web #35 Phase 3, #24)."""
import importlib.util
import json
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "audio_build"))
import pronunciation as pn  # noqa: E402


class FakePron:
    """The two calls the pipeline makes of `pronouncing`, over a tiny dictionary."""
    WORDS = {
        "red": ["R EH1 D"],
        "room": ["R UW1 M"],
        "read": ["R EH1 D", "R IY1 D"],
        "the": ["DH AH0", "DH AH1"],      # differs in stress only: one pronunciation
        "all": ["AO1 L"],
        "seeing": ["S IY1 IH0 NG"],
        "dont": ["D OW1 N T"],
    }

    def phones_for_word(self, w):
        return list(self.WORDS.get(w, []))

    def stresses(self, p):
        return "".join(c for c in p if c.isdigit())


def fixture(root: Path, lines: list[str], reviews=None):
    """A canonical source with one page holding `lines` in one block."""
    ids = [f"pg-0-{i}" for i in range(len(lines))]
    canon = {"order": {"pages": ["pg"]},
             "pages": [{"id": "pg", "blockIds": ["b0"]}],
             "blocks": [{"id": "b0", "lineIds": ids}],
             "lines": [{"id": i, "originalText": t} for i, t in zip(ids, lines)],
             "reviews": {"current": reviews or {}}}
    (root / "source").mkdir(parents=True, exist_ok=True)
    (root / "source" / "canonical.json").write_text(json.dumps(canon))
    return ids


class Tokens(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(pn.tokens("“Red’s room,” [?]ark 12 a/b &"),
                         [("word", "red's"), ("word", "room"), ("illegible", "[?]ark"),
                          ("unsupported", "12"), ("unsupported", "a/b"), ("unsupported", "&")])

    def test_edge_punctuation_and_dashes_dropped(self):
        self.assertEqual(pn.tokens("— 'All-seeing', ..."), [("word", "all-seeing")])


class Classify(unittest.TestCase):
    def setUp(self):
        self.p = FakePron()

    def test_single_and_stress_only_variants_resolve(self):
        self.assertEqual(pn.classify("red", self.p)["state"], "dictionary")
        the = pn.classify("the", self.p)
        self.assertEqual((the["state"], the["phones"], the["stress"]), ("dictionary", ["DH", "AH"], [0]))

    def test_distinct_pronunciations_are_variants(self):
        r = pn.classify("read", self.p)
        self.assertEqual(r["state"], "variants")
        self.assertEqual(r["variants"], ["R EH1 D", "R IY1 D"])

    def test_apostrophe_falls_back_to_bare_form(self):
        self.assertEqual(pn.classify("don't", self.p)["phones"], ["D", "OW", "N", "T"])

    def test_compound_of_known_parts(self):
        c = pn.classify("all-seeing", self.p)
        self.assertEqual((c["state"], c["phones"]), ("compound", ["AO", "L", "S", "IY", "IH", "NG"]))
        self.assertEqual(pn.classify("all-xyz", self.p)["state"], "unknown")

    def test_unknown_is_never_guessed(self):
        u = pn.classify("minotaur", self.p)
        self.assertEqual((u["state"], u["phones"]), ("unknown", None))


class Author(unittest.TestCase):
    def test_parse_phones(self):
        self.assertEqual(pn.parse_phones("m ih1 n ah0"), (["M", "IH", "N", "AH"], [1, 0]))
        for bad in ("", "M IH N", "Q", "M1 IH1", "pau"):
            with self.assertRaises(pn.Refused, msg=bad):
                pn.parse_phones(bad)

    def test_set_requires_source_and_one_kind(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(pn.Refused):
                pn.set_author(Path(d), "word", phones="W ER1 D", source=" ")
            with self.assertRaises(pn.Refused):
                pn.set_author(Path(d), "two words", silent=True, source="x")
            pn.set_author(Path(d), "Word", phones="w er1 d", source="chat")
            pn.set_author(Path(d), "word", silent=True, source="later chat")  # replaces, never duplicates
            doc = pn.load_author(Path(d))
            self.assertEqual(doc["entries"], [{"word": "word", "silent": True, "source": "later chat"}])

    def test_problems(self):
        self.assertTrue(pn.author_problems({"schema": "x"}))
        doc = {"schema": pn.AUTHOR_SCHEMA, "entries": [
            {"word": "a", "source": "s", "phones": "AH0", "silent": True},
            {"word": "B", "source": "s", "silent": True},
            {"word": "c", "phones": "K"}]}
        out = pn.author_problems(doc)
        self.assertEqual(len(out), 3, out)

    def test_summary_values_are_checked(self):
        # Review finding on #330: negative counts, text frequencies and a malformed dictionary-first
        # inventory passed the structure check.
        with tempfile.TemporaryDirectory() as d:
            fixture(Path(d), ["red room the"])
            good = json.loads(pn.dump(pn.summary(Path(d), FakePron())))
        self.assertEqual(pn.problems(good), [])
        cases = {
            "counts.dictionary holds": lambda s: s["counts"]["dictionary"].update(occurrences=-1),
            "counts.total holds": lambda s: s["counts"]["total"].update(entries=True),
            "counts.lines is not": lambda s: s["counts"].update(lines=-2),
            "counts.resolved_share": lambda s: s["counts"].update(resolved_share=1.5),
            "phones holds a frequency": lambda s: s["phones"].update(R="3"),
            "diphones.forward holds a count": lambda s: s["diphones"]["forward"].update({"pau-R": 0.5}),
            "diphones.distinct_reversed": lambda s: s["diphones"].update(distinct_reversed=0),
            "diphones.dictionary_first malformed": lambda s: s["diphones"].update(dictionary_first=[]),
            "diphones.dictionary_first.forward malformed": lambda s: s["diphones"]["dictionary_first"].update(forward={"x": 1}),
            "diphones.dictionary_first.reversed holds a count": lambda s: s["diphones"]["dictionary_first"]["reversed"].update({"R-pau": -4}),
            "diphones.dictionary_first.distinct_forward": lambda s: s["diphones"]["dictionary_first"].update(distinct_forward=None),
        }
        for want, spoil in cases.items():
            doc = json.loads(json.dumps(good))
            spoil(doc)
            out = pn.problems(doc)
            self.assertTrue(any(o.startswith(want) for o in out), (want, out))

    def test_repository_author_file_is_well_formed(self):
        self.assertEqual(pn.author_problems(json.loads((ROOT / pn.AUTHOR).read_text())), [])


class Pipeline(unittest.TestCase):
    LINES = ["Red room, the red", "read the [?]oom", "12 minotaur", "all-seeing"]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.ids = fixture(self.root, self.LINES)
        self.p = FakePron()

    def tearDown(self):
        self.tmp.cleanup()

    def test_counts_and_states(self):
        s = pn.summary(self.root, self.p)
        c = s["counts"]
        self.assertEqual(c["dictionary"], {"entries": 3, "occurrences": 5})   # red x2, room, the x2
        self.assertEqual(c["variants"], {"entries": 1, "occurrences": 1})
        self.assertEqual(c["illegible"]["entries"], 1)
        self.assertEqual(c["unsupported"]["entries"], 1)
        self.assertEqual(c["unknown"]["entries"], 1)
        self.assertEqual(c["compound"]["entries"], 1)
        self.assertEqual(c["total"]["occurrences"], 10)
        self.assertEqual(c["lines_with_a_queued_token"], 2)
        self.assertEqual(c["resolved_share"], round(6 / 10, 4))

    def test_diphones_follow_the_renderer(self):
        d = pn.summary(self.root, self.p)["diphones"]
        self.assertEqual(d["forward"]["pau-R"], 3)          # red x2, room
        self.assertEqual(d["forward"]["EH-D"], 2)
        self.assertEqual(d["reversed"]["D-EH"], 2)
        self.assertNotIn("R-IY", d["forward"])              # a variants word is not in the reviewed inventory
        self.assertEqual(d["dictionary_first"]["forward"]["EH-D"], 3)   # first pronunciation of `read` added
        self.assertEqual(d["distinct_forward"], len(d["forward"]))

    def test_summary_is_text_free(self):
        raw = pn.dump(pn.summary(self.root, self.p)).decode()
        body = raw.lower()
        for w in ("red", "room", "minotaur", "seeing", "[?]"):
            self.assertNotIn(f'"{w}', body)
            self.assertNotIn(f"{w}\"", body)
        self.assertEqual(pn.problems(json.loads(raw)), [])

    def test_queue_lists_open_items_with_line_ids(self):
        q = pn.queue(self.root, self.p)
        states = [i["state"] for i in q["items"]]
        self.assertEqual(states, ["variants", "unknown", "illegible", "unsupported"])
        read = q["items"][0]
        self.assertEqual((read["token"], read["review"], read["authority"]), ("read", "open", "cmudict"))
        self.assertEqual(read["occurrences"], [{"page": "pg", "line": self.ids[1]}])

    def test_author_entries_resolve_or_hold(self):
        pn.set_author(self.root, "minotaur", respelling="MIN-uh-tor", source="#207")
        pn.set_author(self.root, "read", phones="R IY1 D", source="test")
        q = pn.queue(self.root, self.p)
        by = {i["token"]: i for i in q["items"]}
        self.assertNotIn("read", by)
        self.assertEqual((by["minotaur"]["state"], by["minotaur"]["respelling"]), ("respelled", "MIN-uh-tor"))
        lex = pn.lexicon(self.root, self.p, "reviewed")["lexicon"]
        self.assertEqual(lex["read"], ["R", "IY", "D"])
        self.assertNotIn("minotaur", lex)
        pn.set_author(self.root, "minotaur", silent=True, source="test")
        s = pn.summary(self.root, self.p)
        self.assertEqual(s["counts"]["silent"]["entries"], 1)

    def test_lexicon_policies(self):
        rev = pn.lexicon(self.root, self.p, "reviewed")
        first = pn.lexicon(self.root, self.p, "dictionary-first")
        self.assertNotIn("read", rev["lexicon"])
        self.assertEqual(first["lexicon"]["read"], ["R", "EH", "D"])
        self.assertIn("not the author's choice", first["label"])
        self.assertEqual(rev["lexicon"]["all-seeing"], ["AO", "L", "S", "IY", "IH", "NG"])
        with self.assertRaises(pn.Refused):
            pn.lexicon(self.root, self.p, "guess")

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "audio_build/render.py needs numpy (requirements.txt)")
    def test_lexicon_feeds_the_renderer(self):
        import render
        lex = pn.lexicon(self.root, self.p, "reviewed")["lexicon"]
        phones, _ = render.text_phones("red room", lex, {"id": "t", "version": "1"})
        self.assertEqual(phones, ["pau", "R", "EH", "D", "pau", "R", "UW", "M", "pau"])

    def test_author_decisions_resolve_tokens_that_are_not_words(self):
        # Review finding on #330: `12` and `[?]oom` stayed queued whatever the author said.
        pn.set_author(self.root, "12", phones="T W EH1 L V", source="test")
        pn.set_author(self.root, "[?]oom", silent=True, source="test")
        with self.assertRaises(pn.Refused):
            pn.set_author(self.root, "12 [?]oom", silent=True, source="test")   # one token at a time
        self.assertEqual(pn.author_problems(pn.load_author(self.root)), [])
        q = pn.queue(self.root, self.p)
        self.assertEqual([i["state"] for i in q["items"]], ["variants", "unknown"])
        c = pn.summary(self.root, self.p)["counts"]
        self.assertEqual((c["unsupported"]["entries"], c["illegible"]["entries"]), (0, 0))
        self.assertEqual((c["author"]["entries"], c["silent"]["entries"]), (1, 1))
        doc = pn.lexicon(self.root, self.p, "reviewed")
        self.assertEqual(doc["lexicon"]["12"], ["T", "W", "EH", "L", "V"])
        self.assertEqual(doc["silent"], ["[?]oom"])
        # an author file keyed by a non-token still fails its check
        bad = {"schema": pn.AUTHOR_SCHEMA, "entries": [{"word": "two words", "source": "s", "silent": True}]}
        self.assertTrue(pn.author_problems(bad))

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "audio_build/render.py needs numpy (requirements.txt)")
    def test_silence_and_author_tokens_reach_the_renderer(self):
        # Review finding on #330: a word the author marked silent left its line unrenderable.
        import render
        pn.set_author(self.root, "the", silent=True, source="test")
        pn.set_author(self.root, "12", phones="T W EH1 L V", source="test")
        doc = pn.lexicon(self.root, self.p, "reviewed")
        self.assertEqual(doc["silent"], ["the"])
        self.assertNotIn("the", doc["lexicon"])
        src = {"id": "t", "version": "1"}
        phones, toks = render.text_phones("Red room, the red", doc["lexicon"], src, doc["silent"])
        self.assertEqual(toks, ["red", "room", "red"])
        self.assertEqual(phones, ["pau", "R", "EH", "D", "pau", "R", "UW", "M", "pau", "R", "EH", "D", "pau"])
        phones, _ = render.text_phones("12 red", doc["lexicon"], src, doc["silent"])
        self.assertEqual(phones[:7], ["pau", "T", "W", "EH", "L", "V", "pau"])
        with self.assertRaises(render.PilotError):
            render.text_phones("Red room, the red", doc["lexicon"], src)            # without the silent list
        with self.assertRaises(render.PilotError):
            render.text_phones("the", doc["lexicon"], src, doc["silent"])         # nothing left to speak
        with self.assertRaises(render.PilotError):
            render.text_phones("red", doc["lexicon"], src, "the")                 # silent must be a list

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "audio_build/render.py needs numpy (requirements.txt)")
    def test_renderer_keys_tokens_that_are_not_words_as_the_queue_does(self):
        # Review finding on #475: a quoted or dash-joined number resolved in the queue but not in the renderer.
        import render
        fixture(self.root, ["\u201c12\u201d red", "red 12\u2014", "7, red", "12 red"])
        pn.set_author(self.root, "12", phones="T W EH1 L V", source="test")
        pn.set_author(self.root, "7", silent=True, source="test")
        doc = pn.lexicon(self.root, self.p, "reviewed")
        src = {"id": "t", "version": "1"}
        for text in ("\u201c12\u201d red", "red 12\u2014", "12 red"):
            phones, toks = render.text_phones(text, doc["lexicon"], src, doc["silent"])
            self.assertIn("12", toks, text)
            self.assertEqual(phones.count("T"), 1, text)
        phones, toks = render.text_phones("7, red", doc["lexicon"], src, doc["silent"])
        self.assertEqual(toks, ["red"])
        with self.assertRaises(render.PilotError):
            render.text_phones("[illegible]", {"illegible": ["IH"]}, src)    # brackets never make a word
        self.assertEqual(render.QUEUE_EDGE, pn.EDGE)
        self.assertEqual(render.RENDER_EDGE, pn.RENDER_EDGE)

    def test_two_author_entries_the_renderer_reads_alike_are_refused(self):
        # Review finding on #475: [?]OOM and [?]oom export one lexicon key with two decisions.
        doc = {"schema": pn.AUTHOR_SCHEMA, "entries": [
            {"word": "[?]OOM", "source": "s", "phones": "UW1 M"},
            {"word": "[?]oom", "source": "s", "silent": True}]}
        out = pn.author_problems(doc)
        self.assertTrue(any("reads it like entry 0" in o for o in out), out)
        pn.set_author(self.root, "[?]oom", silent=True, source="test")
        with self.assertRaises(pn.Refused):
            pn.set_author(self.root, "[?]OOM", phones="UW1 M", source="test")

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "audio_build/render.py needs numpy (requirements.txt)")
    def test_one_decision_covers_spellings_the_renderer_reads_alike(self):
        # Review finding on #475: with [?]oom and [?]OOM in the corpus, one decision resolved only one.
        import render
        fixture(self.root, ["red [?]oom", "[?]OOM, red"])
        pn.set_author(self.root, "[?]oom", silent=True, source="test")
        self.assertEqual(pn.queue(self.root, self.p)["items"], [])
        c = pn.summary(self.root, self.p)["counts"]
        self.assertEqual((c["illegible"]["entries"], c["silent"]["entries"], c["silent"]["occurrences"]), (0, 2, 2))
        doc = pn.lexicon(self.root, self.p, "reviewed")
        self.assertEqual(doc["silent"], ["[?]oom"])
        for text in ("red [?]oom", "[?]OOM, red"):
            _, toks = render.text_phones(text, doc["lexicon"], {"id": "t", "version": "1"}, doc["silent"])
            self.assertEqual(toks, ["red"])

    def test_author_correction_is_the_text(self):
        fixture(self.root, ["read"], {"pg-0-0": {"original": "read", "status": "corrected", "text": "red"}})
        self.assertEqual(pn.summary(self.root, self.p)["counts"]["variants"]["entries"], 0)

    def test_check_detects_staleness(self):
        (self.root / pn.DIR_NAME).mkdir(parents=True)
        self.assertEqual(pn.run_check(self.root), [f"missing {pn.SUMMARY}"])
        (self.root / pn.SUMMARY).write_bytes(pn.dump(pn.summary(self.root, self.p)))
        stale = [x for x in pn.run_check(self.root) if "stale" in x]
        self.assertEqual(stale, [])
        fixture(self.root, self.LINES + ["room"])
        self.assertTrue(any("transcription changed" in x for x in pn.run_check(self.root)))
        (self.root / pn.SUMMARY).write_bytes(pn.dump(pn.summary(self.root, self.p)))
        pn.set_author(self.root, "read", phones="R IY1 D", source="test")
        self.assertTrue(any("author.json changed" in x for x in pn.run_check(self.root)))

    def test_cli_refuses_existing_output_and_bad_usage(self):
        out = self.root / "q.json"
        out.write_text("{}")
        with mock.patch.object(pn.prosody, "dictionary", lambda: self.p):  # the CLI path, without the optional package
            self.assertEqual(pn.main(["--root", str(self.root), "queue", "--out", str(out)]), 64)
            self.assertEqual(out.read_text(), "{}")
            self.assertEqual(pn.main(["--root", str(self.root), "lexicon", "--out", str(self.root / "l.json")]), 0)
            self.assertTrue((self.root / "l.json").exists())
            self.assertEqual(pn.main(["--root", str(self.root), "author", "x"]), 64)


class Repository(unittest.TestCase):
    def test_committed_summary_is_current(self):
        self.assertEqual(pn.run_check(ROOT), [])

    def test_committed_summary_is_text_free(self):
        doc = json.loads((ROOT / pn.SUMMARY).read_text())
        keys = set(doc["phones"]) | {p for name in ("forward", "reversed") for k in doc["diphones"][name]
                                     for p in k.split("-")}
        self.assertTrue(keys <= set(pn.PHONES) | {pn.PAUSE})


if __name__ == "__main__":
    unittest.main()
