"""Witness model (JHW #268): schema, validation, chronology bounds, reader sidecar.

Every record here is a fixture invented for the test: no real witness, no private data.
The real register (source/witnesses.json) is only read, never written.
"""
import copy
import io
import json
import re
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import witnesses as W  # noqa: E402

CORPUS = {"pX": {"pX-a", "pX-b"}, "pY": {"pY-a"}}


def rec(id_, kind="photo", value="2015-03-14", precision="day", relation="shows", piece="pX",
        version=None, status="confirmed", source="metadata", device="Phone model", place=None):
    r = {
        "id": id_, "kind": kind,
        "captured": {"value": value, "precision": precision, "source": source},
        "device": device, "place": place,
        "link": {"pieceId": piece, "versionId": version, "relation": relation},
        "status": status,
    }
    if status in ("confirmed", "rejected"):
        r["decision"] = {"by": "author", "on": "2026-12-01"}
    return r


def register(*records):
    return {"format": W.FORMAT, "formatVersion": W.FORMAT_VERSION, "witnesses": list(records)}


class RecordValidation(unittest.TestCase):
    def ok(self, r, corpus=CORPUS):
        self.assertEqual(W.record_errors(r, corpus), [])

    def bad(self, r, fragment, corpus=CORPUS):
        errors = W.record_errors(r, corpus)
        self.assertTrue(any(fragment in e for e in errors), errors)

    def test_valid_kinds_and_precisions(self):
        for kind in W.KINDS:
            self.ok(rec("wit-a", kind=kind))
        self.ok(rec("wit-y", value="2015", precision="year"))
        self.ok(rec("wit-m", value="2015-02", precision="month"))
        self.ok(rec("wit-t", value="2015-02-03T10:20", precision="time"))
        self.ok(rec("wit-t2", value="2015-02-03T10:20:30-05:00", precision="time"))
        self.ok(rec("wit-u", value=None, precision="unknown", source=None))
        self.ok(rec("wit-v", version="pX-b"))
        self.ok(rec("wit-p", status="pending_review"))
        self.ok(rec("wit-c", place={"city": "Somewhere", "country": "Somecountry"}))

    def test_value_must_match_precision(self):
        self.bad(rec("wit-a", value="2015-03", precision="day"), "does not match")
        self.bad(rec("wit-a", value="2015-13", precision="month"), "does not match")
        self.bad(rec("wit-a", value="2015-02-30", precision="day"), "does not match")
        self.bad(rec("wit-a", value="2015", precision="unknown", source=None), "must be null")
        self.bad(rec("wit-a", source="guess"), "captured.source")

    def test_closed_shape(self):
        r = rec("wit-a")
        r["text"] = "x"
        self.bad(r, "unknown keys")
        r = rec("wit-a")
        r["captured"]["original_filename"] = "x"
        self.bad(r, "captured: unknown keys")
        r = rec("wit-a")
        r["link"]["folder"] = "x"
        self.bad(r, "link: unknown keys")
        self.bad(rec("wit-a", place={"city": "A", "street": "B"}), "city level at most")
        self.bad(rec("Wit_A"), "id must look like")

    def test_no_paths_addresses_or_coordinates(self):
        self.bad(rec("wit-a", device="/Users/someone/x"), "looks like a path")
        self.bad(rec("wit-a", device="C:\\x"), "looks like a path")
        self.bad(rec("wit-a", device="someone@example.org"), "looks like a path")
        self.bad(rec("wit-a", place={"city": "12 Some Street"}), "digits")
        self.bad(rec("wit-a", place={"region": "40.7, -74.0"}), "digits")
        self.bad(rec("wit-a", place={}), "place must be")

    def test_only_the_author_decides(self):
        r = rec("wit-a")
        del r["decision"]
        self.bad(r, "needs decision")
        r = rec("wit-a")
        r["decision"]["by"] = "tool"
        self.bad(r, "needs decision")
        r = rec("wit-a", status="pending_review")
        r["decision"] = {"by": "author", "on": "2026-12-01"}
        self.bad(r, "only the author decides")
        self.bad(rec("wit-a", status="auto"), "status must be")

    def test_required_keys_must_be_present(self):
        # a missing key is not the same as an explicit null (JHW #277 review)
        r = rec("wit-a", value=None, precision="unknown", source=None)
        del r["captured"]["value"]
        self.bad(r, "captured: missing keys: value")
        r = rec("wit-a")
        del r["link"]["versionId"]
        self.bad(r, "link: missing keys: versionId")
        for key in ("device", "place", "status", "captured", "link"):
            r = rec("wit-a")
            del r[key]
            self.bad(r, "missing keys: " + key)
        # a confirmed record with a missing key is refused before build or chronology can fail on it
        r = rec("wit-a", value=None, precision="unknown", source=None)
        del r["captured"]["value"]
        records, problems = W.validate_register(register(r), CORPUS)
        self.assertEqual(records, [])
        self.assertTrue(problems)

    def test_links_checked_against_corpus(self):
        self.bad(rec("wit-a", piece="pZ"), "is not a piece")
        self.bad(rec("wit-a", version="pY-a"), "is not a version of pX")
        self.ok(rec("wit-a", piece="pZ"), corpus=None)
        self.bad(rec("wit-a", relation="mentions"), "link.relation")

    def test_register(self):
        records, problems = W.validate_register(register(rec("wit-a"), rec("wit-a"), rec("bad")), CORPUS)
        self.assertEqual([r["id"] for r in records], ["wit-a"])
        self.assertTrue(any("duplicate id" in p for p in problems))
        self.assertTrue(any(p.startswith("bad:") for p in problems))
        self.assertEqual(W.validate_register({"witnesses": []})[0], [])
        self.assertTrue(W.validate_register({"witnesses": []})[1])


