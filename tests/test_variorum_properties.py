"""Property tests for the variorum tokenizer, AST and coordinates (JHW #395).

Generated lines -- odd punctuation, hyphenation across lines, empty and
whitespace-only lines, mixed scripts, combining marks, very long lines and
repeated words -- are run through tools/variorum_ast.py and
tools/validate_coord.py, and each must:

- tokenize losslessly: line_segments() joins back to the exact line, and the
  AST's tokens (leading punctuation, each word's text and punctuation) are
  exactly the line's non-space characters, in order;
- round-trip coordinates: every word, character and punctuation address the
  AST gives resolves back to that node, with or without the piece prefix;
- validate: an AST inside the two-digit grammar has no validator errors;
- build deterministically: the same input gives the same bytes;
- stay stable: adding an unrelated version to source/canonical.json, or
  changing a later line, leaves existing coordinates untouched.

The generator is a seeded random.Random, so every run tests the same cases
and a failure names the seed and the case number that reproduce it. The
generated text is synthetic; no poem text is read except by the stability
test, which only compares ASTs built from source/canonical.json.
"""
import copy
import json
import random
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import validate_coord  # noqa: E402
import variorum_ast  # noqa: E402
import variorum_diff  # noqa: E402
from variorum_ast import Enricher, build_piece_ast, line_segments, word_chars  # noqa: E402

NO_ENRICH = Enricher(enabled=False)
SEED = 395
CASES = 300

# Building blocks for generated lines. Each list is a kind of thing a line
# can hold; the generator mixes them.
ASCII_WORDS = ["a", "I", "iron", "for", "is", "it", "who", "when", "stone", "x", "Q", "1999", "2nd", "ok"]
SCRIPT_WORDS = [
    "café", "naïve", "über", "¿Qué", "железо",  # Latin-1, Cyrillic
    "λόγος", "שלום", "سلام",  # Greek, Hebrew, Arabic
    "水と石", "हिन्दी", "ไทย",  # CJK/kana, Devanagari, Thai
    "١٢٣", "Ⅳ",  # Arabic-Indic digits, Roman numeral (Nl)
]
COMBINING = ["é", "ä", "ç", "ñ", "ộ", "x́", "́", "̈̈"]
JOINED = ["half-masked", "don't", "it’s", "-dash-", "'tis", "o'er-", "--", "-", "'", "’", "re-élu"]
PUNCT = [".", "?", "!", ",", ";", ":", "...", "?!", "…", "—", "–", "\"", "“", "”",
         "«", "»", "¡", "¿", "(", ")", "[", "]", "/", "#", "_", "__", "*", "&", "%", "•",
         "→", "·", "[[", "]]", "\U0001F600", "❤️", "\U0001F469‍\U0001F52C", "﻿", "​"]
MARKUP = ["[[struck: big]]", "[[ins: ran]]", "[[?]]", "[[? maybe]]", "[[quoted passage: x]]"]
SPACES = [" ", " ", " ", "  ", "\t", " ", " ", "　", "\x85", "\x1c", " "]


def gen_line(rng, long=False):
    """One synthetic line."""
    shape = rng.random()
    if not long:
        if shape < 0.05:
            return ""
        if shape < 0.08:
            return "".join(rng.choice(SPACES) for _ in range(rng.randint(1, 4)))
        if shape < 0.12:
            return "".join(rng.choice(PUNCT) for _ in range(rng.randint(1, 4)))
    n = rng.randint(120, 260) if long else rng.randint(1, 12)
    parts = []
    repeated = rng.choice(ASCII_WORDS)
    for _ in range(n):
        r = rng.random()
        if r < 0.35:
            tok = rng.choice(ASCII_WORDS)
        elif r < 0.45:
            tok = repeated  # repeated words
        elif r < 0.55:
            tok = rng.choice(SCRIPT_WORDS)
        elif r < 0.65:
            tok = rng.choice(ASCII_WORDS) + rng.choice(COMBINING) + rng.choice(["", "s", "é"])
        elif r < 0.75:
            tok = rng.choice(JOINED)
        elif r < 0.82:
            tok = rng.choice(MARKUP)
        else:
            tok = rng.choice(PUNCT)
        # Punctuation glued on either side of a token, sometimes.
        if rng.random() < 0.25:
            tok += rng.choice(PUNCT)
        if rng.random() < 0.1:
            tok = rng.choice(PUNCT) + tok
        parts.append(tok)
        parts.append(rng.choice(SPACES) if rng.random() < 0.85 else "")
    line = "".join(parts)
    if rng.random() < 0.2:
        line = rng.choice(SPACES) + line
    return line


