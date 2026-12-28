"""Tests for crew.py: every command, plus each sweep detector (flags it should, and must-not-flag cases)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CREW = ROOT / "skills" / "crew-manager" / "scripts" / "crew.py"
GOOD_BRIEF = ROOT / "examples" / "briefs" / "good-brief.md"
BAD_BRIEF = ROOT / "examples" / "briefs" / "bad-brief.md"


class CrewCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.clock = "2026-12-26T22:00:00-05:00"

    def tearDown(self):
        self._tmp.cleanup()

    def at(self, hhmm, day=26):
        self.clock = f"2026-12-{day:02d}T{hhmm}:00-05:00"

    def crew(self, *args, expect=None, stdin=None):
        env = dict(os.environ, CREW_NOW=self.clock, CREW_DIR=str(self.dir / ".crew"))
        kw = {"input": stdin} if stdin is not None else {"stdin": subprocess.DEVNULL}
        p = subprocess.run([sys.executable, str(CREW), *map(str, args)], capture_output=True, text=True, env=env, **kw)
        if expect is not None:
            self.assertEqual(p.returncode, expect, f"crew {args}\nstdout={p.stdout}\nstderr={p.stderr}")
        return p.returncode, p.stdout, p.stderr

    def ok(self, *args, **kw):
        return self.crew(*args, expect=0, **kw)[1]

    def init(self):
        self.ok("init")

    def add(self, title, assignee="dana", **kw):
        args = ["add", "--title", title, "--assignee", assignee]
        for k, v in kw.items():
            args += ["--" + k.replace("_", "-"), v]
        out = self.ok(*args)
        return out.split()[0]

    def sweep(self, *extra):
        return self.ok("sweep", *extra)

    def ledger(self):
        return json.loads((self.dir / ".crew" / "ledger.json").read_text())

    def events(self):
        return [json.loads(l) for l in (self.dir / ".crew" / "events.jsonl").read_text().splitlines()]


class TestInitAndBasics(CrewCase):
    def test_no_ledger_exit_4_and_no_side_effect(self):
        rc, _, err = self.crew("status")
        self.assertEqual(rc, 4)
        self.assertIn("init", err)
        self.assertFalse((self.dir / ".crew").exists())

    def test_init_creates_files(self):
        self.init()
        for f in ("ledger.json", "events.jsonl", "config.json"):
            self.assertTrue((self.dir / ".crew" / f).exists(), f)

    def test_init_twice_keeps_tasks_force_resets(self):
        self.init()
        self.add("A")
        self.ok("init")
        self.assertEqual(len(self.ledger()["tasks"]), 1)
        self.ok("init", "--force")
        self.assertEqual(len(self.ledger()["tasks"]), 0)

    def test_force_backs_up_events_before_reset(self):
        self.init()
        self.add("A")
        before = (self.dir / ".crew" / "events.jsonl").read_text()
        self.assertIn("add", before)
        out = self.ok("init", "--force")
        baks = sorted((self.dir / ".crew").glob("events.jsonl.bak-*"))
        self.assertEqual(len(baks), 1)
        self.assertEqual(baks[0].read_text(), before)
        self.assertIn(str(baks[0]), out)
        self.assertEqual(len(self.ledger()["tasks"]), 0)
        # second reset in the same second must not overwrite the first backup
        self.ok("init", "--force")
        self.assertEqual(len(list((self.dir / ".crew").glob("events.jsonl.bak-*"))), 2)
        self.assertEqual(baks[0].read_text(), before)

    def test_help_every_command(self):
        for cmd in ("init", "add", "start", "note", "handoff", "escalate", "answer", "wait", "resume", "done",
                    "fail", "status", "sweep", "children", "show", "spend"):
            rc, out, _ = self.crew(cmd, "--help")
            self.assertEqual(rc, 0, cmd)
            self.assertIn("usage", out.lower())
        self.assertEqual(self.crew("--help")[0], 0)

    def test_bad_id(self):
        self.init()
        self.assertEqual(self.crew("start", "banana")[0], 2)
        self.assertEqual(self.crew("start", "T99")[0], 2)

    def test_id_forms(self):
        self.init()
        self.add("A")
        for form in ("T1", "t1", "1", "T-1"):
            self.ok("show", form)


class TestAdd(CrewCase):
    def test_add_basic_fields(self):
        self.init()
        self.ok("add", "--title", "Build x", "--spec", "do it", "--assignee", "sam", "--priority", "high", "--deadline", "+2h")
        t = self.ledger()["tasks"]["T1"]
        self.assertEqual((t["title"], t["spec"], t["assignee"], t["priority"], t["status"]), ("Build x", "do it", "sam", "high", "open"))
        self.assertTrue(t["deadline"].startswith("2026-12-27T00:00:00"))

    def test_ids_increment(self):
        self.init()
        self.assertEqual(self.add("A"), "T1")
        self.assertEqual(self.add("B totally different"), "T2")

    def test_parent_must_exist(self):
        self.init()
        self.assertEqual(self.crew("add", "--title", "x", "--parent", "T9")[0], 2)

    def test_spec_file_and_stdin(self):
        self.init()
        f = self.dir / "spec.md"
        f.write_text("from file")
        self.ok("add", "--title", "A", "--spec-file", f)
        self.ok("add", "--title", "B unlike", "--spec-file", "-", stdin="from stdin")
        self.assertEqual(self.ledger()["tasks"]["T1"]["spec"], "from file")
        self.assertEqual(self.ledger()["tasks"]["T2"]["spec"], "from stdin")

    def test_duplicate_warning_on_add(self):
        self.init()
        self.add("Fix login redirect")
        out = self.ok("add", "--title", "Fix the login redirect bug")
        self.assertIn("duplicate of T1", out)

    def test_bad_deadline(self):
        self.init()
        self.assertEqual(self.crew("add", "--title", "x", "--deadline", "someday")[0], 2)

    def test_gate_refuses_bad_brief(self):
        self.init()
        rc, _, err = self.crew("add", "--title", "Build x", "--spec-file", BAD_BRIEF, "--gate")
        self.assertEqual(rc, 3)
        self.assertIn("brief gate FAILED", err)
        self.assertEqual(len(self.ledger()["tasks"]), 0)

    def test_gate_accepts_good_brief(self):
        self.init()
        self.ok("add", "--title", "Build x", "--spec-file", GOOD_BRIEF, "--gate")
        self.assertEqual(len(self.ledger()["tasks"]), 1)


class TestLifecycle(CrewCase):
    def test_start_note_events(self):
        self.init()
        self.add("A")
        self.ok("start", "T1")
        self.ok("note", "T1", "working", "--evidence", "commit abc1234 pushed")
        t = self.ledger()["tasks"]["T1"]
        self.assertEqual(t["status"], "in_progress")
        self.assertEqual(len(t["evidence"]), 1)
        self.assertEqual([e["type"] for e in self.events()][-2:], ["start", "note"])

    def test_start_refused_when_escalated_or_done(self):
        self.init()
        self.add("A")
        self.ok("escalate", "T1", "--question", "which one?")
        self.assertEqual(self.crew("start", "T1")[0], 2)

    def test_handoff_reassigns_and_lists_siblings(self):
        self.init()
        self.add("Epic")
        self.add("Build export", "dana", parent="T1")
        self.add("Write docs", "sam", parent="T1")
        out = self.ok("handoff", "T2", "--to", "pat", "--note", "exact files: x.py")
        self.assertIn("parent T1 has 1 other child", out)
        self.assertIn("T3", out)
        self.assertEqual(self.ledger()["tasks"]["T2"]["assignee"], "pat")

    def test_handoff_warns_on_duplicate_sibling(self):
        self.init()
        self.add("Epic")
        self.add("Summarize competitor pricing", "dana", parent="T1")
        self.add("Summarize competitor pricing page", "pat", parent="T1")
        out = self.ok("handoff", "T3", "--to", "sam")
        self.assertIn("looks like the same work", out)

    def test_handoff_gate(self):
        self.init()
        self.add("Build x")
        self.assertEqual(self.crew("handoff", "T1", "--to", "sam", "--gate")[0], 3)
        self.ok("handoff", "T1", "--to", "sam", "--gate", "--spec-file", GOOD_BRIEF)
        self.assertEqual(self.ledger()["tasks"]["T1"]["assignee"], "sam")

    def test_escalate_answer_roundtrip(self):
        self.init()
        self.add("A")
        self.ok("start", "T1")
        self.ok("escalate", "T1", "--question", "3 or 5 retries?")
        self.assertEqual(self.ledger()["tasks"]["T1"]["status"], "escalated")
        self.ok("answer", "T1", "--decision", "5")
        t = self.ledger()["tasks"]["T1"]
        self.assertEqual(t["status"], "in_progress")
        self.assertEqual(t["escalation"]["decision"], "5")

    def test_answer_unstarted_goes_back_to_open(self):
        self.init()
        self.add("A")
        self.ok("escalate", "T1", "--question", "q?")
        self.ok("answer", "T1", "--decision", "yes")
        self.assertEqual(self.ledger()["tasks"]["T1"]["status"], "open")

    def test_answer_non_escalated_refused(self):
        self.init()
        self.add("A")
        self.assertEqual(self.crew("answer", "T1", "--decision", "x")[0], 2)

    def test_wait_and_resume(self):
        self.init()
        self.add("A")
        self.ok("wait", "T1", "--on", "owner", "--reason", "sign in", "--deadline", "+1d")
        self.assertEqual(self.ledger()["tasks"]["T1"]["status"], "waiting_human")
        self.assertEqual(self.crew("start", "T1")[0], 2)
        self.ok("resume", "T1")
        self.assertEqual(self.ledger()["tasks"]["T1"]["status"], "open")
        self.assertEqual(self.crew("resume", "T1")[0], 2)

    def test_fail(self):
        self.init()
        self.add("A")
        self.ok("fail", "T1", "--reason", "lapsed: no answer")
        t = self.ledger()["tasks"]["T1"]
        self.assertEqual((t["status"], t["result"]["reason"]), ("failed", "lapsed: no answer"))
        self.assertEqual(self.crew("fail", "T1", "--reason", "again")[0], 2)

    def test_children_command(self):
        self.init()
        self.add("Epic")
        self.add("Kid one", parent="T1")
        self.add("Kid two unlike", parent="T1")
        out = self.ok("children", "T1")
        self.assertIn("2 child task", out)
        self.assertIn("Kid one", out)
        self.assertIn("0 child task", self.ok("children", "T2"))

    def test_show_with_events(self):
        self.init()
        self.add("A")
        self.ok("start", "T1")
        out = self.ok("show", "T1", "--events")
        self.assertIn('"title": "A"', out)
        self.assertIn("start", out)


class TestDone(CrewCase):
    def setUp(self):
        super().setUp()
        self.init()
        self.add("A")
        self.ok("start", "T1")

    def test_refused_without_evidence(self):
        rc, _, err = self.crew("done", "T1")
        self.assertEqual(rc, 2)
        self.assertIn("REFUSED", err)
        self.assertEqual(self.ledger()["tasks"]["T1"]["status"], "in_progress")

    def test_refused_claims(self):
        for claim in ("QA passed", "qa passed.", "done", "tests pass", "looks good", "LGTM", "verified", "all tests pass", "works", "short"):
            rc, _, err = self.crew("done", "T1", "--evidence", claim)
            self.assertEqual(rc, 2, claim)
            self.assertIn("REFUSED", err)
        self.assertEqual(self.ledger()["tasks"]["T1"]["status"], "in_progress")

    def test_refusal_is_logged(self):
        self.crew("done", "T1", "--evidence", "QA passed")
        self.assertIn("done_refused", [e["type"] for e in self.events()])

    def test_accepted_with_real_evidence(self):
        self.ok("done", "T1", "--evidence", "pytest -q: 14 passed")
        t = self.ledger()["tasks"]["T1"]
        self.assertEqual(t["status"], "done")
        self.assertEqual(t["result"]["evidence"], "pytest -q: 14 passed")

    def test_done_twice_refused(self):
        self.ok("done", "T1", "--evidence", "opened /pricing, 3 plans shown")
        self.assertEqual(self.crew("done", "T1", "--evidence", "opened /pricing, 3 plans shown")[0], 2)

    def test_open_children_block_done(self):
        self.add("Child", parent="T1")
        rc, _, err = self.crew("done", "T1", "--evidence", "pytest -q: 14 passed")
        self.assertEqual(rc, 2)
        self.assertIn("T2", err)
        self.ok("done", "T1", "--evidence", "pytest -q: 14 passed", "--allow-open-children")

    def test_finished_children_allow_done(self):
        self.add("Child", parent="T1")
        self.ok("fail", "T2", "--reason", "dropped")
        self.ok("done", "T1", "--evidence", "pytest -q: 14 passed")

    def test_edited_tests_need_lead_review(self):
        out = self.ok("done", "T1", "--evidence", "pytest -q: 14 passed", "--tests-edited", "--tests-edited-reason", "tests/test_a.py")
        self.assertIn("NOT closed", out)
        self.assertEqual(self.ledger()["tasks"]["T1"]["status"], "needs_review")
        self.assertIn("NEEDS-LEAD-REVIEW", self.ok("status"))
        self.assertIn("REVIEW", self.sweep())
        self.ok("done", "T1", "--evidence", "read the test diff, assertions unchanged", "--tests-edited", "--lead-approved", "--by", "lead")
        self.assertEqual(self.ledger()["tasks"]["T1"]["status"], "done")
        self.assertIn("nothing to act on", self.sweep())

    def test_needs_review_cannot_be_closed_by_repeating_done(self):
        # SDI-4: a second plain `done` must not slip past the test-review gate
        self.ok("done", "T1", "--evidence", "pytest -q: 14 passed", "--tests-edited")
        rc, _, err = self.crew("done", "T1", "--evidence", "pytest -q: 14 passed")
        self.assertEqual(rc, 2)
        self.assertIn("REFUSED", err)
        self.assertEqual(self.ledger()["tasks"]["T1"]["status"], "needs_review")

    def test_handoff_escalate_wait_cannot_reopen_a_review_blocked_task(self):
        # SDI-4 (0.1.2 scan): needs_review -> handoff -> done must not skip the lead's review
        self.ok("done", "T1", "--evidence", "pytest -q: 14 passed", "--tests-edited")
        for cmd in (("handoff", "T1", "--to", "pat", "--note", "x"),
                    ("escalate", "T1", "--question", "can I close this?"),
                    ("wait", "T1", "--on", "owner", "--reason", "x")):
            rc, _, err = self.crew(*cmd)
            self.assertEqual(rc, 2, cmd)
            self.assertIn("waiting for the lead", err)
            self.assertEqual(self.ledger()["tasks"]["T1"]["status"], "needs_review", cmd)
        rc, _, _ = self.crew("done", "T1", "--evidence", "pytest -q: 14 passed")
        self.assertEqual(rc, 2)

    def test_review_record_survives_a_status_change(self):
        # even if a ledger file was edited so the task is open again, an unresolved review record blocks done
        self.ok("done", "T1", "--evidence", "pytest -q: 14 passed", "--tests-edited")
        path = self.dir / ".crew" / "ledger.json"
        data = json.loads(path.read_text())
        data["tasks"]["T1"]["status"] = "open"
        path.write_text(json.dumps(data))
        rc, _, err = self.crew("done", "T1", "--evidence", "pytest -q: 14 passed")
        self.assertEqual(rc, 2)
        self.assertIn("REFUSED", err)
        self.ok("done", "T1", "--evidence", "read the test diff", "--lead-approved", "--by", "lead")
        self.assertEqual(self.ledger()["tasks"]["T1"]["status"], "done")

    def test_worker_cannot_self_approve(self):
        self.ok("done", "T1", "--evidence", "pytest -q: 14 passed", "--tests-edited", "--by", "dana")
        rc, _, err = self.crew("done", "T1", "--evidence", "pytest -q: 14 passed", "--lead-approved", "--by", "dana")
        self.assertEqual(rc, 2)
        self.assertIn("for the lead", err)
        self.assertEqual(self.ledger()["tasks"]["T1"]["status"], "needs_review")

    def test_sweep_review_command_names_the_lead(self):
        self.ok("done", "T1", "--evidence", "pytest -q: 14 passed", "--tests-edited")
        self.assertIn("--lead-approved --by lead", self.sweep("--commands"))
        self.ok("done", "T1", "--evidence", "read the test diff", "--lead-approved", "--by", "lead")
        self.assertEqual(self.ledger()["tasks"]["T1"]["status"], "done")


class TestStatus(CrewCase):
    def test_status_lines_and_filters(self):
        self.init()
        self.add("Alpha", "dana", priority="low")
        self.add("Beta unlike", "sam", priority="urgent")
        self.ok("start", "T2")
        out = self.ok("status")
        lines = out.splitlines()
        self.assertIn("2 open", lines[0])
        self.assertIn("Beta unlike", lines[1])  # urgent first
        only = self.ok("status", "--assignee", "dana")
        self.assertIn("Alpha", only)
        self.assertNotIn("Beta", only)

    def test_done_not_listed(self):
        self.init()
        self.add("A")
        self.ok("start", "T1")
        self.ok("done", "T1", "--evidence", "pytest -q: 14 passed")
        self.assertIn("(no open tasks)", self.ok("status"))

    def test_status_json(self):
        self.init()
        self.add("A")
        data = json.loads(self.ok("status", "--json"))
        self.assertEqual(data[0]["id"], "T1")
        self.assertEqual(data[0]["flags"], [])


class TestSweepEscalation(CrewCase):
    def test_flagged_until_answered(self):
        self.init()
        self.add("A")
        self.ok("escalate", "T1", "--question", "3 or 5?")
        self.at("22:45")
        out = self.sweep()
        self.assertIn("ANSWER", out)
        self.assertIn("45m ago", out)
        self.assertIn("3 or 5?", out)
        self.ok("answer", "T1", "--decision", "5")
        self.assertIn("nothing to act on", self.sweep())


class TestSweepStale(CrewCase):
    def test_in_progress_idle_is_stale(self):
        self.init()
        self.add("A")
        self.ok("start", "T1")
        self.at("02:30", 27)
        out = self.sweep()
        self.assertIn("STALE", out)
        self.assertIn("4h30m", out)

    def test_recent_activity_not_stale(self):
        self.init()
        self.add("A")
        self.ok("start", "T1")
        self.at("23:00")
        self.assertIn("nothing to act on", self.sweep())

    def test_note_resets_staleness(self):
        self.init()
        self.add("A")
        self.ok("start", "T1")
        self.at("02:00", 27)
        self.ok("note", "T1", "progress", "--evidence", "commit abc1234 pushed")
        self.at("03:00", 27)
        self.assertNotIn("STALE", self.sweep())

    def test_unstarted_open_task_not_stale(self):
        self.init()
        self.add("A")
        self.at("08:00", 27)
        self.assertNotIn("STALE", self.sweep())

    def test_waiting_task_never_stale(self):
        self.init()
        self.add("A")
        self.ok("wait", "T1", "--on", "owner", "--reason", "sign in", "--deadline", "2026-12-31")
        self.at("08:00", 28)
        self.assertNotIn("STALE", self.sweep())

    def test_stale_threshold_configurable(self):
        self.init()
        cfg = self.dir / ".crew" / "config.json"
        c = json.loads(cfg.read_text())
        c["stale_minutes"] = 30
        cfg.write_text(json.dumps(c))
        self.add("A")
        self.ok("start", "T1")
        self.at("22:45")
        self.assertIn("STALE", self.sweep())


class TestSweepLoops(CrewCase):
    def setUp(self):
        super().setUp()
        self.init()
        self.add("Fix redirect", "sam")

    def test_three_sessions_no_evidence_is_loop(self):
        for hhmm in ("22:10", "22:40", "23:10"):
            self.at(hhmm)
            self.ok("start", "T1")
        out = self.sweep()
        self.assertIn("LOOP", out)
        self.assertIn("3 sessions/notes", out)
        self.assertIn("LOOPING", self.ok("status"))

    def test_mix_of_starts_and_notes_counts(self):
        self.ok("start", "T1")
        self.ok("note", "T1", "retrying")
        self.ok("note", "T1", "still failing")
        self.assertIn("LOOP", self.sweep())

    def test_two_sessions_not_loop(self):
        self.ok("start", "T1")
        self.ok("start", "T1")
        self.assertNotIn("LOOP", self.sweep())

    def test_evidence_resets_count(self):
        self.ok("start", "T1")
        self.ok("note", "T1", "x")
        self.ok("note", "T1", "found it", "--evidence", "commit abc1234 pushed")
        self.ok("start", "T1")
        self.ok("note", "T1", "y")
        self.assertNotIn("LOOP", self.sweep())

    def test_lead_notes_do_not_count(self):
        self.ok("start", "T1")
        for _ in range(5):
            self.ok("note", "T1", "status?", "--by", "lead")
        self.assertNotIn("LOOP", self.sweep())

    def test_handoff_resets_count(self):
        for _ in range(3):
            self.ok("start", "T1")
        self.assertIn("LOOP", self.sweep())
        self.ok("handoff", "T1", "--to", "pat", "--note", "exact files: a.py, fix: line 12")
        self.assertNotIn("LOOP", self.sweep())

    def test_escalated_loop_is_answered_not_looped(self):
        for _ in range(3):
            self.ok("start", "T1")
        self.ok("escalate", "T1", "--question", "stuck, which db?")
        out = self.sweep()
        self.assertIn("ANSWER", out)
        self.assertNotIn("LOOP", out)

    def test_threshold_configurable(self):
        cfg = self.dir / ".crew" / "config.json"
        c = json.loads(cfg.read_text())
        c["loop_threshold"] = 2
        cfg.write_text(json.dumps(c))
        self.ok("start", "T1")
        self.ok("start", "T1")
        self.assertIn("LOOP", self.sweep())

    def test_done_task_never_flagged(self):
        for _ in range(3):
            self.ok("start", "T1")
        self.ok("done", "T1", "--evidence", "pytest -q: 14 passed")
        self.assertIn("nothing to act on", self.sweep())


class TestSweepDuplicates(CrewCase):
    def test_similar_titles_same_parent(self):
        self.init()
        self.add("Epic")
        self.add("Summarize competitor pricing", parent="T1")
        self.add("Summarize competitor pricing page", "pat", parent="T1")
        out = self.sweep()
        self.assertIn("DUPLICATE", out)
        self.assertIn("T3", out)
        self.assertIn("DUPLICATE-OF-T2", self.ok("status"))

    def test_typo_variant(self):
        self.init()
        self.add("Fix login redirect bug")
        self.add("Fix login redirct bug", "sam")
        self.assertIn("DUPLICATE", self.sweep())

    def test_different_parents_not_flagged(self):
        self.init()
        self.add("Epic one")
        self.add("Epic two unrelated")
        self.add("Summarize competitor pricing", parent="T1")
        self.add("Summarize competitor pricing", parent="T2")
        self.assertNotIn("DUPLICATE", self.sweep())

    def test_similar_but_different_work_not_flagged(self):
        self.init()
        self.add("Write tests for parser")
        self.add("Write docs for parser", "sam")
        self.add("Fix login redirect")
        self.add("Fix login redirect on mobile Safari", "pat")
        self.assertNotIn("DUPLICATE", self.sweep())

    def test_finished_duplicate_not_flagged(self):
        self.init()
        self.add("Fix login redirect bug")
        self.add("Fix the login redirect bug", "sam")
        self.ok("start", "T1")
        self.ok("done", "T1", "--evidence", "pytest -q: 14 passed")
        self.assertNotIn("DUPLICATE", self.sweep())


class TestSweepWaiting(CrewCase):
    def setUp(self):
        super().setUp()
        self.init()
        self.add("Connect shop", "rex")

    def test_future_deadline_is_quiet(self):
        self.ok("wait", "T1", "--on", "owner", "--reason", "sign in", "--deadline", "+2d")
        self.assertIn("nothing to act on", self.sweep())
        self.assertIn("WAITING-ON-HUMAN", self.ok("status"))

    def test_no_deadline_flagged(self):
        self.ok("wait", "T1", "--on", "owner", "--reason", "sign in")
        out = self.sweep()
        self.assertIn("HUMAN", out)
        self.assertIn("no deadline", out)

    def test_lapsed_flagged(self):
        self.ok("wait", "T1", "--on", "owner", "--reason", "sign in", "--deadline", "+1h")
        self.at("02:00", 27)
        out = self.sweep()
        self.assertIn("LAPSED", out.upper())
        self.assertIn("fail it plainly", out)

    def test_suggested_commands_are_shell_quoted(self):
        # worker-controlled text must not turn a suggested command into an injection
        evil_on = 'owner"; touch /tmp/pwned #'
        evil_reason = "$(touch /tmp/pwned) `id` it's"
        self.ok("wait", "T1", "--on", evil_on, "--reason", evil_reason)
        out = self.sweep("--commands")
        cmd = [l for l in out.splitlines() if "crew.py wait" in l][0].split("-> ", 1)[1]
        import shlex
        parts = shlex.split(cmd)  # one shell word each: nothing escapes the quotes
        self.assertEqual(parts[parts.index("--on") + 1], evil_on)
        self.assertEqual(parts[parts.index("--reason") + 1], evil_reason)
        self.assertEqual(parts[-2:], ["--deadline", "+2d"])

    def test_lapsed_command_is_shell_quoted(self):
        import shlex
        self.ok("wait", "T1", "--on", "bob; rm -rf ~", "--reason", "x", "--deadline", "+1h")
        self.at("02:00", 27)
        cmd = [l for l in self.sweep("--commands").splitlines() if "crew.py fail" in l][0].split("-> ", 1)[1]
        parts = shlex.split(cmd)
        self.assertEqual(parts[:3], ["crew.py", "fail", "T1"])
        self.assertEqual(len(parts), 5)  # crew.py fail T1 --reason <one word>
        self.assertIn("bob; rm -rf ~", parts[4])


class TestSweepOverdueAndProof(CrewCase):
    def test_overdue(self):
        self.init()
        self.add("A", deadline="+1h")
        self.ok("start", "T1")
        self.at("00:30", 27)
        self.ok("note", "T1", "still on it")
        self.assertIn("OVERDUE", self.sweep())

    def test_not_overdue_before_deadline(self):
        self.init()
        self.add("A", deadline="+5h")
        self.assertNotIn("OVERDUE", self.sweep())

    def test_unproven_claim_flagged_then_cleared(self):
        self.init()
        self.add("A")
        self.ok("start", "T1")
        self.crew("done", "T1", "--evidence", "QA passed", expect=2)
        self.assertIn("PROOF", self.sweep())
        self.at("22:30")
        self.ok("note", "T1", "ran the suite", "--evidence", "pytest -q: 14 passed")
        self.assertNotIn("PROOF", self.sweep())

    def test_refused_then_done_is_quiet(self):
        self.init()
        self.add("A")
        self.crew("done", "T1", "--evidence", "done", expect=2)
        self.ok("done", "T1", "--evidence", "opened /pricing, 3 plans shown")
        self.assertIn("nothing to act on", self.sweep())


class TestSweepOutput(CrewCase):
    def test_empty_ledger(self):
        self.init()
        self.assertIn("nothing to act on", self.sweep())

    def test_order_escalation_first(self):
        self.init()
        self.add("Dup thing here")
        self.add("Dup the thing here", "sam")
        self.add("Asker", "pat")
        self.ok("escalate", "T3", "--question", "which?")
        out = self.sweep()
        self.assertLess(out.index("ANSWER"), out.index("DUPLICATE"))

    def test_json_and_commands(self):
        self.init()
        self.add("A")
        self.ok("escalate", "T1", "--question", "which?")
        data = json.loads(self.sweep("--json"))
        self.assertEqual(data["actions"][0]["kind"], "escalation")
        self.assertIn("crew.py answer T1", self.sweep("--commands"))
        self.assertNotIn("crew.py answer", self.sweep())

    def test_exit_code_flag(self):
        self.init()
        self.assertEqual(self.crew("sweep", "--exit-code")[0], 0)
        self.add("A")
        self.ok("escalate", "T1", "--question", "which?")
        self.assertEqual(self.crew("sweep", "--exit-code")[0], 1)
        self.assertEqual(self.crew("sweep")[0], 0)


class TestSpend(CrewCase):
    def test_record_and_report(self):
        self.init()
        self.add("A", "sam")
        self.ok("spend", "sam", "2.50", "--task", "T1", "--model", "big")
        self.ok("spend", "pat", "0.25")
        out = self.ok("spend", "--report")
        self.assertIn("$2.75", out)
        self.assertLess(out.index("sam"), out.index("pat"))

    def test_report_today_vs_all(self):
        self.init()
        self.ok("spend", "sam", "1.00")
        self.at("10:00", 27)
        self.ok("spend", "sam", "2.00")
        self.assertIn("$2.00", self.ok("spend", "--report"))
        self.assertIn("$3.00", self.ok("spend", "--report", "--all"))

    def test_budget_exceeded_flagged_not_when_under(self):
        self.init()
        cfg = self.dir / ".crew" / "config.json"
        c = json.loads(cfg.read_text())
        c["budgets"] = {"sam": 5.0}
        cfg.write_text(json.dumps(c))
        self.ok("spend", "sam", "4.99")
        self.assertNotIn("SPEND", self.sweep())
        self.ok("spend", "sam", "0.02")
        self.assertIn("SPEND", self.sweep())
        self.assertIn("OVER", self.ok("spend", "--report"))

    def test_spend_usage_error(self):
        self.init()
        self.assertEqual(self.crew("spend")[0], 2)


class TestEventsAndDurability(CrewCase):
    def test_events_append_only(self):
        self.init()
        self.add("A")
        self.ok("start", "T1")
        first = (self.dir / ".crew" / "events.jsonl").read_text()
        self.ok("note", "T1", "x")
        second = (self.dir / ".crew" / "events.jsonl").read_text()
        self.assertTrue(second.startswith(first))
        self.assertGreater(len(second), len(first))

    def test_failed_command_does_not_change_ledger(self):
        self.init()
        self.add("A")
        before = (self.dir / ".crew" / "ledger.json").read_text()
        self.crew("done", "T1", "--evidence", "ok", expect=2)
        self.assertEqual(before, (self.dir / ".crew" / "ledger.json").read_text())


if __name__ == "__main__":
    unittest.main()


class TestNoPromo(CrewCase):
    def test_no_promo_line_in_skill_files_or_output(self):
        for f in list((ROOT / "skills").rglob("*")) + [ROOT / "README.md"]:
            if f.is_file() and f.suffix in (".md", ".py"):
                text = f.read_text(encoding="utf-8")
                self.assertNotIn("istep.dev/book", text, str(f))
                self.assertNotIn("Want iStep to set this up", text, str(f))
        self.init()
        self.assertNotIn("istep.dev/book", self.sweep())
        self.assertNotIn("istep.dev/book", self.ok("status"))

    def test_skill_md_has_no_zero_width_or_joiner_chars(self):
        for f in (ROOT / "skills").glob("*/SKILL.md"):
            for ch in f.read_text(encoding="utf-8"):
                self.assertNotIn(ch, "\u200b\u200c\u200d\u2060\ufeff", str(f))

    def test_skill_md_declares_scope(self):
        for f in (ROOT / "skills").glob("*/SKILL.md"):
            text = f.read_text(encoding="utf-8")
            self.assertIn("allowed-tools:", text, str(f))
            self.assertIn("## What this skill touches", text, str(f))
