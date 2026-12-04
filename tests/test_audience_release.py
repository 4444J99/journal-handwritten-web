"""tools/audience_release.py: a weekly record is eligible only when bound to the exact cleared output."""
import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
import audience_release  # noqa: E402
import release_contract as rc  # noqa: E402
import release_fixtures as rf  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "audience_release"


def make():
    sources = [{"pieceId": "p-test", "versionId": "v-test", "sourceFingerprint": rc.digest({"source": 1})}]
    component = {"kind": "media", "id": "test-media", **sources[0], "revisionDigest": rc.digest({"media": 1}),
                 "fixture": False, "path": "media.png", "sha256": rc.digest({"bytes": 1})}
    context = rf.context(sources, [component])
    record = {"schema": "versforms.audience-week.v1", "is_template": False,
              "release": {"piece_id": "p-test", "version_ids": ["v-test"],
                          "manifest_digest": context["manifest"]["manifestDigest"]},
              "media": {"assets": [{"path": "media.png", "sha256": component["sha256"]}]}}
    return record, context


class Evaluate(unittest.TestCase):
    def test_bound_record_is_eligible_and_never_authorises_execution(self):
        record, context = make()
        r = audience_release.evaluate(record, context)
        self.assertTrue(r["eligible"], r)
        self.assertEqual(r["reasons"], [])
        self.assertIs(r["may_publish"], False)
        self.assertIs(r["may_schedule_external_actions"], False)

    def test_template_record_is_refused(self):
        record, context = make()
        record["is_template"] = True
        self.assertIn("unfilled-weekly-template", audience_release.evaluate(record, context)["reasons"])

    def test_fixture_template_is_refused(self):
        _, context = make()
        record = json.loads((FIXTURES / "record-template.json").read_text())
        r = audience_release.evaluate(record, context)
        self.assertFalse(r["eligible"])
        self.assertIn("unfilled-weekly-template", r["reasons"])
        self.assertIn("weekly-record-not-bound-to-output", r["reasons"])

    def test_unsupported_schema_is_refused(self):
        _, context = make()
        record = json.loads((FIXTURES / "record-unsupported.json").read_text())
        r = audience_release.evaluate(record, context)
        self.assertFalse(r["eligible"])
        self.assertIn("unsupported-weekly-record", r["reasons"])

    def test_non_dict_record_is_refused(self):
        _, context = make()
        self.assertIn("unsupported-weekly-record", audience_release.evaluate(["x"], context)["reasons"])

    def test_record_bound_to_another_manifest_is_refused(self):
        record, context = make()
        record["release"]["manifest_digest"] = rc.digest({"other": 1})
        self.assertIn("weekly-record-not-bound-to-output", audience_release.evaluate(record, context)["reasons"])

    def test_changed_source_selection_is_refused(self):
        record, context = make()
        record["release"]["version_ids"] = ["v-test", "v-extra"]
        self.assertIn("weekly-source-selection-changed", audience_release.evaluate(record, context)["reasons"])
        record["release"]["version_ids"] = []
        self.assertIn("weekly-source-selection-changed", audience_release.evaluate(record, context)["reasons"])

    def test_media_outside_the_cleared_output_is_refused(self):
        record, context = make()
        record["media"]["assets"][0]["sha256"] = rc.digest({"changed": 1})
        self.assertIn("weekly-media-outside-cleared-output", audience_release.evaluate(record, context)["reasons"])
        record["media"]["assets"] = ["not-a-dict"]
        self.assertIn("weekly-media-outside-cleared-output", audience_release.evaluate(record, context)["reasons"])

    def test_missing_clearance_is_refused(self):
        record, context = make()
        context["clearance"] = None
        r = audience_release.evaluate(record, context)
        self.assertFalse(r["eligible"])
        self.assertIn("missing-author-clearance", r["reasons"])

    def test_no_context_is_refused(self):
        record, _ = make()
        self.assertFalse(audience_release.evaluate(record, None)["eligible"])

    def test_reasons_are_unique(self):
        record, context = make()
        record["media"]["assets"] = [{"path": "x", "sha256": "y"}, {"path": "z", "sha256": "w"}]
        reasons = audience_release.evaluate(record, context)["reasons"]
        self.assertEqual(len(reasons), len(set(reasons)))


class Cli(unittest.TestCase):
    def run_cli(self, record, context):
        with tempfile.TemporaryDirectory() as d:
            rp, cp = Path(d, "record.json"), Path(d, "context.json")
            rp.write_text(json.dumps(record))
            cp.write_text(json.dumps(context))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = audience_release.main(["--record", str(rp), "--context", str(cp)])
        return code, json.loads(out.getvalue())

    def test_eligible_exits_zero(self):
        record, context = make()
        code, result = self.run_cli(record, context)
        self.assertEqual(code, 0)
        self.assertTrue(result["eligible"])

    def test_ineligible_exits_three(self):
        record, context = make()
        record["is_template"] = True
        code, result = self.run_cli(record, context)
        self.assertEqual(code, 3)
        self.assertFalse(result["eligible"])

    def test_unreadable_input_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "bad.json").write_text("{not json")
            Path(d, "ok.json").write_text("{}")
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
                audience_release.main(["--record", str(Path(d, "bad.json")), "--context", str(Path(d, "ok.json"))])
            self.assertEqual(cm.exception.code, 2)
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
                audience_release.main(["--record", str(Path(d, "missing.json")), "--context", str(Path(d, "ok.json"))])
            self.assertEqual(cm.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
