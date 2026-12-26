"""tools/press_readiness.py: completeness of a press packet, never copy or contact (#43)."""
import copy
import hashlib
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import press_readiness as pr  # noqa: E402

SHA = "a" * 64


def slot():
    return {"text": "TEST AUTHOR TEXT", "author_source": "test:fixture", "decided_at": "2026-12-01",
            "ai_drafted": False, "max_chars": 0}


def target(**over):
    t = {"outlet": "Test Outlet", "beat": "test beat",
         "coverage_evidence": [{"url": "https://example.org/a", "checked": "2026-12-01"}],
         "route": {"url": "https://example.org/pitch", "checked": "2026-12-01"},
         "fee_status": "none", "coverage_form": "process story", "author_priority": "normal",
         "requirements": {"assets": [{"asset": "a.png", "use": "press"}], "copy": ["project_description"]}}
    t.update(over)
    return t


def complete():
    p = pr.template()
    p["is_template"] = False
    for name in pr.REQUIRED_COPY:
        p["author_copy"][name] = slot()
        p["author_copy"][name]["max_chars"] = pr.COPY_LIMITS[name]
    p["public_url"] = "https://example.org/"
    p["release_receipts"] = ["release/packets/test/receipt.json"]
    # keyword form: a quoted "credit" key with a value would be read as a personal-name credit by public_guard
    p["assets"] = [dict(path="a.png", sha256=SHA, approval="test:approval", credit="test-fixture-credit",
                        alt_text_author="test alt", permitted_uses=["press"])]
    p["targets"] = [target()]
    return p


