"""Tests for brief_check.py: every check has a passing and a failing case."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills" / "brief-check" / "scripts" / "brief_check.py"
COPY = ROOT / "skills" / "crew-manager" / "scripts" / "brief_check.py"
GOOD = ROOT / "examples" / "briefs" / "good-brief.md"
BAD = ROOT / "examples" / "briefs" / "bad-brief.md"

sys.path.insert(0, str(SCRIPT.parent))
import brief_check as bc  # noqa: E402

BASE = """Branch: fix/thing
Head: 7c1e9a4b2d
Done = pytest -q is green and output is pasted.
Tests may change: tests/new_thing.py only. Existing tests must not change.
"""


def names(res):
    return {f["check"] for f in res["failures"]}


def cli(*args, stdin=None):
    kw = {"input": stdin} if stdin is not None else {"stdin": subprocess.DEVNULL}
    p = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, **kw)
    return p.returncode, p.stdout, p.stderr


class BriefFixtures(unittest.TestCase):
    def test_good_passes(self):
        res = bc.check(GOOD.read_text())
        self.assertTrue(res["pass"], res["failures"])

    def test_bad_fails_on_everything_it_should(self):
        res = bc.check(BAD.read_text())
        self.assertFalse(res["pass"])
        self.assertEqual(names(res), {"branch", "head", "accept", "examples", "tests", "choices", "paths"})

    def test_copies_in_sync(self):
        self.assertEqual(SCRIPT.read_bytes(), COPY.read_bytes(), "crew-manager copy of brief_check.py drifted")

    def test_good_under_limit(self):
        self.assertLess(len(GOOD.read_bytes()), 7000)


class Size(unittest.TestCase):
    def test_too_big_fails(self):
        self.assertIn("size", names(bc.check(BASE + "x" * 8000)))

    def test_limit_configurable(self):
        self.assertTrue(bc.check(BASE + "x" * 8000, max_bytes=20000)["pass"])
        self.assertIn("size", names(bc.check(BASE, max_bytes=50)))

    def test_small_ok(self):
        self.assertTrue(bc.check(BASE)["pass"])


class BranchHead(unittest.TestCase):
    def test_missing_branch(self):
        self.assertIn("branch", names(bc.check(BASE.replace("Branch: fix/thing\n", ""))))

    def test_placeholder_branch(self):
        self.assertIn("branch", names(bc.check(BASE.replace("fix/thing", "TBD"))))

    def test_markdown_bold_branch_ok(self):
        self.assertTrue(bc.check(BASE.replace("Branch: fix/thing", "**Branch:** `fix/thing`"))["pass"])

    def test_missing_head(self):
        self.assertIn("head", names(bc.check(BASE.replace("Head: 7c1e9a4b2d\n", ""))))

    def test_head_too_short(self):
        self.assertIn("head", names(bc.check(BASE.replace("7c1e9a4b2d", "7c1e9a"))))

    def test_head_placeholder_all_same(self):
        self.assertIn("head", names(bc.check(BASE.replace("7c1e9a4b2d", "0000000"))))

    def test_head_full_40(self):
        self.assertTrue(bc.check(BASE.replace("7c1e9a4b2d", "7c1e9a4b2d" * 4))["pass"])

    def test_commit_label_ok(self):
        self.assertTrue(bc.check(BASE.replace("Head: 7c1e9a4b2d", "Commit 7c1e9a4"))["pass"])

    def test_skip_git(self):
        res = bc.check("Done = ok\nNo test changes allowed.\n", skip=["branch", "head"])
        self.assertTrue(res["pass"], res["failures"])


@unittest.skipUnless(shutil.which("git"), "git not installed")
class RepoVerify(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        g = ["git", "-C", self.tmp, "-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run(["git", "init", "-q", "-b", "fix/thing", self.tmp], check=True)
        Path(self.tmp, "a.txt").write_text("a")
        subprocess.run(g + ["add", "."], check=True)
        subprocess.run(g + ["commit", "-q", "-m", "one"], check=True)
        self.sha = subprocess.run(["git", "-C", self.tmp, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_matching_head_passes(self):
        res = bc.check(BASE.replace("7c1e9a4b2d", self.sha[:12]), repo=self.tmp)
        self.assertTrue(res["pass"], res["failures"])

    def test_stale_head_fails(self):
        res = bc.check(BASE, repo=self.tmp)  # 7c1e9a4b2d is not the head
        self.assertIn("head", names(res))
        self.assertIn(self.sha[:10], res["failures"][0]["message"])

    def test_unknown_branch_warns_not_fails(self):
        res = bc.check(BASE.replace("fix/thing", "nope").replace("7c1e9a4b2d", self.sha[:12]), repo=self.tmp)
        self.assertTrue(res["pass"])
        self.assertTrue(res["warnings"])

    def test_cli_repo_flag(self):
        brief = Path(self.tmp, "..", "brief-repo-test.md").resolve()
        brief.write_text(BASE)
        try:
            rc, out, _ = cli(str(brief), "--repo", self.tmp)
            self.assertEqual(rc, 1)
            self.assertIn("is at", out)
        finally:
            brief.unlink()

    def test_hostile_branch_names_never_reach_git(self):
        # the branch comes from the brief text: option-like or odd names are rejected before git runs
        marker = Path(self.tmp, "pwned")
        for bad in ("--output=" + str(marker), "-h", "a b", "x;touch " + str(marker), "$(touch x)", "../..", ""):
            self.assertIsNone(bc.git_head(self.tmp, bad), bad)
        self.assertFalse(marker.exists())
        self.assertIsNone(bc.git_head(self.tmp + "-does-not-exist", "fix/thing"))
        self.assertEqual(bc.git_head(self.tmp, "fix/thing"), self.sha)


class Accept(unittest.TestCase):
    def test_missing(self):
        self.assertIn("accept", names(bc.check(BASE.replace("Done = pytest -q is green and output is pasted.\n", ""))))

    def test_variants(self):
        for line in ("Acceptance: green suite", "## Acceptance criteria\n- ok", "Done when the page loads.",
                     "Definition of done: merged", "Success criteria: 3 rows"):
            res = bc.check(BASE.replace("Done = pytest -q is green and output is pasted.", line))
            self.assertNotIn("accept", names(res), line)


class Examples(unittest.TestCase):
    RULE = BASE + "Change the normalization rule for street names.\n"

    def test_rule_without_section_fails(self):
        self.assertIn("examples", names(bc.check(self.RULE)))

    def test_rule_with_three_bullets_passes(self):
        txt = self.RULE + "\n## MUST-NOT-CHANGE\n- `a` -> `a`\n- `b` -> `b`\n- `c` -> `c`\n"
        self.assertTrue(bc.check(txt)["pass"])

    def test_two_examples_fail(self):
        txt = self.RULE + "\n## MUST-NOT-CHANGE\n- `a` -> `a`\n- `b` -> `b`\n"
        res = bc.check(txt)
        self.assertIn("examples", names(res))
        self.assertIn("2 example", res["failures"][0]["message"])

    def test_numbered_examples(self):
        txt = self.RULE + "\nMUST NOT CHANGE:\n1. a -> a\n2. b -> b\n3) c -> c\n"
        self.assertTrue(bc.check(txt)["pass"])

    def test_table_examples_header_not_counted(self):
        txt = self.RULE + "\n## MUST-NOT-CHANGE\n| in | out |\n|---|---|\n| a | a |\n| b | b |\n"
        self.assertIn("examples", names(bc.check(txt)))  # 2 data rows only
        txt += "| c | c |\n"
        self.assertTrue(bc.check(txt)["pass"])

    def test_examples_stop_at_next_heading(self):
        txt = self.RULE + "\n## MUST-NOT-CHANGE\n- a\n- b\n\n## Notes\n- c\n- d\n"
        self.assertIn("examples", names(bc.check(txt)))

    def test_non_rule_brief_needs_no_examples(self):
        self.assertTrue(bc.check(BASE + "Add a footer link to the privacy page.\n")["pass"])

    def test_rule_words_configurable(self):
        self.assertTrue(bc.check(self.RULE, rule_words=["frobnicate"])["pass"])
        self.assertIn("examples", names(bc.check(BASE + "Frobnicate the cache.\n", rule_words=["frobnicate"])))

    def test_min_examples_configurable(self):
        txt = self.RULE + "\n## MUST-NOT-CHANGE\n- a\n- b\n"
        self.assertTrue(bc.check(txt, min_examples=2)["pass"])

    def test_rule_word_inside_code_ignored(self):
        self.assertTrue(bc.check(BASE + "Rename `rule_engine` to `engine`.\n")["pass"])


class Tests(unittest.TestCase):
    def strip(self):
        return BASE.replace("Tests may change: tests/new_thing.py only. Existing tests must not change.\n", "")

    def test_missing(self):
        self.assertIn("tests", names(bc.check(self.strip())))

    def test_variants_pass(self):
        for line in ("Tests may change: tests/new_x.py only.", "Existing tests must not be edited.",
                     "No test changes allowed.", "Do not modify tests on main.", "No changes to existing tests."):
            self.assertNotIn("tests", names(bc.check(self.strip() + line + "\n")), line)

    def test_mention_without_policy_fails(self):
        self.assertIn("tests", names(bc.check(self.strip() + "Run the tests when done.\n")))


class Choices(unittest.TestCase):
    def test_a_or_b_question(self):
        self.assertIn("choices", names(bc.check(BASE + "Should we use a regex or a lookup table?\n")))

    def test_mid_line_question(self):
        self.assertIn("choices", names(bc.check(BASE + "Keep it or drop it? Then continue.\n")))

    def test_option_ab_without_decision(self):
        self.assertIn("choices", names(bc.check(BASE + "Option A: regex. Option B: table.\n")))

    def test_option_ab_with_decision(self):
        self.assertTrue(bc.check(BASE + "Option A: cache. Option B: table. Decision: option B.\n")["pass"])

    def test_phrases(self):
        for phrase in ("TBD", "Your call.", "Up to you.", "Whichever you prefer.", "Decide later."):
            self.assertIn("choices", names(bc.check(BASE + phrase + "\n")), phrase)

    def test_made_decision_passes(self):
        self.assertTrue(bc.check(BASE + "Decision: use a lookup table, not a cache.\n")["pass"])

    def test_code_and_fences_ignored(self):
        txt = BASE + "Remove the `TODO` markers.\n```\nx = a or b?\n# TBD\n```\n"
        self.assertTrue(bc.check(txt)["pass"], bc.check(txt)["failures"])

    def test_plain_question_without_or_ok(self):
        self.assertTrue(bc.check(BASE + "Why does the export fail?\n")["pass"])


class Paths(unittest.TestCase):
    def test_bad_paths(self):
        for p in ("/Users/sam/x.py", "/home/sam/x.py", "C:\\work\\x.py", "~/notes.txt", "/var/folders/ab/T/x", "/tmp/x"):
            self.assertIn("paths", names(bc.check(BASE + f"See {p} for details.\n")), p)

    def test_urls_and_repo_paths_ok(self):
        txt = BASE + "See https://example.com/home/page and https://example.com/Users/list, edit src/app/home/index.js.\n"
        self.assertTrue(bc.check(txt)["pass"], bc.check(txt)["failures"])

    def test_tilde_in_prose_ok(self):
        self.assertTrue(bc.check(BASE + "About ~5 minutes per run, cost ~$2.\n")["pass"])


class Cli(unittest.TestCase):
    def test_pass_exit0(self):
        rc, out, _ = cli(str(GOOD))
        self.assertEqual(rc, 0)
        self.assertTrue(out.startswith("PASS"))

    def test_fail_exit1(self):
        rc, out, _ = cli(str(BAD))
        self.assertEqual(rc, 1)
        self.assertTrue(out.startswith("FAIL"))
        self.assertIn("x branch:", out)

    def test_stdin(self):
        rc, out, _ = cli("-", stdin=BASE)
        self.assertEqual(rc, 0)

    def test_json(self):
        rc, out, _ = cli(str(BAD), "--json")
        data = json.loads(out)
        self.assertFalse(data["pass"])
        self.assertEqual(rc, 1)

    def test_missing_file_exit2(self):
        rc, _, err = cli("/nonexistent/brief.md")
        self.assertEqual(rc, 2)
        self.assertIn("cannot read", err)

    def test_unknown_skip_exit2(self):
        rc, _, err = cli(str(GOOD), "--skip", "bogus")
        self.assertEqual(rc, 2)

    def test_skip_git_flag(self):
        rc, out, _ = cli("-", "--skip", "git", stdin="Done = ok\nNo test changes allowed.\n")
        self.assertEqual(rc, 0, out)

    def test_config_file(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d, "c.json")
            cfg.write_text(json.dumps({"max_bytes": 10}))
            rc, out, _ = cli(str(GOOD), "--config", str(cfg))
            self.assertEqual(rc, 1)
            self.assertIn("size", out)

    def test_help(self):
        rc, out, _ = cli("--help")
        self.assertEqual(rc, 0)
        self.assertIn("MUST-NOT-CHANGE", out)


class TestSharedCopiesIdentical(unittest.TestCase):
    """brief_check.py and brief-template.md are bundled in both skills (each skill must stand alone)."""

    def test_duplicated_files_do_not_drift(self):
        root = Path(__file__).resolve().parent.parent / "skills"
        pairs = [("scripts", "brief_check.py"), ("references", "brief-template.md")]
        for sub, name in pairs:
            a = (root / "crew-manager" / sub / name).read_bytes()
            b = (root / "brief-check" / sub / name).read_bytes()
            self.assertEqual(a, b, f"{sub}/{name} differs between crew-manager and brief-check: copy one over the other")


if __name__ == "__main__":
    unittest.main()
