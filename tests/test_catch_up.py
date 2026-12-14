"""tools/catch_up.py: the plan after a posting gap (journal-handwritten-web #759).

The scenarios run on a synthetic notebook order with a stand-in for the page classifier, so each outcome is
exact: no gap, a short gap, a long gap, a held package, an empty queue, an exhausted runway, a set of three
not finished, a year boundary, a leap day, and the time zone of the default day. The command-line tests run the
tool on the repository's real Studio export with temporary copies of the posting record, and check what it must
never do: change posted.json or release/public.json. No poem text appears in a fixture or a check.
"""
import datetime as dt
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import catch_up  # noqa: E402

DB = ROOT / "exports" / "studio-db-delta-2026-11-14"
POSTED = ROOT / "release" / "facsimile" / "posted.json"
PUBLIC = ROOT / "release" / "public.json"
TOOL = ROOT / "tools" / "catch_up.py"
TODAY = "2026-12-08"


def order_of(n):
    return [f"p{i:02d}" for i in range(1, n + 1)]


def vf(pid):
    return "vf-" + pid[1:].zfill(4)


def blocked(pid, kind="held", reason="flagged page, held until the author rules on it"):
    return {"page": pid, "id": vf(pid), "kind": kind, "reason": reason}


def classifier(states=None, calls=None):
    """classify(page) with the states of `states` ({page: ("blocked", blocker) | "posted"}), else ready."""
    states = states or {}

    def classify(pid):
        if calls is not None:
            calls.append(pid)
        s = states.get(pid, "ready")
        if s == "ready":
            return "ready", None
        if s == "posted":
            return "posted", None
        return s

    return classify


def make(n=30, posted=None, today=TODAY, states=None, per_day=2, days=7, threshold=3, calls=None, order=None):
    doc = {"posted": posted if posted is not None else {"p00": "2026-11-30"}}
    order = order if order is not None else ["p00"] + order_of(n)
    return catch_up.plan(order=order, vf=vf, classify=classifier(dict(states or {}, p00="posted"), calls),
                         doc=doc, today=today, threshold=threshold, per_day=per_day, days=days,
                         db="EXPORT_DIR", out_root="POSTS")