def gen_poem(rng):
    """[(stanza_id, line_id, text)]: one to eight stanzas, lines poem-total,
    sometimes a word hyphenated across a line break, sometimes a very long
    line."""
    lines = []
    for p in range(1, rng.randint(1, 8) + 1):
        for _ in range(rng.randint(1, 6)):
            text = gen_line(rng, long=rng.random() < 0.03)
            if lines and rng.random() < 0.15:
                # Hyphenation across lines: the previous line ends "hyphen-",
                # this one starts with the rest of the word.
                s, lid, prev = lines[-1]
                lines[-1] = (s, lid, prev.rstrip() + " " + rng.choice(ASCII_WORDS) + "-")
                text = rng.choice(["ated", "ing", "ée", "ness"]) + " " + text
            lines.append((f"P{p:02d}", f"L{len(lines) + 1:02d}", text))
    return lines


def ast_tokens(line):
    """The AST's tokens for one line, in reading order, as strings."""
    out = list(line["leading_punct"])
    for word in line["words"]:
        out.append(word["text"])
        out.extend(p["g"] for p in word["punct"])
    return out


def within_grammar(ast):
    """The frozen grammar gives P, S, L, W and C two digits each (as
    site/reader-coords.js's withinGrammar)."""
    if len(ast["lines"]) > 99 or len({line["stanza_id"] for line in ast["lines"]}) > 99:
        return False
    for line in ast["lines"]:
        if len(line["words"]) > 99:
            return False
        for word in line["words"]:
            if len(word["chars"]) > 99 or int(word["sentence_id"][1:]) > 99:
                return False
    return True


def format_coord(c):
    """parse_coord's output back to an address string."""
    s = f"P{c['P']:02d}.S{c['S']:02d}.L{c['L']:02d}.W{c['W']:02d}"
    if c["sub"]:
        s += f".{c['sub']}{c['sub_n']}"
    if c["C"] is not None:
        s += f".C{c['C']:02d}"
    if c["p"] is not None:
        s += f".p{c['p']}"
    if c["piece"]:
        p = c["piece"]
        s = f"JHW.{p['slot']}-{p['genesis']}{p['genesis_no']}.{p['stratum']}:" + s
    return s


_POEMS = []


def poems():
    """(case, lines) for every generated poem, generated once per run."""
    if not _POEMS:
        rng = random.Random(SEED)
        _POEMS.extend((case, gen_poem(rng)) for case in range(CASES))
    return list(_POEMS)


_ASTS = {}


def built(case, lines):
    """The default AST of a generated poem, built once (tests only read it)."""
    if case not in _ASTS:
        _ASTS[case] = build_piece_ast("p000", lines, enricher=NO_ENRICH)
    return _ASTS[case]


