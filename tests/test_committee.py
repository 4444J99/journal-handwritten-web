"""The thesis committee (journal-handwritten-web #203): seats, filed prompts, dossier stubs, operator profiles."""
import copy
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import committee as cm  # noqa: E402

STUB_OK = """\
operator_id: "peer_frost"
display_name: "Robert Frost"
role: "craft_peer"          # strictly distinct from external "critic"
language_era: "Modern American English (1894–1963)"
prosodic_system:
  primary_substrate: "loose_iambic_pentameter"
  permitted_deviations: ["initial_trochaic_inversion", "feminine_ending"]
  avoided_patterns: ["ornate_periphrasis"]
  syntax_line_tension: "balanced_counterpoint"
  punctuation_role: "acoustic_rest"
variorum_hooks:
  primary_levels: ["L", "S.SW", ".s"] # subset
  best_for_strata: ["r0_to_r1_cut"]
axioms:
  - id: "AX01"
    statement: "A sentence's own intonation runs across the line."
  - id: "AX02"
    statement: "Meter is the frame the speech pulls against."
diagnostics:
  - id: "DG01"
    name: "Inert break"
    target_level: "L"
    signal: "Line ends coincide with clause ends in every line of a stanza."
    repair: "Move one break inside a clause."
corpus_calibration:
  public_domain_works: ["A Boy's Will (1913)", "North of Boston (1914)"]
  copyrighted_works: []
recommended_pairings:
  contrasting_peer: "Wallace Stevens"
  workshop_tension: "speech_vs_abstraction"
"""


def dossier(stub: str = STUB_OK, drop: int | None = None) -> str:
    parts = ["# Dossier\n"]
    for n, name in enumerate(cm.SECTIONS, 1):
        if n == drop:
            continue
        parts.append(f"## {n}. {name} and the rest of the heading\n\nText.\n")
    parts.append("```yaml\n" + stub + "```\n")
    return "\n".join(parts)


def tree() -> Path:
    """A temporary copy of the committee folder and schema."""
    tmp = Path(tempfile.mkdtemp())
    shutil.copytree(ROOT / cm.PROMPTS, tmp / cm.PROMPTS)   # seats and prompts only: saved dossiers stay out
    shutil.copy2(ROOT / cm.SEATS, tmp / cm.SEATS)
    return tmp


