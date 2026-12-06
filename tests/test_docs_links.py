"""tools/docs_links.py: relative links, anchors and chat-record completeness (journal-handwritten-web #499)."""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import docs_links  # noqa: E402

GOOD_RECORD = "# Title\n\n## Produced\n\n- x\n\n## Author decisions\n\n- none\n\n## Plan / next steps\n\n- y\n\n## Status\n\n- z\n"
README_ROW = "| Date | Chat | Status |\n|---|---|---|\n| 2026-01-02 | [{name}]({name}.md) | ok |\n"


def write(root, rel, text):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def tree(root, record_name="2026-01-02-alpha", record=GOOD_RECORD, row=True):
    write(root, "README.md", "# Top\n\nSee [guide](docs/guide.md#setup-steps).\n")
    write(root, "CLAUDE.md", "# Rules\n")
    write(root, "docs/guide.md", "# Guide\n\n## Setup steps\n\n## Setup steps\n\n[back](../README.md)\n")
    write(root, f"docs/chats/{record_name}.md", record)
    write(root, "docs/chats/README.md", "# Chat log\n\n" + (README_ROW.format(name=record_name) if row else ""))


def check(root):
    return docs_links.run_check(Path(root))


class Links(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        tree(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def _readme_ok(self, body):
        write(self.root, "README.md", "# Top\n\n" + body)
        return check(self.root)

    def test_reference_definition_title_is_not_scanned_for_links(self):
        self.assertEqual(self._readme_ok('[g]\n\n[g]: docs/guide.md "Example: [label](missing.md)"\n'), [])

    def test_shadowed_reference_definition_is_ignored(self):
        self.assertEqual(self._readme_ok("[g]\n\n[g]: docs/guide.md\n[G]: missing.md\n"), [])

    def test_inline_comment_in_heading_is_removed_from_anchor(self):
        self.assertEqual(self._readme_ok("# Set<!-- note -->up\n\n[go](#setup)\n"), [])

    def test_fence_opened_on_list_marker_line_is_code(self):
        self.assertEqual(self._readme_ok("- ~~~markdown\n  [example](missing.md)\n  ~~~\n"), [])

    def test_escaped_bracket_in_link_label_is_still_a_link(self):
        problems = self._readme_ok("[a\\]b](missing.md)\n")
        self.assertEqual(len(problems), 1)
        self.assertIn("missing.md", problems[0])

    def test_link_syntax_in_image_description_is_not_a_link(self):
        self.assertEqual(self._readme_ok("![See [guide](missing.md)](docs/guide.md)\n"), [])

    def test_chat_index_table_needs_matching_column_counts(self):
        tree(self.root)
        write(self.root, "docs/chats/README.md",
              "# Chat log\n\n| Date | Chat | Status |\n|---|---|\n| 2026-01-02 | [x](2026-01-02-alpha.md) |\n")
        self.assertTrue(any("no row" in p for p in check(self.root)))

    def test_clean_tree_passes(self):
        self.assertEqual(check(self.root), [])

    def test_broken_file_link_is_reported_with_file_and_line(self):
        write(self.root, "docs/guide.md", "# Guide\n\n## Setup steps\n\n[gone](missing.md)\n")
        problems = check(self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("docs/guide.md:5", problems[0])
        self.assertIn("missing.md", problems[0])

    def test_broken_anchor_is_reported_and_duplicate_heading_suffix_resolves(self):
        write(self.root, "README.md", "# Top\n\n[a](docs/guide.md#setup-steps-1) [b](docs/guide.md#nope)\n")
        problems = check(self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("#nope", problems[0])

    def test_same_file_anchor(self):
        write(self.root, "README.md", "# Top\n\n## Part (two)\n\n[ok](#part-two) [bad](#part-three)\n")
        problems = check(self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("part-three", problems[0])

    def test_external_code_and_fenced_links_are_ignored(self):
        write(self.root, "README.md", "# Top\n\n[w](https://example.invalid/x) [m](mailto:noreply@example.com) "
              "`[c](nope.md)`\n\n```\n[f](nope2.md)\n```\n")
        self.assertEqual(check(self.root), [])

    def test_reference_definition_and_directory_target(self):
        write(self.root, "README.md", "# Top\n\n[d]: docs/\n[e]: docs/absent.md\n")
        problems = check(self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("absent.md", problems[0])

    def test_fragment_on_non_markdown_target_is_not_checked(self):
        write(self.root, "tools/x.py", "pass\n")
        write(self.root, "README.md", "# Top\n\n[l](tools/x.py#L12)\n")
        self.assertEqual(check(self.root), [])

    def test_link_outside_the_repository_is_reported(self):
        write(self.root, "README.md", "# Top\n\n[o](../../outside.md)\n")
        self.assertIn("leaves the repository", check(self.root)[0])

    def test_short_fence_inside_longer_fence_stays_code(self):
        write(self.root, "README.md", "# Top\n\n````\n```\n[example](not-a-real-file.md)\n```\n````\n\n[real](gone.md)\n")
        problems = check(self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("gone.md", problems[0])

    def test_percent_encoded_utf8_path_and_fragment(self):
        write(self.root, "docs/caf\u00e9.md", "# Caf\u00e9\n")
        write(self.root, "README.md", "# Top\n\n[a](docs/caf%C3%A9.md) [b](docs/caf%C3%A9.md#caf%C3%A9) [c](docs/caf%C3%A9.md#nope)\n")
        problems = check(self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("#nope", problems[0])

    def test_link_split_across_lines_is_checked_with_its_line(self):
        write(self.root, "README.md", "# Top\n\n[broken link](\nmissing.md\n)\n")
        problems = check(self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("README.md:4", problems[0])

    def test_text_across_a_blank_line_is_not_a_link(self):
        write(self.root, "README.md", "# Top\n\n[not\n\na link](missing.md)\n")
        self.assertEqual(check(self.root), [])

    def test_emphasis_and_setext_headings_make_anchors(self):
        write(self.root, "docs/h.md", "# _Setup_\n\nSetext title\n===========\n\n## snake_case_name\n")
        write(self.root, "README.md", "# Top\n\n[a](docs/h.md#setup) [b](docs/h.md#setext-title) [c](docs/h.md#snake_case_name) [d](docs/h.md#_setup_)\n")
        problems = check(self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("#_setup_", problems[0])

    def test_code_span_across_lines_is_code(self):
        write(self.root, "README.md", "# Top\n\nsee `a\n[example](missing.md)\nb` end\n")
        self.assertEqual(check(self.root), [])

    def test_backslash_escaped_parentheses_in_destination(self):
        write(self.root, "docs/guide(draft).md", "# G\n")
        write(self.root, "README.md", "# Top\n\n[g](docs/guide\\(draft\\).md) [h](docs/guide(draft).md)\n")
        self.assertEqual(check(self.root), [])

    def test_indented_code_block_is_code_but_list_continuation_is_not(self):
        write(self.root, "docs/guide.md", "# Guide\n\n## Setup steps\n\nText:\n\n    [example](missing.md)\n")
        self.assertEqual(check(self.root), [])
        write(self.root, "docs/guide.md", "# Guide\n\n## Setup steps\n\n1. item\n\n    [real](missing.md)\n")
        self.assertEqual(len(check(self.root)), 1)

    def test_html_comment_is_not_a_link_and_keeps_line_numbers(self):
        write(self.root, "docs/guide.md",
              "# Guide\n\n## Setup steps\n\n<!-- [old](removed.md)\nstill [old](gone.md) -->\n\n[x](nope.md)\n")
        problems = check(self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("docs/guide.md:8", problems[0])

    def test_image_nested_in_a_link_is_checked(self):
        write(self.root, "docs/guide.md",
              "# Guide\n\n## Setup steps\n\n[![Preview](missing.png)](https://example.com/full)\n")
        problems = check(self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("missing.png", problems[0])
        self.assertIn("docs/guide.md:5", problems[0])

    def test_heading_slug_skips_anchors_already_taken(self):
        write(self.root, "docs/guide.md",
              "# Guide\n\n## Setup steps\n\n## Setup\n\n## Setup\n\n## Setup-1\n\n[a](#setup) [b](#setup-1) [c](#setup-1-1)\n")
        self.assertEqual(check(self.root), [])
        write(self.root, "docs/guide.md", "# Guide\n\n## Setup steps\n\n## Setup\n\n## Setup\n\n## Setup-1\n\n[c](#setup-2)\n")
        self.assertEqual(len(check(self.root)), 1)

    def test_comment_marker_in_inline_code_does_not_hide_the_rest(self):
        write(self.root, "docs/guide.md", "# Guide\n\n## Setup steps\n\nUse `<!--` to open a comment.\n\n[x](nope.md)\n")
        self.assertEqual(len(check(self.root)), 1)

    def test_fence_nested_in_a_list_item_is_code(self):
        write(self.root, "docs/guide.md",
              "# Guide\n\n## Setup steps\n\n1. Example:\n\n    ```markdown\n\n    [example](missing.md)\n\n    ```\n")
        self.assertEqual(check(self.root), [])

    def test_parenthesized_title(self):
        write(self.root, "docs/guide.md", "# Guide\n\n## Setup steps\n\n[x](missing.md (Optional title))\n")
        problems = check(self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("missing.md", problems[0])


class Records(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_record_without_row_is_reported(self):
        tree(self.root, row=False)
        problems = check(self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("no row", problems[0])

    def test_row_pointing_at_missing_record_is_reported(self):
        tree(self.root)
        write(self.root, "docs/chats/README.md", "# Chat log\n\n" + README_ROW.format(name="2026-01-02-alpha")
              + "| 2026-01-03 | [b](2026-01-03-beta.md) | ok |\n")
        problems = check(self.root)  # reported as a broken link and as a row with no record
        self.assertEqual(len(problems), 2)
        self.assertTrue(any("row links to a record that does not exist" in p for p in problems))

    def test_angle_bracket_destination_in_readme_row(self):
        tree(self.root)
        write(self.root, "docs/chats/README.md", "# Chat log\n\n| Date | Chat | Status |\n|---|---|---|\n| 2026-01-02 | [Alpha](<2026-01-02-alpha.md>) | ok |\n")
        self.assertEqual(check(self.root), [])

    def test_reference_style_link_in_readme_row(self):
        tree(self.root)
        write(self.root, "docs/chats/README.md",
              "# Chat log\n\n| Date | Chat | Status |\n|---|---|---|\n| 2026-01-02 | [Alpha][a] | ok |\n\n[a]: 2026-01-02-alpha.md\n")
        self.assertEqual(check(self.root), [])

    def test_table_without_leading_pipe(self):
        tree(self.root)
        write(self.root, "docs/chats/README.md",
              "# Chat log\n\nDate | Chat | Status\n--- | --- | ---\n2026-01-02 | [Alpha](2026-01-02-alpha.md) | ok\n")
        self.assertEqual(check(self.root), [])

    def test_row_destination_with_query_or_dotdot_is_normalized(self):
        tree(self.root)
        write(self.root, "docs/chats/README.md", "# Chat log\n\n| Date | Chat | Status |\n|---|---|---|\n| 2026-01-02 | [Alpha](2026-01-02-alpha.md?raw=1) | ok |\n")
        self.assertEqual(check(self.root), [])
        write(self.root, "docs/chats/README.md",
              "# Chat log\n\n| Date | Chat | Status |\n|---|---|---|\n| 2026-01-02 | [Alpha](../../docs/chats/2026-01-02-alpha.md) | ok |\n")
        self.assertEqual(check(self.root), [])

    def test_non_markdown_file_among_records_is_reported(self):
        tree(self.root)
        write(self.root, "docs/chats/2026-01-02-alpha.json", "{}")
        problems = check(self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("2026-01-02-alpha.json", problems[0])

    def test_missing_sections_are_each_reported_and_qualifiers_are_accepted(self):
        tree(self.root, record="# T\n\n## Produced\n\n## Author decisions (stated by him)\n\n## Plan / next steps (suggestions)\n")
        problems = check(self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("Status", problems[0])

    def test_bad_name_and_impossible_date(self):
        tree(self.root, record_name="notes-alpha")
        self.assertTrue(any("name is not" in p for p in check(self.root)))
        tmp2 = tempfile.TemporaryDirectory()
        tree(tmp2.name, record_name="2026-13-40-alpha")
        self.assertTrue(any("name is not" in p for p in check(tmp2.name)))
        tmp2.cleanup()

    def test_readme_process_prompts_are_not_records(self):
        tree(self.root)
        write(self.root, "docs/chats/PROCESS.md", "# Process\n")
        write(self.root, "docs/chats/PROMPTS.md", "# Prompts\n")
        self.assertEqual(check(self.root), [])


class ReviewRegressions(unittest.TestCase):
    """One case per Codex / CodeRabbit finding on PR #510 (rounds 3 onward)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        tree(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def readme(self, body):
        write(self.root, "README.md", body)
        return check(self.root)

    def broken(self, body):
        return [p for p in self.readme(body) if "broken" in p]

    def test_comment_marker_in_inline_code_opens_no_comment(self):
        self.assertTrue(self.broken("Use `<!--` to open a comment.\n\n[x](missing.md)\n"))

    def test_fence_in_comment_opens_no_code_block(self):
        self.assertTrue(self.broken("<!--\n```\n-->\n\n[x](missing.md)\n"))

    def test_fence_with_backtick_info_string_is_not_a_fence(self):
        self.assertTrue(self.broken("```token``` text\n\n[x](missing.md)\n"))

    def test_fence_inside_blockquote_is_code(self):
        self.assertEqual(self.broken("> ~~~markdown\n> [example](missing.md)\n> ~~~\n"), [])

    def test_escaped_opening_bracket_is_not_a_link(self):
        self.assertEqual(self.broken("\\[example](missing.md)\n"), [])
        self.assertTrue(self.broken("\\\\[example](missing.md)\n"))

    def test_heading_character_reference_decoded_for_slug(self):
        self.assertEqual(self.readme("# Caf&eacute;\n\n[go](#caf%C3%A9)\n"), [])

    def test_footnote_definition_is_not_a_link(self):
        self.assertEqual(self.readme("A statement.[^1]\n\n[^1]: Supporting evidence.\n"), [])

    def test_reference_definition_destination_on_next_line(self):
        self.assertTrue(self.broken("[guide][g]\n\n[g]:\n  missing.md\n"))

    def test_first_reference_definition_wins(self):
        self.assertEqual(docs_links.reference_defs("[a]: alpha.md\n\n[a]: beta.md\n"), {"a": "alpha.md"})

    def test_commented_heading_is_not_an_anchor(self):
        self.assertTrue(self.broken("<!--\n## Hidden\n-->\n\n[x](#hidden)\n"))

    def test_explicit_anchor_in_fence_or_comment_does_not_count(self):
        self.assertTrue(self.broken('```\n<a id="ghost"></a>\n```\n\n[x](#ghost)\n'))
        self.assertTrue(self.broken('<!-- <a id="ghost"></a> -->\n\n[x](#ghost)\n'))

    def test_character_reference_in_destination(self):
        write(self.root, "docs/a&b.md", "# A\n")
        self.assertEqual(self.readme("[x](docs/a&amp;b.md)\n"), [])

    def test_row_needs_a_table(self):
        write(self.root, "docs/chats/README.md", "# Chat log\n\n| [Alpha](2026-01-02-alpha.md) |\n")
        self.assertTrue([p for p in check(self.root) if "no row" in p])

    def test_table_inside_comment_is_not_a_row(self):
        write(self.root, "docs/chats/README.md", "# Chat log\n\n<!--\n" + README_ROW.format(name="2026-01-02-alpha") + "-->\n")
        self.assertTrue([p for p in check(self.root) if "no row" in p])

    def test_commented_section_does_not_count(self):
        record = GOOD_RECORD.replace("## Status\n\n- z\n", "<!--\n## Status\nTODO\n-->\n")
        write(self.root, "docs/chats/2026-01-02-alpha.md", record)
        self.assertTrue([p for p in check(self.root) if "missing section" in p and "Status" in p])

    def test_comment_marker_in_indented_code_opens_no_comment(self):
        self.assertTrue(self.broken("para\n\n    <!-- example\n\n[broken](missing.md)\n"))

    def test_heading_in_block_quote_is_an_anchor(self):
        self.assertEqual(self.readme("> ## Setup\n\n[go](#setup)\n"), [])

    def test_nested_parentheses_in_destination(self):
        self.assertTrue(self.broken("[broken](missing(foo(bar)).md)\n"))

    def test_emphasised_heading_slug(self):
        self.assertEqual(self.readme("# _Setup_\n\n[go](#setup)\n"), [])

    def test_quoted_unclosed_fence_ends_with_blockquote(self):
        self.assertTrue(self.broken("> ```md\n> example\n\n[broken](missing.md)\n"))
        self.assertTrue(self.broken("> > ```md\n> > example\n> [broken](missing.md)\n"))
        self.assertEqual(self.broken("> ```md\n> > ```\n> [example](missing.md)\n> ```\n"), [])

    def test_indented_closing_fence_is_code_content(self):
        self.assertEqual(self.broken("```\n    ```\n[example](absent.md)\n```\n"), [])
        self.assertEqual(self.broken("```\n\t```\n[example](absent.md)\n```\n"), [])
        self.assertEqual(self.broken("> ```\n>     ```\n> [example](absent.md)\n> ```\n"), [])
        self.assertTrue(self.broken("```\n   ```\n[real](absent.md)\n"))

    def test_heading_reference_links_use_display_text_for_slug(self):
        self.assertEqual(self.readme("# [Setup][guide]\n\n[guide]: docs/guide.md\n\n[go](#setup)\n"), [])
        bad = self.readme("# [Setup][guide]\n\n[guide]: docs/guide.md\n\n[bad](#setupguide)\n")
        self.assertEqual(len(bad), 1)
        self.assertIn("#setupguide", bad[0])
        self.assertEqual(self.readme("# [Setup][]\n\n[setup]: docs/guide.md\n\n[go](#setup)\n"), [])
        self.assertEqual(self.readme("# [Setup][undef]\n\n[go](#setupundef)\n"), [])
        self.assertEqual(self.readme("# `[Setup][guide]`\n\n[guide]: docs/guide.md\n\n[go](#setupguide)\n"), [])
        self.assertEqual(self.readme("# [`Setup`][guide]\n\n[guide]: docs/guide.md\n\n[go](#setup)\n"), [])
        self.assertEqual(self.readme("# [`check.py`](docs/guide.md)\n\n[go](#checkpy)\n"), [])
        self.assertEqual(
            self.readme("# [![Logo][img]][guide]\n\n[img]: docs/guide.md\n[guide]: docs/guide.md\n\n[go](#logo)\n"),
            [],
        )


class Allowlist(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        tree(self.root, row=False)

    def tearDown(self):
        self.tmp.cleanup()

    def test_entry_with_reason_silences_and_stale_entry_is_reported(self):
        write(self.root, "tools/docs_links_allow.txt",
              "# comment\nrow | docs/chats/2026-01-02-alpha.md | - | index only\n")
        self.assertEqual(check(self.root), [])
        write(self.root, "tools/docs_links_allow.txt",
              "row | docs/chats/2026-01-02-alpha.md | - | index only\nlink | README.md | gone.md | old\n")
        problems = check(self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("matches nothing", problems[0])

    def test_entry_without_reason_is_malformed(self):
        write(self.root, "tools/docs_links_allow.txt", "row | docs/chats/2026-01-02-alpha.md | -\n")
        self.assertTrue(any("malformed" in p for p in check(self.root)))


class ReviewRound(unittest.TestCase):
    """Fixes for the Codex and CodeRabbit findings on #510."""

    def links(self, text, **kw):
        return [t for _, t in docs_links.extract_links(text, **kw)]

    def test_raw_html_block_not_scanned(self):
        self.assertEqual(self.links("<pre>\n[example](missing.md)\n</pre>\n[real](ok.md)\n"), ["ok.md"])

    def test_code_span_does_not_cross_heading(self):
        text = "An unmatched ` delimiter\n# [broken](missing.md)\nA final ` delimiter\n"
        self.assertEqual(self.links(text), ["missing.md"])

    def test_underscores_only_for_emphasis(self):
        self.assertIn("_private", docs_links.anchors("# _private\n"))
        self.assertIn("init", docs_links.anchors("# __init__\n"))
        self.assertIn("snake_case_name", docs_links.anchors("# snake_case_name\n"))

    def test_autolink_text_kept_in_slug(self):
        self.assertIn("httpsexamplecom", docs_links.anchors("# <https://example.com>\n"))

    def test_multiline_setext_heading(self):
        self.assertEqual(docs_links.anchors("First line\nsecond line\n===========\n"), {"first-line-second-line"})

    def test_quoted_and_list_indented_code_not_scanned(self):
        self.assertEqual(self.links(">     [example](missing.md)\n"), [])
        self.assertEqual(self.links("> [example](missing.md)\n"), ["missing.md"])
        self.assertEqual(self.links("- Example:\n\n      [example](missing.md)\n"), [])

    def test_tab_indented_heading_is_not_a_section(self):
        self.assertEqual(docs_links.sections_of("\t## Status\n"), [])

    def test_prose_is_not_a_reference_definition(self):
        self.assertEqual(self.links("[Note]: This is explanatory prose.\n"), [])
        self.assertEqual(self.links("[n]: ok.md \"title\"\n"), ["ok.md"])

    def test_table_stops_at_block_start(self):
        lines = list(enumerate("| a | b |\n|---|---|\n| 1 | 2 |\n# Outside\n[Alpha](x.md)\n".split("\n"), 1))
        self.assertEqual([n for n, _ in docs_links.table_row_lines(lines)], [1, 2, 3])

    def test_image_does_not_count_as_index_row(self):
        with tempfile.TemporaryDirectory() as d:
            tree(d, row=False)
            write(d, "docs/chats/README.md", "# Chat log\n\n| Date | Chat |\n|---|---|\n| x | ![a](2026-01-02-alpha.md) |\n")
            self.assertTrue(any("no row" in p for p in check(d)))

    def test_touches_link_target(self):
        with tempfile.TemporaryDirectory() as d:
            tree(d)
            write(d, "assets/guide.md", "# G\n")
            write(d, "docs/guide.md", "# Guide\n\n## Setup steps\n\n[a](../assets/guide.md#g)\n")
            self.assertTrue(docs_links.touches_link_target(Path(d), ["assets/guide.md"]))
            self.assertFalse(docs_links.touches_link_target(Path(d), ["assets/other.md"]))


class ChangedSelection(unittest.TestCase):
    def test_deleted_link_target_selects_docs_links(self):
        import check as chk
        with tempfile.TemporaryDirectory() as d:
            write(d, "README.md", "[g](assets/guide.md#setup)\n")
            write(d, "tools/docs_links.py", "")
            names = [c.name for c in chk.select_changed_checks(["assets/guide.md"], list(chk.CHECKS), Path(d))]
            self.assertIn("docs-links", names)


class Repository(unittest.TestCase):
    def test_repository_passes(self):
        self.assertEqual(docs_links.run_check(ROOT), [])

    def test_main_exit_codes(self):
        with tempfile.TemporaryDirectory() as d:
            tree(d)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(docs_links.main(["--root", d]), 0)
            write(d, "docs/guide.md", "# Guide\n\n## Setup steps\n\n[x](nope.md)\n")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(docs_links.main(["--root", d]), 1)
            self.assertIn("1 problem(s)", out.getvalue())


if __name__ == "__main__":
    unittest.main()