class Gap(unittest.TestCase):
    def test_no_gap_posted_today_takes_a_place(self):
        p = make(posted={"p00": TODAY})
        g = p["gap"]
        self.assertEqual((g["state"], g["days_since_last_post"], g["missed"]["count"], g["posted_today"]),
                         ("OK", 0, 0, 1))
        self.assertEqual([s["day"] for s in p["ready"]][:3], [TODAY, "2026-12-09", "2026-12-09"])
        self.assertEqual(p["runway"]["places"], 13)

    def test_no_gap_two_posted_today_start_tomorrow(self):
        p = make(posted={"p00": TODAY, "p01": TODAY}, states={"p01": "posted"})
        self.assertEqual(p["ready"][0]["day"], "2026-12-09")
        self.assertEqual(p["runway"]["places"], 12)

    def test_no_gap_posted_yesterday(self):
        g = make(posted={"p00": "2026-12-07"})["gap"]
        self.assertEqual((g["state"], g["days_since_last_post"], g["missed"]["count"]), ("OK", 1, 0))
        self.assertEqual(g["missed"], {"count": 0, "first": None, "last": None})

    def test_short_gap_is_within_the_threshold_but_missed_days_are_named(self):
        g = make(posted={"p00": "2026-12-05"})["gap"]
        self.assertEqual((g["state"], g["days_since_last_post"]), ("OK", 3))
        self.assertEqual(g["missed"], {"count": 2, "first": "2026-12-06", "last": "2026-12-07"})

    def test_long_gap(self):
        g = make()["gap"]
        self.assertEqual((g["state"], g["last_post"], g["days_since_last_post"]), ("GAP", "2026-11-30", 8))
        self.assertEqual(g["missed"], {"count": 7, "first": "2026-12-01", "last": "2026-12-07"})

    def test_threshold_zero_makes_any_day_a_gap(self):
        self.assertEqual(make(posted={"p00": "2026-12-07"}, threshold=0)["gap"]["state"], "GAP")

    def test_nothing_recorded(self):
        p = make(posted={}, order=order_of(30))
        g = p["gap"]
        self.assertEqual((g["state"], g["last_post"], g["days_since_last_post"]), ("GAP", None, None))
        self.assertEqual(g["missed"], {"count": None, "first": None, "last": None})
        self.assertEqual(len(p["ready"]), 14)
        self.assertIn("none recorded", "\n".join(catch_up.render(p)))

    def test_newest_post_later_than_today_is_refused(self):
        with self.assertRaises(catch_up.Unsound):
            make(posted={"p00": "2026-12-09"})

    def test_a_withdrawn_page_does_not_close_the_gap(self):
        doc = {"posted": {"p00": "2026-11-30"},
               "changes": [{"op": "withdrawn", "page": "p00", "date": "2026-12-02", "reason": None,
                            "recorded": "2026-12-02"}]}
        g = catch_up.gap_summary(doc, ["p00"], dt.date(2026, 12, 8), 3)
        self.assertEqual(g["last_post"], "2026-11-30")

    def test_a_repost_counts_as_a_post(self):
        doc = {"posted": {"p00": "2026-11-30"},
               "changes": [{"op": "withdrawn", "page": "p00", "date": "2026-12-01", "reason": None,
                            "recorded": "2026-12-01"},
                           {"op": "reposted", "page": "p00", "date": "2026-12-06", "recorded": "2026-12-06"}]}
        g = catch_up.gap_summary(doc, ["p00"], dt.date(2026, 12, 8), 3)
        self.assertEqual((g["last_post"], g["state"]), ("2026-12-06", "OK"))

    def test_unsound_records_are_refused(self):
        for doc in ({"posted": {"zz": "2026-11-30"}}, {"posted": {"p00": "2026-02-30"}},
                    {"posted": {"p00": "not a day"}}, {"posted": []}, {"posted": {"p00": None}},
                    {"posted": {"p00": "2026-11-30"}, "changes": "x"},
                    {"posted": {"p00": "2026-11-30"}, "changes": [{"op": "withdrawn"}]}):
            with self.assertRaises(catch_up.Unsound, msg=doc):
                catch_up.gap_summary(doc, ["p00"], dt.date(2026, 12, 8), 3)


class Window(unittest.TestCase):
    def test_seven_days_two_a_day_in_notebook_order(self):
        p = make()
        self.assertEqual(len(p["ready"]), 14)
        self.assertEqual([s["page"] for s in p["ready"]], order_of(14))
        self.assertEqual(p["ready"][0]["day"], TODAY)
        self.assertEqual(p["ready"][-1]["day"], "2026-12-14")
        self.assertEqual([s["slot"] for s in p["ready"][:4]], [1, 2, 1, 2])
        self.assertEqual(p["runway"], {"places": 14, "filled": 14, "open": 0, "exhausted": False})

    def test_pace_one_and_three(self):
        self.assertEqual(len(make(per_day=1)["ready"]), 7)
        self.assertEqual(len(make(per_day=3)["ready"]), 21)

    def test_days_option(self):
        self.assertEqual(len(make(days=3)["ready"]), 6)
        with self.assertRaises(catch_up.Unsound):
            make(days=0)
        with self.assertRaises(catch_up.Unsound):
            make(days=catch_up.MAX_DAYS + 1)

    def test_bad_pace_and_day_are_refused(self):
        for kw in ({"per_day": 0}, {"per_day": 4}, {"today": "2026-13-01"}, {"today": "2026-2-3"}):
            with self.assertRaises(catch_up.Unsound, msg=kw):
                make(**kw)

    def test_only_enough_pages_are_classified(self):
        calls = []
        make(n=200, calls=calls)
        self.assertEqual(len(calls), 1 + 14)   # the posted page, then one per place

    def test_year_boundary(self):
        p = make(today="2026-12-30", posted={"p00": "2026-12-20"})
        self.assertEqual(sorted({s["day"] for s in p["ready"]}),
                         ["2026-12-30", "2026-12-31", "2027-01-01", "2027-01-02", "2027-01-03", "2027-01-04",
                          "2027-01-05"])
        self.assertEqual(p["gap"]["missed"], {"count": 9, "first": "2026-12-21", "last": "2026-12-29"})

    def test_gap_across_a_year_boundary(self):
        g = make(today="2027-01-02", posted={"p00": "2026-12-30"})["gap"]
        self.assertEqual((g["days_since_last_post"], g["missed"]),
                         (3, {"count": 2, "first": "2026-12-31", "last": "2027-01-01"}))

    def test_leap_day(self):
        days = {s["day"] for s in make(today="2028-02-27", posted={"p00": "2028-02-20"})["ready"]}
        self.assertIn("2028-02-29", days)
        days = {s["day"] for s in make(today="2027-02-27", posted={"p00": "2027-02-20"})["ready"]}
        self.assertNotIn("2027-02-29", days)
        self.assertIn("2027-03-01", days)

    def test_commands_name_the_package(self):
        s = make()["ready"][0]
        self.assertEqual(s["build"], "python3 tools/facsimile_post.py page p01 --date 2026-12-08 --db EXPORT_DIR "
                                     "--out POSTS/2026-12-08/vf-0001")
        self.assertEqual(s["record"], "python3 tools/facsimile_post.py posted --page p01 --date 2026-12-08 "
                                      "--out-root POSTS")

    def test_record_command_names_a_custom_out_root(self):
        p = catch_up.plan(order=["p00"] + order_of(3), vf=vf, classify=classifier({"p00": "posted"}),
                          doc={"posted": {"p00": "2026-11-30"}}, today=TODAY, threshold=3, per_day=2, days=2,
                          db="EXPORT_DIR", out_root="my posts/x")
        s = p["ready"][0]
        argv = shlex.split(s["record"])
        self.assertEqual(argv[argv.index("--out-root") + 1], "my posts/x")
        self.assertEqual(shlex.split(s["build"])[-1], f"my posts/x/{s['day']}/{s['id']}")