class PressReadiness(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "release/facsimile").mkdir(parents=True)
        (self.root / "release/facsimile/posted.json").write_text(json.dumps({"posted": {"pg-1": "2026-11-30"}}))

    def tearDown(self):
        self.tmp.cleanup()

    def ev(self, packet, assets_root=None):
        return pr.evaluate(packet, assets_root, root=self.root)

    def test_template_is_committed_and_empty(self):
        committed = json.loads((ROOT / "release/press/press-packet.template.json").read_text())
        self.assertEqual(committed, pr.template())
        for s in committed["author_copy"].values():
            self.assertIsNone(s["text"])
            self.assertIsNone(s["author_source"])
            self.assertIsNone(s["decided_at"])
            self.assertIsNone(s["ai_drafted"])
            self.assertIsInstance(s["max_chars"], int)

    def test_empty_half_filled_and_complete_fixtures(self):
        fixtures = ROOT / "tests/fixtures/press_readiness"
        empty = json.loads((fixtures / "empty.json").read_text())
        half = json.loads((fixtures / "half-filled.json").read_text())
        full = json.loads((fixtures / "complete.json").read_text())
        self.assertIn("unfilled-template", self.ev(empty)["reasons"])
        half_result = self.ev(half)
        self.assertEqual(half_result["author_copy"]["project_description"], "present")
        self.assertEqual(half_result["author_copy"]["bio"], "missing")
        self.assertTrue(self.ev(full)["complete_for_author_review"])

    def test_limits_placeholders_required_keys_and_ai_flag(self):
        p = complete()
        p["author_copy"]["bio"]["text"] = "x" * (pr.COPY_LIMITS["bio"] + 1)
        p["author_copy"]["contact_route"]["ai_drafted"] = True
        p["targets"][0]["beat"] = "[AUTHOR_BEAT]"
        del p["public_url"]
        result = self.ev(p)
        self.assertIn("author-copy-too-long:bio:601>600", result["reasons"])
        self.assertIn("author-copy-ai-drafted-not-false:contact_route", result["reasons"])
        self.assertIn("placeholder:packet.targets[0].beat", result["reasons"])
        self.assertIn("required-key-missing:public_url", result["reasons"])
        self.assertEqual(len(result["problems"]), len(result["reasons"]))

    def test_lower_case_prose_is_not_a_placeholder(self):
        p = complete()
        p["author_copy"]["bio"]["text"] = "Escribo sobre todo de noche; placeholder, tbd y todo son palabras."
        p["targets"][0]["outlet"] = "Todo Noticias"
        result = self.ev(p)
        self.assertFalse([r for r in result["reasons"] if r.startswith("placeholder:")])
        p["targets"][0]["beat"] = "TODO"
        self.assertIn("placeholder:packet.targets[0].beat", self.ev(p)["reasons"])

    def test_template_is_incomplete_and_fills_nothing(self):
        t = pr.template()
        r = self.ev(t)
        self.assertFalse(r["complete_for_author_review"])
        for name in pr.REQUIRED_COPY:
            self.assertIn(f"author-copy-missing:{name}", r["reasons"])
        self.assertIn("unfilled-template", r["reasons"])
        self.assertIn("no-targets", r["reasons"])
        self.assertIn("no-cleared-assets", r["reasons"])
        self.assertEqual(t, pr.template())  # evaluation never writes into the packet
        self.assertFalse(r["may_contact"])

    def test_complete_packet_passes_and_still_may_not_contact(self):
        r = self.ev(complete())
        self.assertTrue(r["complete_for_author_review"], r["reasons"])
        self.assertEqual(r["eligible_targets"], [{"outlet": "Test Outlet"}])
        self.assertFalse(r["may_contact"])
        self.assertEqual(r["facsimiles_posted"], 1)

    def test_posted_count_is_not_a_gate(self):
        (self.root / "release/facsimile/posted.json").write_text(json.dumps({"posted": {}}))
        r = self.ev(complete())
        self.assertTrue(r["complete_for_author_review"])
        self.assertEqual(r["facsimiles_posted"], 0)

    def test_copy_without_source_is_unsourced(self):
        p = complete()
        p["author_copy"]["bio"]["author_source"] = None
        r = self.ev(p)
        self.assertEqual(r["author_copy"]["bio"], "unsourced")
        self.assertIn("author-copy-unsourced:bio", r["reasons"])

    def test_optional_copy_missing_does_not_block(self):
        r = self.ev(complete())
        self.assertEqual(r["author_copy"]["press_note"], "missing")
        self.assertTrue(r["complete_for_author_review"])

    def test_target_criteria_hold(self):
        cases = {
            "coverage-evidence": target(coverage_evidence=[{"url": "http://example.org", "checked": "2026-12-01"}]),
            "official-route": target(route={"url": "https://example.org"}),
            "fee-required": target(fee_status="required"),
            "fee-unknown": target(fee_status="unknown"),
            "author-priority": target(author_priority=None),
            "author-hold": target(author_priority="hold"),
            "coverage-form": target(coverage_form=""),
        }
        for reason, t in cases.items():
            p = complete()
            p["targets"] = [t]
            r = self.ev(p)
            self.assertIn(reason, r["held_targets"][0]["held"], reason)
            self.assertIn("no-eligible-targets", r["reasons"])

    def test_rights_fit_needs_recorded_requirements_matched_to_cleared_assets(self):
        # Review finding on #348: an outlet asking for more than the assets permit was still eligible.
        cases = {
            "requirements": [target(requirements=None), target(requirements={"assets": [], "copy": []}),
                             target(requirements={"assets": [{"asset": "a.png"}]}),
                             target(requirements={"copy": ["not_a_slot"]})],
            "asset-use-not-permitted:a.png:full-scan": [
                target(requirements={"assets": [{"asset": "a.png", "use": "full-scan"}]})],
            "asset-not-in-packet:b.png": [target(requirements={"assets": [{"asset": "b.png", "use": "press"}]})],
            "copy-not-ready:press_note": [target(requirements={"copy": ["press_note"]})],
        }
        for reason, ts in cases.items():
            for t in ts:
                p = complete()
                p["targets"] = [t]
                r = self.ev(p)
                self.assertFalse(r["complete_for_author_review"], reason)
                self.assertIn(reason, r["held_targets"][0]["held"], reason)
        p = complete()
        p["author_copy"]["press_note"] = slot()
        p["author_copy"]["press_note"]["max_chars"] = pr.COPY_LIMITS["press_note"]
        p["targets"] = [target(requirements={"assets": [{"asset": "a.png", "use": "press"}], "copy": ["press_note"]})]
        self.assertEqual(self.ev(p)["eligible_targets"], [{"outlet": "Test Outlet"}])

    def test_duplicate_asset_paths_are_a_packet_problem(self):
        # Review finding on #475: with two records for one path, rights fit depended on their order.
        press = complete()["assets"][0]
        web = dict(press, permitted_uses=["web"])
        results = []
        for order in ([press, web], [web, press]):
            p = complete()
            p["assets"] = [dict(a) for a in order]
            r = self.ev(p)
            self.assertIn("asset-duplicate-path:a.png", r["reasons"])
            self.assertFalse(r["complete_for_author_review"])
            self.assertEqual(r["eligible_targets"], [])
            self.assertIn("asset-ambiguous:a.png", r["held_targets"][0]["held"])
            results.append((r["reasons"], r["eligible_targets"], r["held_targets"]))
        self.assertEqual(results[0], results[1], "the result does not depend on record order")

    def test_unparseable_urls_are_invalid_not_a_crash(self):
        # Review finding on #348: urlparse raises ValueError on an unmatched bracket.
        p = complete()
        p["public_url"] = "https://[example.org"
        p["targets"] = [target(coverage_evidence=[{"url": "https://[example.org/a", "checked": "2026-12-01"}],
                               route={"url": "https://[example.org/pitch", "checked": "2026-12-01"})]
        r = self.ev(p)
        self.assertIn("no-stable-public-url", r["reasons"])
        self.assertIn("coverage-evidence", r["held_targets"][0]["held"])
        self.assertIn("official-route", r["held_targets"][0]["held"])
        with tempfile.TemporaryDirectory() as tmp:
            f, out = Path(tmp) / "packet.json", Path(tmp) / "result.json"
            f.write_text(json.dumps(p))
            self.assertEqual(pr.main(["--packet", str(f), "--json", str(out)]), 3)
            self.assertIn("no-stable-public-url", json.loads(out.read_text())["reasons"])

    def test_one_eligible_target_is_enough(self):
        p = complete()
        p["targets"].append(target(outlet="Other", fee_status="required"))
        r = self.ev(p)
        self.assertTrue(r["complete_for_author_review"])
        self.assertEqual(len(r["held_targets"]), 1)

    def test_public_url_and_receipt_required(self):
        p = complete()
        p["public_url"] = "http://example.org"
        p["release_receipts"] = []
        r = self.ev(p)
        self.assertIn("no-stable-public-url", r["reasons"])
        self.assertIn("no-cleared-release-receipt", r["reasons"])

    def test_every_asset_problem_has_an_action(self):
        source = Path(pr.__file__).read_text()
        emitted = set(re.findall(r'problems\.append\("([^"]+)"\)', source))
        emitted |= set(re.findall(r'"(approval|credit|alt_text_author)"', source.split("def check_assets")[1]))
        self.assertEqual(emitted, set(pr.ASSET_ACTIONS))
        line = pr.problem_line("asset-sha256-mismatch:a:b.png")
        self.assertEqual(line, "asset a:b.png: " + pr.ASSET_ACTIONS["sha256-mismatch"])

    def test_asset_fields_and_hash(self):
        p = complete()
        bad = copy.deepcopy(p["assets"][0])
        bad.update(sha256="xyz", alt_text_author=None, permitted_uses=[])
        p["assets"] = [bad]
        r = self.ev(p)
        for f in ("sha256", "alt_text_author", "permitted_uses"):
            self.assertIn(f"asset-{f}:a.png", r["reasons"])
        with tempfile.TemporaryDirectory() as d:
            data = b"test bytes"
            Path(d, "a.png").write_bytes(data)
            good = complete()
            good["assets"][0]["sha256"] = hashlib.sha256(data).hexdigest()
            r = self.ev(good, Path(d))
            self.assertTrue(r["assets"][0]["hash_verified"])
            self.assertTrue(r["complete_for_author_review"])
            r = self.ev(complete(), Path(d))
            self.assertIn("asset-sha256-mismatch:a.png", r["reasons"])
            escape = complete()
            escape["assets"][0]["path"] = "../outside.png"
            self.assertIn("asset-file-not-found:../outside.png", self.ev(escape, Path(d))["reasons"])

    def test_wrong_schema(self):
        self.assertIn("unsupported-packet", self.ev({"schema": "other"})["reasons"])
        self.assertIn("unsupported-packet", self.ev([])["reasons"])

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, "p.json")
            path.write_text(json.dumps(pr.template()))
            out = Path(d, "r.json")
            self.assertEqual(pr.main(["--packet", str(path), "--json", str(out)]), 3)
            self.assertFalse(json.loads(out.read_text())["may_contact"])
            stdout = StringIO()
            with redirect_stdout(stdout):
                self.assertEqual(pr.main(["--packet", str(path), "--json"]), 3)
            result = json.loads(stdout.getvalue())
            self.assertEqual(result["schema"], pr.RESULT_SCHEMA)
            self.assertIn("problems", result)
            self.assertEqual(pr.main(["--packet", str(Path(d, "missing.json"))]), 2)

    def test_packet_is_git_ignored(self):
        self.assertIn("/release/press/press-packet.json", (ROOT / ".gitignore").read_text())


if __name__ == "__main__":
    unittest.main()