class Intervals(unittest.TestCase):
    def test_precision_spans(self):
        s, e = W.interval({"value": "2016-02", "precision": "month"})
        self.assertEqual((s.isoformat(), e.isoformat()), ("2016-02-01T00:00:00", "2016-02-29T23:59:59"))
        s, e = W.interval({"value": "2015", "precision": "year"})
        self.assertEqual((s.isoformat(), e.isoformat()), ("2015-01-01T00:00:00", "2015-12-31T23:59:59"))
        s, e = W.interval({"value": "2015-02-03T10:20:30+09:00", "precision": "time"})
        self.assertEqual(s, e)
        self.assertEqual(s.isoformat(), "2015-02-03T10:20:30")  # wall clock, offset not applied
        self.assertIsNone(W.interval({"value": None, "precision": "unknown"}))

    def test_order(self):
        rs = [rec("wit-u", value=None, precision="unknown", source=None),
              rec("wit-day", value="2015-03-14"),
              rec("wit-month", value="2015-03", precision="month"),
              rec("wit-note", kind="note", value="2015-03-14"),
              rec("wit-scan", kind="scan", value="2015-03-14"),
              rec("wit-early", value="2014", precision="year")]
        got = [r["id"] for r in sorted(rs, key=W.order_key)]
        self.assertEqual(got, ["wit-early", "wit-month", "wit-scan", "wit-day", "wit-note", "wit-u"])