class Held(unittest.TestCase):
    def test_a_held_package_is_listed_and_skipped(self):
        p = make(states={"p03": ("blocked", blocked("p03"))})
        self.assertEqual([h["page"] for h in p["held"]], ["p03"])
        self.assertEqual(p["held"][0]["kind"], "held")
        self.assertNotIn("p03", [s["page"] for s in p["ready"]])
        self.assertEqual([s["page"] for s in p["ready"]][:3], ["p01", "p02", "p04"])
        self.assertEqual(len(p["ready"]), 14)

    def test_gate_and_limit_reasons_are_kept(self):
        p = make(states={"p01": ("blocked", blocked("p01", "gate", "lighter gate failed: caption: x")),
                         "p02": ("blocked", blocked("p02", "limits", "platform limits failed: y"))})
        self.assertEqual([(h["page"], h["kind"]) for h in p["held"]], [("p01", "gate"), ("p02", "limits")])
        self.assertEqual(p["held"][0]["reason"], "lighter gate failed: caption: x")

    def test_a_copied_passage_is_named_by_kind_only(self):
        reason = "copied passage, held until the author clears it (SOURCE NAME (a note))"
        p = make(states={"p01": ("blocked", blocked("p01", "held", reason))})
        self.assertEqual(p["held"][0]["reason"], "copied passage, held until the author clears it")
        self.assertNotIn("SOURCE", json.dumps(p))

    def test_held_pages_after_the_window_are_not_listed(self):
        p = make(n=40, states={"p30": ("blocked", blocked("p30"))})
        self.assertEqual(p["held"], [])

    def test_withdrawn_pages_are_passed_over(self):
        s = {"p01": ("withdrawn", None)}
        p = catch_up.plan(order=order_of(20), vf=vf, classify=lambda pid: s.get(pid, ("ready", None)),
                          doc={"posted": {}}, today=TODAY, threshold=3, per_day=2, days=7,
                          db="E", out_root="P")
        self.assertEqual(p["held"], [])
        self.assertEqual(p["ready"][0]["page"], "p02")