class Yaml(unittest.TestCase):
    def test_stub_subset(self):
        p = cm.parse_yaml(STUB_OK)
        self.assertEqual(p["role"], "craft_peer")
        self.assertEqual(p["variorum_hooks"]["primary_levels"], ["L", "S.SW", ".s"])
        self.assertEqual([a["id"] for a in p["axioms"]], ["AX01", "AX02"])
        self.assertEqual(p["diagnostics"][0]["target_level"], "L")
        self.assertEqual(p["corpus_calibration"]["copyrighted_works"], [])
        self.assertEqual(p["corpus_calibration"]["public_domain_works"][0], "A Boy's Will (1913)")

    def test_comment_inside_quotes_is_kept(self):
        self.assertEqual(cm.parse_yaml('a: "x # y"  # note\n'), {"a": "x # y"})

    def test_doubled_apostrophe_keeps_the_quote_open(self):
        self.assertEqual(cm.parse_yaml("a: 'it''s # here' # note\n"), {"a": "it's # here"})
        self.assertEqual(cm.parse_yaml("a: ['it''s # here', 'b'] # note\n"), {"a": ["it's # here", "b"]})
        self.assertEqual(cm.parse_yaml("a: 'x''' # note\n"), {"a": "x'"})

    def test_plain_scalar_apostrophe_does_not_hide_comment(self):
        self.assertEqual(cm.parse_yaml("statement: Writer's sentence. # source note\n"),
                         {"statement": "Writer's sentence."})
        self.assertEqual(cm.parse_yaml("statement: An early-'90s draft # source note\n"),
                         {"statement": "An early-'90s draft"})
        self.assertEqual(cm.parse_yaml("statement: Well, 'tis so # source note\n"),
                         {"statement": "Well, 'tis so"})
        self.assertEqual(cm.parse_yaml("a:\n  - 'x # y' # note\n  - it's # note\n"), {"a": ["x # y", "it's"]})

    def test_escaped_quotes_and_commas_in_flow_lists(self):
        self.assertEqual(cm.parse_yaml('a: ["A \\"quoted, title\\"", "Other"]\n'), {"a": ['A "quoted, title"', "Other"]})
        self.assertEqual(cm.parse_yaml("a: ['it''s, here', \"b\"]\n"), {"a": ["it's, here", "b"]})
        self.assertEqual(cm.parse_yaml('a: ["A \\"quoted # title\\"", "Other"]  # note\n'), {"a": ['A "quoted # title"', "Other"]})
        self.assertEqual(cm.parse_yaml('a: "x \\\\" # trailing\n'), {"a": "x \\"})
        for bad in ('a: ["open, "b"]\n', 'a: "x" y"\n', 'a: "x\n', "a: 'x' y'\n", 'a: "bad \\n escape"\n'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                cm.parse_yaml(bad)

    def test_scalars(self):
        self.assertEqual(cm.parse_yaml("a: 3\nb: true\nc: ~\nd: 'it''s'\ne: plain words\n"),
                         {"a": 3, "b": True, "c": None, "d": "it's", "e": "plain words"})

    def test_errors_are_reported_not_guessed(self):
        for bad in ("a: {b: 1}\n", "a: 1\na: 2\n", "a:\n  b: 1\n    c: 2\n", "just text\n", "", "a: &anchor x\n"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                cm.parse_yaml(bad)

    def test_block_list_of_scalars(self):
        self.assertEqual(cm.parse_yaml("xs:\n  - one\n  - \"two\"\n"), {"xs": ["one", "two"]})
        self.assertEqual(cm.parse_yaml("xs:\n- one\n- two\n"), {"xs": ["one", "two"]})


class Profile(unittest.TestCase):
    def setUp(self):
        self.p = cm.parse_yaml(STUB_OK)

    def test_valid(self):
        self.assertEqual(cm.validate_profile(self.p, slug="frost"), [])

    def bad(self, mutate, needle, **kw):
        p = copy.deepcopy(self.p)
        mutate(p)
        probs = cm.validate_profile(p, **kw)
        self.assertTrue(any(needle in x for x in probs), probs)

    def test_role_is_craft_peer_only(self):
        self.bad(lambda p: p.update(role="critic"), "role: must be 'craft_peer'")

    def test_operator_id(self):
        self.bad(lambda p: p.update(operator_id="frost"), "operator_id: must match")
        self.bad(lambda p: p.update(operator_id="peer_dante"), "does not match seat", slug="frost")

    def test_placeholders_refused_unless_template(self):
        self.bad(lambda p: p["axioms"][0].update(statement="..."), "placeholder")
        p = copy.deepcopy(self.p)
        p["axioms"][0]["statement"] = "..."
        self.assertEqual(cm.validate_profile(p, template=True), [])

    def test_levels_and_ids(self):
        self.bad(lambda p: p["variorum_hooks"].update(primary_levels=["L", "X"]), "unknown level 'X'")
        self.bad(lambda p: p["variorum_hooks"].update(primary_levels=["L", "L"]), "repeated level")
        self.bad(lambda p: p["diagnostics"][0].update(target_level="line"), "target_level: unknown level")
        self.bad(lambda p: p["axioms"][1].update(id="AX01"), "repeated AX01")
        self.bad(lambda p: p["axioms"][0].update(id="A1"), "must be AXNN")

    def test_shape(self):
        self.bad(lambda p: p.pop("diagnostics"), "profile.diagnostics: missing")
        self.bad(lambda p: p.update(extra=1), "profile.extra: unknown key")
        self.bad(lambda p: p["prosodic_system"].update(primary_substrate="Loose Iambic"), "snake_case")
        self.bad(lambda p: p["variorum_hooks"].update(best_for_strata=["S bridge"]), "must be an identifier")
        self.bad(lambda p: p.update(axioms=[]), "axioms: must be a non-empty list")
        self.assertEqual(cm.validate_profile([1]), ["profile is not a mapping"])

    def test_non_string_values_are_reported_not_raised(self):
        self.bad(lambda p: p["variorum_hooks"].update(primary_levels=[["L"], "P"]), "unknown level [\'L\']")
        self.bad(lambda p: p["axioms"][0].update(id=["AX01"]), "must be AXNN")
        self.bad(lambda p: p["diagnostics"][0].update(target_level=["L"]), "target_level: unknown level")
        p = copy.deepcopy(self.p)
        p["diagnostics"][0]["target_level"] = {"x": 1}
        self.assertTrue(cm.validate_profile(p, template=True))

    def test_schema_file_agrees_on_the_fixed_points(self):
        s = json.loads((ROOT / cm.SCHEMA).read_text())
        self.assertEqual(s["properties"]["role"], {"const": "craft_peer"})
        self.assertEqual(set(s["required"]), set(self.p))
        self.assertEqual(set(s["$defs"]["level"]["enum"]), cm.LEVELS)
        self.assertFalse(s["additionalProperties"])


class Markdown(unittest.TestCase):
    def test_nested_fences_stay_inside_the_outer_block(self):
        t = "intro\n```markdown\n# A\n```yaml\nk: v\n```\nafter\n```\ntail\n"
        (line, body), = cm.fenced_blocks(t, "markdown")
        self.assertEqual(line, 2)
        self.assertEqual(body, "# A\n```yaml\nk: v\n```\nafter")
        with self.assertRaises(ValueError):
            cm.fenced_blocks("```markdown\nno end\n", "markdown")

    def test_sections(self):
        self.assertEqual(cm.section_problems(dossier()), [])
        self.assertEqual(cm.section_problems(dossier(drop=5)), ["missing section 5 (Empirical Holdout ...)"])


class Filed(unittest.TestCase):
    """The repository's own committee folder."""

    def test_check_is_clean(self):
        self.assertEqual(cm.run_check(ROOT), [])

    def test_eleven_seats_in_named_order_with_prompts(self):
        seats = cm.load_seats(ROOT)
        self.assertEqual([s["slug"] for s in seats], cm.SLUGS)
        self.assertEqual(len(seats), 11)
        names = {s["display_name"] for s in seats}
        waves = {}
        for s in seats:
            self.assertIn(s["contrasting_peer"], names)
            self.assertNotEqual(s["contrasting_peer"], s["display_name"])
            waves.setdefault(s["suggested_wave"], []).append(s["slug"])
            t = (ROOT / s["prompt"]).read_text()
            self.assertIn(s["display_name"].split()[-1].replace("Alighieri", "Dante"), t)
            stub = cm.parse_yaml(cm.yaml_stub(t))
            self.assertEqual(stub["operator_id"], s["operator_id"])
            self.assertEqual(stub["role"], "craft_peer")
        self.assertEqual(sorted(waves[1]), ["chaucer", "dante", "frost", "shakespeare"])
        self.assertEqual(sorted(waves[2]), ["dickinson", "larkin"])
        self.assertEqual(sorted(waves[3]), ["cummings", "stevens", "whitman"])
        self.assertEqual(sorted(waves[4]), ["eliot", "joyce"])

    def test_every_filed_stub_validates_once_its_placeholders_are_filled(self):
        """A dossier that keeps a prompt's own identifiers (S_bridge_..., r0_to_r1_...) must pass."""
        for s in cm.load_seats(ROOT):
            stub = cm.parse_yaml(cm.yaml_stub((ROOT / s["prompt"]).read_text()))
            stub["axioms"][0]["statement"] = "Filled."
            for k in ("name", "signal", "repair"):
                stub["diagnostics"][0][k] = "Filled."
            with self.subTest(seat=s["slug"]):
                self.assertEqual(cm.validate_profile(stub, slug=s["slug"]), [])
        self.assertTrue(any(x.startswith("S_") for s in cm.load_seats(ROOT)
                            for x in cm.parse_yaml(cm.yaml_stub((ROOT / s["prompt"]).read_text()))["variorum_hooks"]["best_for_strata"]))

    def test_fill(self):
        t = cm.fill(ROOT, "dante")
        self.assertIn("**TARGET_AUTHOR:** Dante Alighieri", t)
        self.assertIn("**CONTRASTING_COMMITTEE_PEER:** Philip Larkin", t)
        self.assertIn('operator_id: "peer_dante"', t)
        self.assertIn('display_name: "Dante Alighieri"', t)
        self.assertIn('contrasting_peer: "Philip Larkin"', t)
        self.assertNotIn("lastname_slug", t)
        self.assertNotIn("[e.g., Robert Frost]", t)
        self.assertIn("**TARGET_WRITING_CONTEXT:**", t)
        with self.assertRaises(SystemExit):
            cm.fill(ROOT, "nobody")


class Extract(unittest.TestCase):
    def test_extract_reproduces_the_filed_files(self):
        """A synthetic issue built from the filed prompts round-trips through extract()."""
        seats = cm.load_seats(ROOT)
        uni = (ROOT / cm.PROMPTS / "universal.md").read_text()
        rows = "\n".join(
            f"| **{i}** | **{s['display_name']}** | {s['language_era']} | {s['focal_works']} | **{s['contrasting_peer']}** ({s['contrast']}) |"
            for i, s in enumerate(seats, 1))
        wave_rows = "\n".join(f"| **Wave {s['suggested_wave']}: x** | **{s['display_name'].replace('Geoffrey ', '')}** | a | b |" for s in seats)
        body = ("## Sequenced Research Roadmap\n\n| Wave | Member | Focus | Base |\n| :--- | :--- | :--- | :--- |\n" + wave_rows +
                "\n\n## Keeping Your Committee Distinct\n\n## The Universal Prompt (Copy & Paste)\n\n```markdown\n" + uni +
                "```\n\n## Quick-Fill Matrix for Your 11 Committee Members\n\n| # | A | B | C | D |\n| :--- | :--- | :--- | :--- | :--- |\n" + rows +
                "\n\n## Practical Tips\n")
        comment = "## Turn 4 — Assistant\n\n" + "\n---\n\n".join(
            f"## {i}. {s['display_name']}\n\n```markdown\n" + (ROOT / s["prompt"]).read_text() + "```\n"
            for i, s in enumerate(seats, 1)) + "\n## Turn 5 — User\n"
        files = cm.extract(body, comment)
        for rel, content in files.items():
            if rel.endswith("seats.json"):
                self.assertEqual(json.loads(content)["seats"], seats)
            else:
                self.assertEqual(content, (ROOT / rel).read_text(), rel)


class Dossiers(unittest.TestCase):
    def setUp(self):
        self.root = tree()
        self.addCleanup(shutil.rmtree, self.root)
        self.d = self.root / cm.DOSSIERS
        self.d.mkdir()

    def test_dossier_needs_its_profile_and_stays_in_step(self):
        (self.d / "frost.md").write_text(dossier())
        probs = cm.run_check(self.root)
        self.assertTrue(any("profiles/frost.json: missing" in p for p in probs), probs)
        prof, dp = cm.profile_from_dossier(dossier(), "frost")
        self.assertEqual(dp, [])
        (self.root / cm.PROFILES).mkdir()
        (self.root / cm.PROFILES / "frost.json").write_text(json.dumps(prof))
        self.assertEqual(cm.run_check(self.root), [])
        (self.d / "frost.md").write_text(dossier(STUB_OK.replace("balanced_counterpoint", "end_stopped_aphorism")))
        self.assertTrue(any("out of date" in p for p in cm.run_check(self.root)))

    def test_malformed_saved_profile_is_a_problem(self):
        (self.d / "frost.md").write_text(dossier())
        (self.root / cm.PROFILES).mkdir()
        (self.root / cm.PROFILES / "frost.json").write_text('{"operator_id": ')
        probs = cm.run_check(self.root)
        self.assertTrue(any("profiles/frost.json: not valid JSON" in p for p in probs), probs)

    def test_bad_dossiers(self):
        (self.d / "frost.md").write_text(dossier(drop=3))
        self.assertTrue(any("missing section 3" in p for p in cm.run_check(self.root)))
        (self.d / "frost.md").write_text(dossier(STUB_OK.replace('"craft_peer"', '"critic"')))
        self.assertTrue(any("role: must be 'craft_peer'" in p for p in cm.run_check(self.root)))
        (self.d / "frost.md").write_text(dossier().replace("```yaml", "```text"))
        self.assertTrue(any("expected exactly one ```yaml block" in p for p in cm.run_check(self.root)))
        (self.d / "frost.md").write_text(dossier(STUB_OK.replace("peer_frost", "peer_dante")))
        self.assertTrue(any("does not match seat 'frost'" in p for p in cm.run_check(self.root)))

    def test_strays_and_orphans(self):
        (self.d / "keats.md").write_text(dossier())
        (self.root / cm.PROFILES).mkdir()
        (self.root / cm.PROFILES / "dante.json").write_text("{}")
        probs = cm.run_check(self.root)
        self.assertIn("docs/committee/dossiers/keats.md: not a seat", probs)
        self.assertIn("docs/committee/profiles/dante.json: has no dossier", probs)

    def test_seats_and_prompts_damage(self):
        seats = json.loads((self.root / cm.SEATS).read_text())
        seats["seats"][0]["contrasting_peer"] = "Ezra Pound"
        seats["seats"].append(dict(seats["seats"][1]))
        (self.root / cm.SEATS).write_text(json.dumps(seats))
        (self.root / cm.PROMPTS / "joyce.md").unlink()
        probs = cm.run_check(self.root)
        self.assertTrue(any("eleven in the order named" in p for p in probs))
        self.assertTrue(any("'Ezra Pound' is not a seat" in p for p in probs))
        self.assertIn("docs/committee/prompts/joyce.md: missing", probs)

    def test_profile_command(self):
        (self.d / "frost.md").write_text(dossier())
        old = cm.ROOT
        cm.ROOT = self.root
        try:
            self.assertEqual(cm.main(["profile", "frost"]), 0)
            self.assertEqual(cm.main(["check"]), 0)
            with self.assertRaises(SystemExit):
                cm.main(["profile", "dante"])
            (self.d / "frost.md").write_text(dossier(STUB_OK.replace('"AX02"', '"AX01"')))
            self.assertEqual(cm.main(["profile", "frost"]), 1)
        finally:
            cm.ROOT = old
        self.assertEqual(json.loads((self.root / cm.PROFILES / "frost.json").read_text())["operator_id"], "peer_frost")


if __name__ == "__main__":
    unittest.main()