class Chronology(unittest.TestCase):
    def test_no_witness_no_bounds(self):
        c = W.piece_chronology([], "pX", ["pX-a"])
        self.assertIsNone(c["earliest"]["date"])
        self.assertIsNone(c["latest"]["date"])
        self.assertEqual(c["earliest"]["evidence"], [])
        self.assertTrue(c["consistent"])
        self.assertIn("pX-a", c["versions"])

    def test_bounds_and_evidence(self):
        rs = [
            rec("wit-before", relation="predates", value="2014-11", precision="month"),
            rec("wit-before-2", relation="predates", value="2014-06-01"),
            rec("wit-show-1", value="2015-03", precision="month"),
            rec("wit-show-2", kind="note", value="2015-03-31T08:00", precision="time", version="pX-b"),
            rec("wit-show-3", value="2016"),
        ]
        rs[4]["captured"]["precision"] = "year"
        c = W.piece_chronology(rs, "pX")
        self.assertEqual(c["earliest"]["date"], "2014-11-01")
        self.assertEqual([e["id"] for e in c["earliest"]["evidence"]], ["wit-before"])
        self.assertEqual(c["latest"]["date"], "2015-03-31T08:00:00")
        self.assertEqual([e["id"] for e in c["latest"]["evidence"]], ["wit-show-2"])
        self.assertTrue(c["consistent"])
        self.assertEqual([w["id"] for w in c["witnesses"]],
                         ["wit-before-2", "wit-before", "wit-show-1", "wit-show-2", "wit-show-3"])
        # version pX-b: only witnesses of that version show it; piece-wide predates still bound it
        vb = c["versions"]["pX-b"]
        self.assertEqual(vb["latest"]["date"], "2015-03-31T08:00:00")
        self.assertEqual(vb["earliest"]["date"], "2014-11-01")

    def test_tied_bound_names_every_setter(self):
        rs = [rec("wit-a", value="2015-03-14"), rec("wit-b", kind="note", value="2015-03-14")]
        c = W.piece_chronology(rs, "pX")
        self.assertEqual(c["latest"]["date"], "2015-03-14")
        self.assertEqual(sorted(e["id"] for e in c["latest"]["evidence"]), ["wit-a", "wit-b"])

    def test_version_predates_does_not_bound_piece(self):
        rs = [rec("wit-v", relation="predates", value="2015-05-01", version="pX-b"),
              rec("wit-s", value="2015-01-01", version="pX-a")]
        c = W.piece_chronology(rs, "pX")
        self.assertIsNone(c["earliest"]["date"])
        self.assertEqual(c["latest"]["date"], "2015-01-01")
        self.assertEqual(c["versions"]["pX-b"]["earliest"]["date"], "2015-05-01")
        self.assertIsNone(c["versions"]["pX-b"]["latest"]["date"])
        self.assertIsNone(c["versions"]["pX-a"]["earliest"]["date"])

    def test_scan_never_bounds_two_clock_rule(self):
        rs = [rec("wit-scan", kind="scan", value="2015-09", precision="month"),
              rec("wit-scan-2", kind="scan", relation="predates", value="2010")]
        rs[1]["captured"]["precision"] = "year"
        c = W.piece_chronology(rs, "pX")
        self.assertIsNone(c["latest"]["date"])
        self.assertIsNone(c["earliest"]["date"])
        self.assertEqual([w["id"] for w in c["witnesses"]], ["wit-scan-2", "wit-scan"])
        self.assertFalse(any(w["bounds"] for w in c["witnesses"]))

    def test_only_confirmed_count(self):
        rs = [rec("wit-p", status="pending_review", value="2010-01-01"),
              rec("wit-r", status="rejected", value="2010-01-02"),
              rec("wit-c", value="2015-01-01")]
        c = W.piece_chronology(rs, "pX")
        self.assertEqual([w["id"] for w in c["witnesses"]], ["wit-c"])
        self.assertEqual(c["latest"]["date"], "2015-01-01")
        self.assertEqual(c["unconfirmed"], 1)

    def test_contradiction_is_reported(self):
        rs = [rec("wit-before", relation="predates", value="2016-01-01"),
              rec("wit-show", value="2015-01-01")]
        c = W.piece_chronology(rs, "pX")
        self.assertFalse(c["consistent"])

    def test_undated_witness_listed_not_bounding(self):
        rs = [rec("wit-u", value=None, precision="unknown", source=None)]
        c = W.piece_chronology(rs, "pX")
        self.assertEqual(c["witnesses"][0]["from"], None)
        self.assertFalse(c["witnesses"][0]["bounds"])
        self.assertIsNone(c["latest"]["date"])

    def test_inputs_never_changed(self):
        rs = [rec("wit-a"), rec("wit-p", status="pending_review"), rec("wit-b", relation="predates")]
        before = copy.deepcopy(rs)
        W.chronology(rs, CORPUS)
        W.build_sidecar(rs)
        self.assertEqual(rs, before)