class Runway(unittest.TestCase):
    def test_empty_queue(self):
        p = make(order=[], posted={})
        self.assertEqual((p["ready"], p["held"]), ([], []))
        self.assertEqual(p["runway"], {"places": 14, "filled": 0, "open": 14, "exhausted": True})
        self.assertIn("EXHAUSTED: 14 of 14", "\n".join(catch_up.render(p)))

    def test_every_page_already_posted(self):
        order = order_of(5)
        p = catch_up.plan(order=order, vf=vf, classify=lambda pid: ("posted", None),
                          doc={"posted": {k: "2026-11-30" for k in order}}, today=TODAY, threshold=3,
                          per_day=2, days=7, db="E", out_root="P")
        self.assertEqual(p["ready"], [])
        self.assertTrue(p["runway"]["exhausted"])

    def test_exhausted_runway_fills_what_it_can(self):
        p = make(n=5)
        self.assertEqual(len(p["ready"]), 5)
        self.assertEqual(p["ready"][-1]["day"], "2026-12-10")
        self.assertEqual(p["runway"], {"places": 14, "filled": 5, "open": 9, "exhausted": True})

    def test_exactly_enough_is_not_exhausted(self):
        self.assertFalse(make(n=14)["runway"]["exhausted"])
        self.assertTrue(make(n=13)["runway"]["exhausted"])

    def test_everything_held(self):
        p = make(n=3, states={f"p0{i}": ("blocked", blocked(f"p0{i}")) for i in (1, 2, 3)})
        self.assertEqual((len(p["ready"]), len(p["held"])), (0, 3))

    def test_a_set_of_three_not_finished_is_held(self):
        p = make(n=7, per_day=3)
        self.assertEqual(len(p["ready"]), 6)
        self.assertEqual([(h["page"], h["kind"], h["reason"]) for h in p["held"]],
                         [("p07", "set", "set not finished: 1 of 3 ready")])
        self.assertEqual({s["day"] for s in p["ready"]}, {TODAY, "2026-12-09"})
        self.assertEqual(p["runway"]["filled"], 6)

    def test_a_set_of_three_complete_is_not_held(self):
        p = make(n=6, per_day=3)
        self.assertEqual((len(p["ready"]), p["held"]), (6, []))

    def test_a_set_of_three_two_ready_are_both_held(self):
        p = make(n=2, per_day=3)
        self.assertEqual(p["ready"], [])
        self.assertEqual([h["reason"] for h in p["held"]], ["set not finished: 2 of 3 ready"] * 2)

    def test_a_started_set_with_one_place_filled_is_held(self):
        p = make(n=1, per_day=3, posted={"p00": TODAY}, states={})
        self.assertEqual(p["ready"], [])
        self.assertEqual([(h["page"], h["kind"]) for h in p["held"]], [("p01", "set")])

    def test_pace_two_has_no_sets(self):
        self.assertEqual(make(n=7, per_day=2)["held"], [])

    def test_a_set_of_three_continues_a_day_already_started(self):
        p = make(n=2, per_day=3, posted={"p00": TODAY}, states={})
        self.assertEqual(len(p["ready"]), 2)      # today's two remaining places are filled
        self.assertEqual(p["held"], [])