class TokenizerProperties(unittest.TestCase):
    def test_segments_join_back_to_the_exact_line(self):
        for case, lines in poems():
            for _, lid, text in lines:
                segs = line_segments(text)
                self.assertEqual("".join(s["text"] for s in segs), text, f"seed {SEED} case {case} {lid}")
                pos = 0
                for s in segs:
                    self.assertEqual(s["start"], pos, f"case {case} {lid}")
                    self.assertTrue(s["text"], f"case {case} {lid}: empty segment")
                    pos += len(s["text"])
                    kinds = {variorum_ast.char_class(ch) for ch in s["text"]}
                    if s["kind"] == "space":
                        self.assertEqual(kinds, {"space"})
                    elif s["kind"] == "word":
                        self.assertLessEqual(kinds, {"alnum", "joiner", "mark"})
                        self.assertIn(variorum_ast.char_class(s["text"][0]), ("alnum", "joiner"))
                    else:
                        self.assertNotIn("space", kinds)
                        self.assertNotIn("alnum", kinds)
                for a, b in zip(segs, segs[1:]):
                    self.assertFalse(a["kind"] == b["kind"] == "space", f"case {case} {lid}: split space run")
                    self.assertFalse(a["kind"] == b["kind"] == "word", f"case {case} {lid}: split word")

    def test_ast_tokens_are_the_line_without_its_whitespace(self):
        for case, lines in poems():
            ast = built(case, lines)
            for line, (_, lid, text) in zip(ast["lines"], lines):
                self.assertEqual(line["text"], text)
                expect = [s["text"] for s in line_segments(text) if s["kind"] != "space"]
                self.assertEqual("".join(ast_tokens(line)), "".join(expect), f"seed {SEED} case {case} {lid}")
                self.assertEqual([w["text"] for w in line["words"]],
                                 [s["text"] for s in line_segments(text) if s["kind"] == "word"])
                for word in line["words"]:
                    self.assertEqual("".join(c["g"] for c in word["chars"]), word["text"])
                    self.assertEqual([c["g"] for c in word["chars"]], word_chars(word["text"]))
                    # Only a word's first character can open with a mark.
                    for c in word["chars"][1:]:
                        self.assertNotEqual(variorum_ast.char_class(c["g"][0]), "mark")
                    for p in word["punct"]:
                        self.assertNotIn(variorum_ast.char_class(p["g"]), ("space", "alnum"))

    def test_rebuilding_from_tokens_and_whitespace_gives_the_exact_line(self):
        """Tokens plus the whitespace between them are the line: walking the
        line, every non-space character is the next AST token character."""
        for case, lines in poems():
            ast = built(case, lines)
            for line in ast["lines"]:
                stream = iter("".join(ast_tokens(line)))
                rebuilt = "".join(ch if variorum_ast.char_class(ch) == "space" else next(stream)
                                  for ch in line["text"])
                self.assertEqual(rebuilt, line["text"], f"case {case} {line['id']}")
                self.assertIsNone(next(stream, None), f"case {case} {line['id']}: tokens left over")

    def test_build_is_deterministic(self):
        for case, lines in poems():
            a = json.dumps(build_piece_ast("p000", lines, enricher=NO_ENRICH), ensure_ascii=False, sort_keys=True)
            b = json.dumps(build_piece_ast("p000", copy.deepcopy(lines), enricher=Enricher(enabled=False)),
                           ensure_ascii=False, sort_keys=True)
            self.assertEqual(a, b, f"case {case}")