class Sidecar(unittest.TestCase):
    def test_confirmed_only_public_fields_in_order(self):
        rs = [rec("wit-late", piece="pY", value="2016-01-01"),
              rec("wit-p", status="pending_review"),
              rec("wit-r", status="rejected"),
              rec("wit-2", value="2015-06-01", place={"city": "Somewhere"}),
              rec("wit-1", value="2015-01-01")]
        s = W.build_sidecar(rs)
        self.assertEqual(s["format"], W.SIDECAR_FORMAT)
        self.assertEqual([w["id"] for w in s["witnesses"]], ["wit-1", "wit-2", "wit-late"])
        for w in s["witnesses"]:
            self.assertEqual(set(w), {"id", "kind", "captured", "device", "place", "pieceId", "versionId", "relation"})
            self.assertEqual(set(w["captured"]), {"value", "precision"})
        self.assertNotIn("status", W.sidecar_text(s))
        self.assertNotIn("decision", W.sidecar_text(s))

    def test_check_detects_stale_sidecar(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        (tmp / "source").mkdir()
        (tmp / "site" / "data").mkdir(parents=True)
        (tmp / "site" / "data" / "j.json").write_text(json.dumps(
            {"pieces": [{"id": "pX", "V": [{"id": "pX-a"}, {"id": "pX-b"}]}]}))
        (tmp / "source" / "witnesses.json").write_text(json.dumps(register(rec("wit-a"))))
        self.assertTrue(any("missing" in p for p in W.check(tmp)))
        with redirect_stdout(io.StringIO()):
            self.assertEqual(W.main(["--root", str(tmp), "build"]), 1)
            self.assertEqual(W.main(["--root", str(tmp), "build", "--write"]), 0)
        self.assertEqual(W.check(tmp), [])
        side = json.loads((tmp / "site" / "data" / "witnesses.json").read_text())
        self.assertEqual([w["id"] for w in side["witnesses"]], ["wit-a"])
        (tmp / "source" / "witnesses.json").write_text(json.dumps(register(rec("wit-a"), rec("wit-b"))))
        self.assertTrue(any("out of step" in p for p in W.check(tmp)))
        (tmp / "source" / "witnesses.json").write_text(json.dumps(register(rec("wit-a", piece="pQ"))))
        self.assertTrue(any("is not a piece" in p for p in W.check(tmp)))

    def test_non_object_register_is_refused(self):
        # null and other non-object JSON must fail loudly, not pass as "nothing to check" (JHW #277 review)
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        (tmp / "source").mkdir()
        (tmp / "site" / "data").mkdir(parents=True)
        side = tmp / "site" / "data" / "witnesses.json"
        side.write_text("kept\n")
        for text in ("null", "[]", "3", '"x"'):
            (tmp / "source" / "witnesses.json").write_text(text)
            problems = W.check(tmp)
            self.assertTrue(any("not a witness register" in p for p in problems), (text, problems))
            with redirect_stdout(io.StringIO()):
                self.assertEqual(W.main(["--root", str(tmp), "build", "--write"]), 1)
                self.assertEqual(W.main(["--root", str(tmp), "validate", "--no-corpus"]), 1)
            self.assertEqual(side.read_text(), "kept\n", "the sidecar is not replaced")

    def test_repository_register_is_valid_and_in_step(self):
        self.assertEqual(W.check(ROOT), [])


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.file = self.tmp / "register.json"
        self.file.write_text(json.dumps(register(
            rec("wit-a", value="2015-03", precision="month"),
            rec("wit-b", relation="predates", value="2014-12-24"))))

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = W.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_validate_and_chronology(self):
        code, out, _ = self.run_cli("validate", "--file", str(self.file), "--no-corpus")
        self.assertEqual(code, 0, out)
        self.assertIn("2 valid (2 confirmed)", out)
        code, out, _ = self.run_cli("chronology", "--file", str(self.file), "--no-corpus", "--piece", "pX")
        self.assertEqual(code, 0)
        c = json.loads(out)[0]
        self.assertEqual((c["earliest"]["date"], c["latest"]["date"]), ("2014-12-24", "2015-03-31"))

    def test_invalid_register_refused(self):
        self.file.write_text(json.dumps(register(rec("wit-a", device="/private/x"))))
        code, out, _ = self.run_cli("validate", "--file", str(self.file), "--no-corpus")
        self.assertEqual(code, 1)
        code, _, err = self.run_cli("chronology", "--file", str(self.file), "--no-corpus")
        self.assertEqual(code, 1)
        self.assertIn("refused", err)

    def test_template_is_pending_and_never_confirmed(self):
        code, out, _ = self.run_cli("template", "--kind", "note", "--piece", "pX")
        t = json.loads(out)
        self.assertEqual(t["status"], "pending_review")
        self.assertNotIn("decision", t)
        # a template is a form to fill: it does not validate until the author completes the id
        self.assertTrue(any("id must" in e for e in W.record_errors(t)))


class Guards(unittest.TestCase):
    def test_no_code_sets_confirmation(self):
        for path in (ROOT / "tools" / "witnesses.py", ROOT / "site" / "witnesses-layer.mjs"):
            src = path.read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"""\[\s*["']status["']\s*\]\s*=[^=]""", src), path)
            self.assertIsNone(re.search(r"""\.status\s*=[^=]""", src), path)
            self.assertIsNone(re.search(r"""["']status["']\s*:\s*["']confirmed["']""", src), path)

    def test_schema_matches_tool(self):
        schema = json.loads((ROOT / "schemas" / "witness-record.schema.json").read_text())
        props = schema["properties"]
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(set(props), W.RECORD_KEYS)
        self.assertEqual(tuple(props["kind"]["enum"]), W.KINDS)
        self.assertEqual(tuple(props["status"]["enum"]), W.STATUSES)
        self.assertEqual(tuple(props["link"]["properties"]["relation"]["enum"]), W.RELATIONS)
        self.assertEqual(tuple(props["captured"]["properties"]["precision"]["enum"]), W.PRECISIONS)
        self.assertEqual(set(props["captured"]["properties"]), W.CAPTURED_KEYS)
        self.assertEqual(set(props["place"]["properties"]), W.PLACE_KEYS)
        self.assertEqual(set(props["link"]["properties"]), W.LINK_KEYS)
        self.assertEqual(props["id"]["pattern"], W.ID.pattern)

    def test_reader_wiring(self):
        html = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
        self.assertIn('fetch("data/witnesses.json"', html)
        self.assertIn('import("./witnesses-layer.mjs")', html)
        # the control exists hidden and appears only for a piece with a confirmed witness
        self.assertIn("witnessButton.hidden=true", html)
        self.assertIn('body.classList.toggle("haswit", has)', html)


if __name__ == "__main__":
    unittest.main()