class Retire(unittest.TestCase):
    """A ready page that already has a live package gets retire commands before its build (#768)."""

    def test_old_package_is_retired_before_the_build(self):
        live = {"p01": [{"from": "2026-11-20/vf-0001", "to": "_superseded/2026-12-08/2026-11-20/vf-0001"}]}
        doc = {"posted": {"p00": "2026-11-30"}}
        p = catch_up.plan(order=["p00"] + order_of(4), vf=vf, classify=classifier({"p00": "posted"}), doc=doc,
                          today=TODAY, threshold=3, per_day=2, days=2, db="EXPORT_DIR", out_root="my posts",
                          live=live)
        first, second = p["ready"][0], p["ready"][1]
        self.assertEqual([shlex.split(c)[0] for c in first["retire"]], ["mkdir", "mv"])
        self.assertEqual(shlex.split(first["retire"][1])[1:],
                         ["my posts/2026-11-20/vf-0001", "my posts/_superseded/2026-12-08/2026-11-20/vf-0001"])
        self.assertEqual(second["retire"], [])
        text = "\n".join(catch_up.render(p))
        self.assertLess(text.index("retire  mv"), text.index("build   python3"))

    def test_package_in_the_planned_folder_is_rebuilt_in_place(self):
        live = {"p01": [{"from": f"{TODAY}/vf-0001", "to": f"_superseded/{TODAY}/{TODAY}/vf-0001"}]}
        p = catch_up.plan(order=["p00"] + order_of(2), vf=vf, classify=classifier({"p00": "posted"}),
                          doc={"posted": {"p00": "2026-11-30"}}, today=TODAY, threshold=3, per_day=2, days=1,
                          db="E", out_root="POSTS", live=live)
        self.assertEqual(p["ready"][0]["retire"], [])

    def test_live_packages_reads_the_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for day, pid, marked in (("2026-11-20", "p01", False), ("2026-11-21", "p02", True),
                                     ("2026-11-22", "p03", False)):
                d = root / day / vf(pid)
                d.mkdir(parents=True)
                (d / "manifest.json").write_text(json.dumps({"tool": "facsimile-post/5", "page": pid, "date": day}))
                if marked:
                    (d / "POSTED").write_text(day)
            (root / "_superseded" / TODAY / "2026-11-20" / "vf-0001").mkdir(parents=True)
            found = catch_up.live_packages(root, TODAY, {"p03": "2026-11-23"})
            self.assertEqual(found, {"p01": [{"from": "2026-11-20/vf-0001",
                                              "to": f"_superseded/{TODAY}/2026-11-20/vf-0001-2"}]})


class AsciiCommands(unittest.TestCase):
    def test_non_ascii_arguments_round_trip_in_ascii(self):
        for arg in ("export \xe9", "it's \\ \"q\" \u4e2d", "plain"):
            q = catch_up.quote_ascii(arg)
            self.assertTrue(q.isascii(), q)
            out = subprocess.run(["bash", "-c", f"printf %s {q}"], capture_output=True, check=True).stdout
            self.assertEqual(out, arg.encode("utf-8"))
            if shutil.which("zsh"):  # not installed on every runner
                out = subprocess.run(["zsh", "-c", f"printf %s {q}"], capture_output=True, check=True).stdout
                self.assertEqual(out, arg.encode("utf-8"))

    def test_ascii_render_keeps_the_commands_executable(self):
        p = catch_up.plan(order=["p00", "p01"], vf=vf, classify=classifier({"p00": "posted"}),
                          doc={"posted": {"p00": "2026-11-30"}}, today=TODAY, threshold=3, per_day=1, days=1,
                          db="export \xe9", out_root="posts \xfc")
        text = "\n".join(catch_up.render(p, ascii_only=True))
        self.assertTrue(text.isascii())
        line = next(ln for ln in text.splitlines() if ln.strip().startswith("build"))
        out = subprocess.run(["bash", "-c", "printf '%s\\n' " + line.split("python3 tools/facsimile_post.py page ", 1)[1]
                              .split("   ")[0]], capture_output=True, text=True, encoding="utf-8").stdout.split("\n")
        self.assertIn("export \xe9", out)
        self.assertIn(f"posts \xfc/{TODAY}/vf-0001", out)


class Determinism(unittest.TestCase):
    def test_same_inputs_same_output(self):
        a, b = make(n=9), make(n=9)
        self.assertEqual(a, b)
        self.assertEqual(catch_up.plan_text(a, True), catch_up.plan_text(b, True))
        self.assertEqual(catch_up.plan_text(a, False), catch_up.plan_text(b, False))

    def test_json_document(self):
        doc = json.loads(catch_up.plan_text(make(n=9), True))
        self.assertEqual(doc["schema"], catch_up.SCHEMA)
        self.assertEqual(set(doc), {"schema", "today", "per_day", "window_days", "gap", "ready", "held", "runway"})

    def test_text_names_every_section(self):
        text = "\n".join(catch_up.render(make(states={"p02": ("blocked", blocked("p02"))})))
        for head in ("catch-up plan 2026-12-08", "last post       2026-11-30", "days missed     7",
                     "posted today", "ready           14 of 14", "build   python3", "record  python3",
                     "held            1", "runway          ok"):
            self.assertIn(head, text)

    def test_commands_survive_quoted_and_non_ascii_names(self):
        db = "it's \"odd\" é dir/export"
        out = "posts ü/o'k"
        build = catch_up.build_command("p01", "vf-0001", TODAY, db, out)
        argv = shlex.split(build)
        self.assertEqual(argv[argv.index("--db") + 1], db)
        self.assertEqual(argv[argv.index("--out") + 1], f"{out}/{TODAY}/vf-0001")
        self.assertEqual(shlex.split(catch_up.record_command("a b'c", TODAY))[-3], "a b'c")