class CoordinateProperties(unittest.TestCase):
    def test_generated_asts_validate_inside_the_grammar(self):
        checked = outside = 0
        for case, lines in poems():
            ast = built(case, lines)
            errors = validate_coord.validate_ast(ast)
            if within_grammar(ast):
                self.assertEqual(errors, [], f"seed {SEED} case {case}")
                checked += 1
            else:
                # Past two digits there is no address: the validator says so
                # for exactly those words and does not crash.
                outside += 1
                self.assertTrue(errors, f"case {case}")
                self.assertTrue(all("not a micro-address" in e for e in errors), errors[:3])
        self.assertGreater(checked, CASES // 2)
        self.assertGreater(outside, 0, "the generator made no very long line")

    def test_every_address_resolves_back_to_its_node(self):
        for case, lines in poems():
            ast = build_piece_ast("p000", lines, enricher=NO_ENRICH, slot="042", genesis_no="28")
            if not within_grammar(ast):
                continue
            prefix = ast["canonical_label"] + ":"
            for line in ast["lines"]:
                for word in line["words"]:
                    coord = word["coord"]
                    self.assertEqual(format_coord(validate_coord.parse_coord(coord)), coord)
                    self.assertIs(validate_coord.resolve(ast, coord)[1], word, f"case {case} {coord}")
                    self.assertIs(validate_coord.resolve(ast, prefix + coord)[1], word)
                    for c in word["chars"]:
                        addr = f"{coord}.{c['id']}"
                        self.assertEqual(format_coord(validate_coord.parse_coord(addr)), addr)
                        self.assertIs(validate_coord.resolve(ast, addr)[1], c)
                    for p in word["punct"]:
                        addr = f"{coord}.{p['id']}"
                        self.assertIs(validate_coord.resolve(ast, addr)[1], p)
                    if len(word["chars"]) < 99:
                        with self.assertRaises(ValueError):
                            validate_coord.resolve(ast, f"{coord}.C{len(word['chars']) + 1:02d}")
                    with self.assertRaises(ValueError):
                        validate_coord.resolve(ast, f"{coord}.p{len(word['punct']) + 1}")
                # A word index one past the line's end names nothing.
                if len(line["words"]) < 99:
                    s = line["words"][-1]["sentence_id"] if line["words"] else "S01"
                    with self.assertRaises(ValueError):
                        validate_coord.resolve(ast, f"{line['stanza_id']}.{s}.{line['id']}.W{len(line['words']) + 1:02d}")

    def test_coordinates_are_unique_and_sentences_contiguous(self):
        for case, lines in poems():
            ast = built(case, lines)
            coords = [w["coord"] for line in ast["lines"] for w in line["words"]]
            self.assertEqual(len(coords), len(set(coords)), f"case {case}")
            s_ids = [int(w["sentence_id"][1:]) for line in ast["lines"] for w in line["words"]]
            if s_ids:
                self.assertEqual(s_ids[0], 1)
                self.assertTrue(all(b - a in (0, 1) for a, b in zip(s_ids, s_ids[1:])), f"case {case}: {s_ids}")

    def test_changing_a_later_line_keeps_earlier_coordinates(self):
        rng = random.Random(SEED + 1)
        for case, lines in poems():
            if len(lines) < 2:
                continue
            k = rng.randrange(1, len(lines))
            changed = list(lines)
            changed[k] = (lines[k][0], lines[k][1], gen_line(rng))
            a = build_piece_ast("p000", lines, enricher=NO_ENRICH)
            b = build_piece_ast("p000", changed, enricher=NO_ENRICH)
            self.assertEqual(a["lines"][:k], b["lines"][:k], f"case {case}")

    def test_a_version_diffed_with_itself_has_no_operations(self):
        for case, lines in poems():
            ast = built(case, lines)
            d = variorum_diff.diff_asts(ast, ast)
            self.assertEqual(d["ops"], [], f"case {case}")
            self.assertEqual(d["summary"]["equal"], sum(len(line["words"]) for line in ast["lines"]))


class UnrelatedVersionStability(unittest.TestCase):
    """Adding a version must not move any existing version's coordinates."""

    def build_all(self, root, canonical):
        # Parsed from disk once, so the comparison reads what was written.
        on_disk = json.loads((Path(root) / "source" / "canonical.json").read_text())
        self.assertEqual(on_disk, canonical)
        out = {}
        for piece in canonical["pieces"]:
            for vid in piece["versionIds"]:
                lines, src = variorum_ast.load_canonical_piece(root, piece["id"], vid, canonical=on_disk)
                out[vid] = build_piece_ast(piece["id"], lines, enricher=NO_ENRICH, source=src)
        return out

    def test_adding_versions_leaves_existing_coordinates_alone(self):
        canonical = json.loads((ROOT / "source" / "canonical.json").read_text())
        rng = random.Random(SEED + 2)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "source").mkdir()
            shutil.copy(ROOT / "source" / "canonical.json", root / "source" / "canonical.json")
            before = self.build_all(root, canonical)
            # Default version of each piece, before.
            defaults = {p["id"]: variorum_ast.load_canonical_piece(root, p["id"], canonical=canonical)[0]
                        for p in canonical["pieces"]}

            grown = copy.deepcopy(canonical)
            for n, piece in enumerate([grown["pieces"][0], grown["pieces"][len(grown["pieces"]) // 2]]):
                # A new version of an existing piece, with its own blocks and
                # lines, appended after the piece's existing versions.
                block_ids = []
                for b in range(rng.randint(1, 3)):
                    line_ids = []
                    for i in range(rng.randint(1, 5)):
                        lid = f"zz-test-{n}-{b}-{i}"
                        line = dict(grown["lines"][0])
                        line.update({"id": lid, "originalText": gen_line(rng)})
                        grown["lines"].append(line)
                        line_ids.append(lid)
                    block = dict(grown["blocks"][0])
                    block.update({"id": f"zz-test-{n}-{b}", "lineIds": line_ids})
                    grown["blocks"].append(block)
                    block_ids.append(block["id"])
                version = dict(grown["versions"][0])
                version.update({"id": f"zz-test-{n}", "members": [{**grown["versions"][0]["members"][0],
                                                                   "blockIds": block_ids}]})
                grown["versions"].append(version)
                piece["versionIds"] = piece["versionIds"] + [version["id"]]
            # And a whole new piece.
            new_piece = dict(grown["pieces"][0])
            new_piece.update({"id": "pzz", "versionIds": ["zz-test-0"]})
            grown["pieces"].append(new_piece)
            (root / "source" / "canonical.json").write_text(json.dumps(grown, ensure_ascii=False))

            after = self.build_all(root, grown)
            for vid, ast in before.items():
                self.assertEqual(after[vid], ast, vid)
            for p in canonical["pieces"]:
                self.assertEqual(variorum_ast.load_canonical_piece(root, p["id"], canonical=grown)[0],
                                 defaults[p["id"]], p["id"])
            self.assertIn("zz-test-0", after)


class RegressionTests(unittest.TestCase):
    """One minimal case per defect the properties found (JHW #395)."""

    def words(self, *texts):
        lines = [("P01", f"L{i + 1:02d}", t) for i, t in enumerate(texts)]
        return build_piece_ast("p000", lines, enricher=NO_ENRICH)

    def test_letters_outside_ascii_stay_in_their_word(self):
        # Was: "caf" and "ber", the accented letters dropped from the AST.
        ast = self.words("café über железо")
        self.assertEqual([w["text"] for w in ast["lines"][0]["words"]],
                         ["café", "über", "железо"])

    def test_underscores_are_punctuation_not_dropped(self):
        # Was: the "__" blank vanished (neither word nor punctuation).
        word = self.words("a __ b")["lines"][0]["words"][0]
        self.assertEqual(word["punct"], [{"id": "p1", "g": "_"}, {"id": "p2", "g": "_"}])

    def test_a_combining_mark_stays_on_its_letter(self):
        # Was: the mark became the word's .p1 and the word ended before it.
        word = self.words("été")["lines"][0]["words"][0]
        self.assertEqual(word["text"], "été")
        self.assertEqual([c["g"] for c in word["chars"]], ["é", "t", "é"])
        self.assertEqual(word["punct"], [])

    def test_two_terminal_runs_between_words_end_one_sentence(self):
        # Was: "a. . b" gave b S03 with no S02, which the validator rejects.
        ast = self.words("a. . b", "c")
        self.assertEqual([w["sentence_id"] for w in ast["lines"][0]["words"]], ["S01", "S02"])
        self.assertEqual(ast["lines"][1]["words"][0]["sentence_id"], "S02")
        self.assertEqual(validate_coord.validate_ast(ast), [])

    def test_a_character_after_a_syllable_counts_inside_the_syllable(self):
        # Was: .s2.C01 resolved to the word's first character, not the
        # syllable's (frozen grammar: .C after .s is within that syllable).
        ast = self.words("hidden")
        word = ast["lines"][0]["words"][0]
        word["syllables"] = [{"id": "s1", "text": "hid", "stress": "?"},
                             {"id": "s2", "text": "den", "stress": "?"}]
        self.assertEqual(validate_coord.resolve(ast, word["coord"] + ".s2.C01")[1], {"id": "C01", "g": "d"})
        self.assertEqual(validate_coord.resolve(ast, word["coord"] + ".s2.C03")[1], {"id": "C03", "g": "n"})
        with self.assertRaises(ValueError):
            validate_coord.resolve(ast, word["coord"] + ".s2.C04")
        self.assertEqual(validate_coord.resolve(ast, word["coord"] + ".C04")[1], {"id": "C04", "g": "d"})

    def test_punctuation_glued_after_a_word_keeps_a_following_hyphen(self):
        # The corpus relies on this reading ("x#-y"); kept unchanged.
        ast = self.words("x#-y")
        words = ast["lines"][0]["words"]
        self.assertEqual([w["text"] for w in words], ["x", "y"])
        self.assertEqual([p["g"] for p in words[0]["punct"]], ["#", "-"])


if __name__ == "__main__":
    unittest.main()
