"""tools/profile_check.py: the author's profile text against Instagram's limits; never wording (#454).

No real profile text appears here: every value is a placeholder of a given length."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import profile_check as pc  # noqa: E402

TEMPLATE = ROOT / "release" / "profile" / "profile.template.json"
INDEX = "https://versforms.pages.dev/links/"


def profile(name="Test", bio="b" * 20, links=None, **over):
    d = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    d["is_template"] = False
    d["name"]["value"] = name
    d["bio"]["value"] = bio
    d["links"]["value"] = [{"url": INDEX, "label": None}] if links is None else links
    d.update(over)
    return d


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, data, name="profile.json"):
        p = self.dir / name
        p.write_text(data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8")
        return p

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = pc.main([str(a) for a in args])
        return code, out.getvalue(), err.getvalue()

    def result(self, rep, check):
        return next(r for r in rep["checks"] if r["check"] == check)


class NoFile(Base):
    def test_no_profile_file_exits_0_with_the_message(self):
        code, out, _ = self.run_main(self.dir / "profile.json")
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "no profile text yet")

    def test_run_check_without_a_file_is_clean(self):
        self.assertEqual(pc.run_check(ROOT, self.dir / "profile.json"), ([], ["no profile text yet"]))


class Template(Base):
    def test_template_holds_no_text(self):
        d = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        self.assertEqual(d["schema"], pc.SCHEMA)
        self.assertTrue(d["is_template"])
        self.assertIsNone(d["name"]["value"])
        self.assertIsNone(d["bio"]["value"])
        self.assertEqual(d["links"]["value"], [])
        self.assertEqual(d["username"]["value"], "vers.forms")
        for f in pc.FIELDS:
            self.assertTrue(d[f]["_doc"].strip(), f)

    def test_template_passes_with_empty_fields(self):
        rep = pc.evaluate(TEMPLATE)
        self.assertTrue(rep["ok"])
        self.assertTrue(rep["is_template"])
        for f in ("name", "bio", "links"):
            self.assertEqual(self.result(rep, f)["result"], "EMPTY")


class Limits(Base):
    def test_a_valid_fixture_passes(self):
        p = self.write(profile(links=[{"url": INDEX, "label": "L" * 10},
                                      {"url": "https://example.org/a", "label": None}]))
        code, out, _ = self.run_main(p)
        self.assertEqual(code, 0, out)
        self.assertIn("profile: pass", out)
        rep = pc.evaluate(p)
        self.assertIn("link-in-bio index", self.result(rep, "link 1")["detail"])
        self.assertIn("entered", self.result(rep, "link 2")["detail"])
        self.assertEqual(pc.run_check(ROOT, p)[0], [])

    def test_bio_at_the_limit_passes_and_one_over_fails(self):
        self.assertEqual(self.result(pc.evaluate(self.write(profile(bio="b" * 150))), "bio")["result"], "PASS")
        p = self.write(profile(bio="b" * 151))
        rep = pc.evaluate(p)
        self.assertEqual(self.result(rep, "bio")["result"], "FAIL")
        self.assertEqual(self.result(rep, "bio")["detail"], "151 of 150 characters")
        self.assertEqual(self.run_main(p)[0], 1)
        problems, _ = pc.run_check(ROOT, p)
        self.assertEqual(problems, ["bio: 151 of 150 characters"])

    def test_bio_counts_line_breaks_and_wide_characters(self):
        rep = pc.evaluate(self.write(profile(bio="\U0001F600" * 75 + "\n")))
        self.assertEqual(self.result(rep, "bio")["result"], "FAIL")
        self.assertEqual(self.result(rep, "bio")["detail"], "151 of 150 characters (76 code points)")

    def test_name_over_30_fails(self):
        self.assertEqual(self.result(pc.evaluate(self.write(profile(name="n" * 30))), "name")["result"], "PASS")
        self.assertEqual(self.result(pc.evaluate(self.write(profile(name="n" * 31))), "name")["result"], "FAIL")

    def test_username_characters(self):
        d = profile()
        d["username"]["value"] = "vers forms"
        self.assertEqual(self.result(pc.evaluate(self.write(d)), "username")["result"], "FAIL")
        d["username"]["value"] = "vers.forms\n"
        rep = pc.evaluate(self.write(d))
        self.assertEqual(self.result(rep, "username")["result"], "FAIL")
        self.assertFalse(rep["ok"])

    def test_too_many_links_fails(self):
        links = [{"url": f"https://example.org/{i}", "label": None} for i in range(6)]
        p = self.write(profile(links=links))
        rep = pc.evaluate(p)
        self.assertEqual(self.result(rep, "links")["result"], "FAIL")
        self.assertEqual(self.result(rep, "links")["detail"], "6 of 5 links")
        self.assertEqual(self.run_main(p)[0], 1)

    def test_malformed_urls_fail(self):
        for bad in ("versforms.pages.dev/links/", "ftp://example.org/x", "https://", "https://exa mple.org",
                    " https://example.org", "https://localhost/x", "https://[example.org", "https://example.org]",
                    "https://example.org:abc"):
            p = self.write(profile(links=[{"url": bad, "label": None}]))
            rep = pc.evaluate(p)
            self.assertEqual(self.result(rep, "link 1")["result"], "FAIL", bad)
            self.assertEqual(self.run_main(p)[0], 1, bad)
            self.assertTrue(pc.run_check(ROOT, p)[0], bad)

    def test_nothing_is_written_back(self):
        p = self.write(profile(bio="b" * 151))
        before = p.read_bytes()
        self.run_main(p)
        self.assertEqual(p.read_bytes(), before)
        self.assertEqual(sorted(x.name for x in self.dir.iterdir()), ["profile.json"])


class Guard(Base):
    def test_a_local_path_is_refused(self):
        # built in pieces so this test file never carries a local path itself
        local = "/" + "Users" + "/tester/notes/x.txt"
        p = self.write(profile(links=[{"url": INDEX, "label": local}]))
        rep = pc.evaluate(p)
        self.assertFalse(rep["ok"])
        fails = [r["detail"] for r in rep["checks"] if r["check"] == "guard"]
        self.assertTrue(any("local-path" in f for f in fails), fails)
        self.assertFalse(any("tester" in f for f in fails), "findings never quote the text")
        self.assertEqual(self.run_main(p)[0], 1)

    def test_a_private_field_is_refused(self):
        import public_guard
        key = sorted(public_guard.PRIVATE_KEYS)[0]
        text = json.dumps(profile(), indent=2).replace('"is_template"', f'"{key}": null,\n  "is_template"', 1)
        p = self.write(text)
        with self.assertRaises(pc.ProfileError):
            pc.evaluate(p)  # an unknown field is not the schema
        problems, _ = pc.run_check(ROOT, p)
        self.assertEqual(len(problems), 1)

    def test_an_email_address_is_refused(self):
        rep = pc.evaluate(self.write(profile(bio="write to someone" + "@" + "mail.test.org")))
        self.assertTrue(any(r["check"] == "guard" and "personal-name" in r["detail"] for r in rep["checks"]))

    def test_json_escaped_prohibited_values_are_refused(self):
        win_path = "C:\\" + "Users" + "\\tester\\notes.txt"
        rep = pc.evaluate(self.write(profile(bio=win_path)))
        self.assertFalse(rep["ok"])
        self.assertTrue(any(r["check"] == "guard" and "local-path" in r["detail"] for r in rep["checks"]))

        raw = json.dumps(profile(bio="PLACEHOLDER"), ensure_ascii=False, indent=2).replace(
            '"PLACEHOLDER"', '"write to someone\\u0040mail.test.org"'
        )
        rep2 = pc.evaluate(self.write(raw))
        self.assertFalse(rep2["ok"])
        self.assertTrue(any(r["check"] == "guard" and "personal-name" in r["detail"] for r in rep2["checks"]))


class Unreadable(Base):
    def test_bad_json_and_schema_exit_2(self):
        self.assertEqual(self.run_main(self.write("{not json"))[0], 2)
        self.assertEqual(self.run_main(self.write({"schema": "other"}))[0], 2)
        d = profile()
        d["bio"]["value"] = 5
        self.assertEqual(self.run_main(self.write(d))[0], 2)


class Repository(unittest.TestCase):
    def test_limits_name_their_kind(self):
        for f, lim in pc.LIMITS.items():
            self.assertIn(lim["source"], ("primary", "secondary"), f)
        doc = (ROOT / "docs" / "profile.md").read_text(encoding="utf-8")
        for f in ("Links", "Bio", "Name", "Username"):
            self.assertIn(f"| {f} |", doc)


if __name__ == "__main__":
    unittest.main()