class TimeZone(unittest.TestCase):
    def at(self, text):
        return catch_up.today_ny(dt.datetime.fromisoformat(text))

    def test_new_york_date_not_utc_date(self):
        self.assertEqual(self.at("2027-01-01T03:00:00+00:00"), "2026-12-31")   # 22:00 in New York
        self.assertEqual(self.at("2027-01-01T05:00:00+00:00"), "2027-01-01")   # 00:00 in New York
        self.assertEqual(self.at("2026-12-31T23:30:00-05:00"), "2026-12-31")
        self.assertEqual(self.at("2027-01-01T00:30:00+09:00"), "2026-12-31")   # still the 31st in New York

    def test_daylight_saving_changes(self):
        self.assertEqual(self.at("2026-03-09T03:59:00+00:00"), "2026-03-08")   # 23:59 EDT
        self.assertEqual(self.at("2026-03-09T04:00:00+00:00"), "2026-03-09")
        self.assertEqual(self.at("2026-11-02T04:59:00+00:00"), "2026-11-01")   # 23:59 EDT; the clocks went back that day
        self.assertEqual(self.at("2026-11-02T05:00:00+00:00"), "2026-11-02")   # 00:00 EST

    def test_a_naive_time_is_refused(self):
        with self.assertRaises(ValueError):
            catch_up.today_ny(dt.datetime(2026, 12, 8, 12, 0))

    def test_default_is_a_real_date(self):
        self.assertIsNotNone(catch_up.release_list.iso_day(catch_up.today_ny()))


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class Command(unittest.TestCase):
    """The tool on the real export, with temporary copies of the posting record."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.posted = self.dir / "posted.json"
        self.posted.write_text(json.dumps({"posted": {"diary1": "2026-11-30"}, "packages": {}}), encoding="utf-8")
        self.posts = self.dir / "empty-posts"   # no POSTED marker of the operator's machine can reach a test
        self.posts.mkdir()
        self.before = (digest(POSTED), digest(PUBLIC))

    def run_tool(self, *args, posted=None, env=None, script=TOOL):
        cmd = [sys.executable, str(script), "--today", TODAY, "--db", str(DB)]
        if script == TOOL:
            cmd += ["--posted", str(posted or self.posted), "--out-root", str(self.posts)]
        cmd += [str(a) for a in args]
        e = {**os.environ, "PYTHONIOENCODING": "utf-8", **(env or {})}
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT), env=e)

    def tearDown(self):
        self.assertEqual((digest(POSTED), digest(PUBLIC)), self.before, "the repository's records must not change")

    def test_plan_on_the_real_export(self):
        p = self.run_tool("--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        doc = json.loads(p.stdout)
        self.assertEqual(doc["gap"]["state"], "GAP")
        self.assertEqual(doc["gap"]["days_since_last_post"], 8)
        self.assertEqual(len(doc["ready"]), 14)
        self.assertEqual(doc["held"], [], "the standing ruling holds no flagged or copied-passage page")
        self.assertNotIn("diary1", [s["page"] for s in doc["ready"]], "a posted page is never slated again")

    def test_rerun_is_identical_text_and_json(self):
        for extra in ((), ("--json",)):
            a, b = self.run_tool(*extra), self.run_tool(*extra)
            self.assertEqual(a.returncode, 0, a.stderr)
            self.assertEqual(a.stdout, b.stdout)

    def test_threshold_file_is_read(self):
        thr = self.dir / "days.txt"
        thr.write_text("30\n", encoding="utf-8")
        doc = json.loads(self.run_tool("--json", "--threshold", thr).stdout)
        self.assertEqual((doc["gap"]["threshold_days"], doc["gap"]["state"]), (30, "OK"))

    def test_bad_threshold_is_refused(self):
        thr = self.dir / "days.txt"
        for text in ("soon\n", "-1\n", ""):
            thr.write_text(text, encoding="utf-8")
            self.assertEqual(self.run_tool("--threshold", thr).returncode, 64, text)
        self.assertEqual(self.run_tool("--threshold", self.dir / "none.txt").returncode, 64)

    def test_empty_record(self):
        self.posted.write_text(json.dumps({"posted": {}}), encoding="utf-8")
        p = self.run_tool()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("none recorded", p.stdout)
        self.assertIn("slot 1", p.stdout)

    def test_empty_queue_every_page_posted(self):
        order = json.loads((ROOT / "source" / "canonical.json").read_text())["order"]["pages"]
        self.posted.write_text(json.dumps({"posted": {pid: "2026-11-01" for pid in order}}), encoding="utf-8")
        p = self.run_tool("--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        doc = json.loads(p.stdout)
        self.assertEqual((doc["ready"], doc["held"]), ([], []))
        self.assertEqual(doc["runway"], {"places": 14, "filled": 0, "open": 14, "exhausted": True})

    def test_missing_posted_is_refused_not_guessed(self):
        p = self.run_tool(posted=self.dir / "gone.json")
        self.assertEqual(p.returncode, 64)
        self.assertIn("not found", p.stderr)
        self.assertNotIn("Traceback", p.stderr)
        self.assertEqual(p.stdout, "")

    def test_malformed_posted_is_refused(self):
        for raw in (b"{", b"[]", b"", b"\xff\xfe\x00", b'{"posted": {"diary1": "a", "diary1": "b"}}',
                    b'{"posted": NaN}', b'{"posted": {"diary1": "2026-02-30"}}', b'{"stray": 1}',
                    b'{"posted": {"no-such-page": "2026-11-30"}}'):
            self.posted.write_bytes(raw)
            p = self.run_tool()
            self.assertEqual(p.returncode, 64, (raw, p.stderr))
            self.assertNotIn("Traceback", p.stderr, raw)
            self.assertEqual(p.stdout, "", raw)

    def test_posted_as_a_directory_is_refused(self):
        p = self.run_tool(posted=self.dir)
        self.assertEqual(p.returncode, 64)
        self.assertNotIn("Traceback", p.stderr)

    def test_newest_post_after_today_is_refused(self):
        self.posted.write_text(json.dumps({"posted": {"diary1": "2026-12-09"}}), encoding="utf-8")
        p = self.run_tool()
        self.assertEqual(p.returncode, 64)
        self.assertIn("later than", p.stderr)

    def test_usage_errors_exit_64(self):
        base = [sys.executable, str(TOOL), "--posted", str(self.posted)]
        for args in (["--per-day", "2"], ["--db", str(DB), "--per-day", "4"], ["--db", str(DB), "--per-day", "0"],
                     ["--db", str(DB), "--days", "0"], ["--db", str(DB), "--today", "2026-13-01"],
                     ["--db", str(DB), "--today", "tomorrow"], ["--db", str(self.dir / "none")],
                     ["--db", str(DB), "--bogus"]):
            p = subprocess.run(base + args, capture_output=True, text=True, cwd=str(ROOT))
            self.assertEqual(p.returncode, 64, (args, p.stdout, p.stderr))

    def test_quoted_and_non_ascii_paths(self):
        odd = self.dir / "it's \"odd\" é 中 dir"
        odd.mkdir()
        db = odd / "export ü"
        db.symlink_to(DB, target_is_directory=True)
        posted = odd / "posted é.json"
        posted.write_bytes(self.posted.read_bytes())
        for env in ({}, {"PYTHONIOENCODING": "ascii"}):
            cmd = [sys.executable, str(TOOL), "--today", TODAY, "--db", str(db), "--posted", str(posted),
                   "--out-root", str(odd / "posts ü"), "--json"]
            p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT),
                               env={**os.environ, "PYTHONIOENCODING": "utf-8", **env})
            self.assertEqual(p.returncode, 0, p.stderr)
            doc = json.loads(p.stdout)
            argv = shlex.split(doc["ready"][0]["build"])
            self.assertEqual(argv[argv.index("--db") + 1], str(db))
            self.assertTrue(argv[argv.index("--out") + 1].startswith(str(odd / "posts ü")))
            text = subprocess.run(cmd[:-1], capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT),
                                  env=dict(os.environ, PYTHONIOENCODING="ascii"))
            self.assertEqual(text.returncode, 0, text.stderr)
            self.assertTrue(text.stdout.isascii())
            line = next(ln for ln in text.stdout.splitlines() if ln.strip().startswith("build"))
            cmdline = line.strip()[len("build"):].strip().split("   ")[0]
            got = subprocess.run(["bash", "-c", "printf '%s\\n' " + cmdline.split(" page ", 1)[1]],
                                 capture_output=True, text=True, encoding="utf-8").stdout.split("\n")
            self.assertIn(str(db), got)
        self.assertEqual(digest(posted), digest(self.posted))

    def test_no_output_path_to_overwrite(self):
        self.assertEqual(self.run_tool("--out-root", self.dir / "posts").returncode, 0)
        self.assertFalse((self.dir / "posts").exists(), "packages are built in a scratch folder only")

    def test_text_has_no_poem_text(self):
        canon = json.loads((ROOT / "source" / "canonical.json").read_text())
        lines = [str(ln.get("originalText", "")) for ln in canon["lines"]]
        long_lines = [t for t in lines if len(t) >= 20]
        self.assertTrue(long_lines)
        out = self.run_tool().stdout + self.run_tool("--json").stdout
        for t in long_lines:
            self.assertNotIn(t, out)

    def release_day(self, *args):
        """release_day.py --catch-up on the repository's own record (it has no --posted), dated today in
        New York, so that a record of any real post is never later than the day."""
        today = catch_up.today_ny()
        return subprocess.run([sys.executable, str(ROOT / "tools" / "release_day.py"), "--catch-up", "--today", today,
                               "--db", str(DB), "--out-root", str(self.posts), *map(str, args)],
                              capture_output=True, text=True, cwd=str(ROOT)), today

    def direct(self, today, *args):
        return subprocess.run([sys.executable, str(TOOL), "--today", today, "--db", str(DB), "--out-root",
                               str(self.posts), "--posted", str(POSTED), *map(str, args)],
                              capture_output=True, text=True, cwd=str(ROOT))

    def test_release_day_catch_up_matches(self):
        via, today = self.release_day()
        self.assertEqual(via.returncode, 0, via.stderr)
        self.assertEqual(via.stdout, self.direct(today).stdout)
        self.assertIn("--db " + str(DB), via.stdout)

    def test_release_day_catch_up_shows_the_default_posts_folder(self):
        p = subprocess.run([sys.executable, str(ROOT / "tools" / "release_day.py"), "--catch-up", "--today",
                            catch_up.today_ny(), "--db", str(DB)], capture_output=True, text=True, cwd=str(ROOT))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("--out release/posts/", p.stdout)

    def test_release_day_catch_up_json(self):
        out = self.dir / "plan.json"
        a, today = self.release_day("--json", out)
        self.assertEqual(a.returncode, 0, a.stderr)
        doc = json.loads(out.read_text())
        self.assertEqual((doc["schema"], doc["today"]), (catch_up.SCHEMA, today))
        b, _ = self.release_day("--json", "-")
        self.assertEqual(b.returncode, 0, b.stderr)
        self.assertEqual(json.loads(b.stdout), doc)
        self.assertEqual(b.stdout, self.direct(today, "--json").stdout)
        self.assertIn("catch-up plan", b.stderr)

    def test_release_day_catch_up_refuses_what_writes(self):
        rd = [sys.executable, str(ROOT / "tools" / "release_day.py"), "--catch-up", "--today", TODAY]
        for extra in (["--db", str(DB), "--write"], ["--db", str(DB), "--record"], ["--db", str(DB), "--preflight"],
                      [], ["--db", str(DB), "--json", str(POSTED)],
                      ["--db", str(DB), "--json", str(ROOT / "release" / "facsimile" / "posting-gap-days.txt")]):
            p = subprocess.run(rd + extra, capture_output=True, text=True, cwd=str(ROOT))
            self.assertEqual(p.returncode, 64, (extra, p.stderr))


if __name__ == "__main__":
    unittest.main()
