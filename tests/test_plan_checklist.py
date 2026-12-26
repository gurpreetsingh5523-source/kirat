import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import kirat
from kirat import parse_plan, plan_marks, show_plan
import bench_context_grow as bench

EDIT = "a.py\n<<<<<<< SEARCH\nX = 1\n=======\nX = 2\n>>>>>>> REPLACE\n"


class Parse(unittest.TestCase):
    def test_numbered_bulleted_and_prefixed_lines(self):
        ans = "Plan: find the bug\n1. Change X in a.py\n- run the check\nfourth line ignored\n" + EDIT
        self.assertEqual(parse_plan(ans), ["find the bug", "Change X in a.py", "run the check"])

    def test_at_most_three_and_truncated(self):
        ans = "\n".join(f"step {i} " + "x" * 200 for i in range(6)) + "\n" + EDIT
        plan = parse_plan(ans)
        self.assertEqual(len(plan), 3)
        self.assertTrue(all(len(p) <= 100 for p in plan))

    def test_missing_plan_or_no_edit_gives_nothing(self):
        self.assertEqual(parse_plan(EDIT), [])
        self.assertEqual(parse_plan("just chatting, no edits"), [])
        self.assertEqual(parse_plan(""), [])
        self.assertEqual(parse_plan('{"a.py": "X = 2\\n"}'), [])
        self.assertEqual(parse_plan(None), [])

    def test_new_file_marker_ends_the_plan(self):
        self.assertEqual(parse_plan("Make helper\n+++ NEW FILE: h.py\nX=1\n+++ END\n"), ["Make helper"])

    def test_marks_need_passing_check_and_changed_named_file(self):
        plan = ["Edit a.py", "Edit b.py", "Think"]
        self.assertEqual([d for d, _ in plan_marks(plan, {"a.py": "x"}, 0)], [True, False, True])
        self.assertEqual([d for d, _ in plan_marks(plan, {"a.py": "x"}, 1)], [False, False, False])
        self.assertEqual([d for d, _ in plan_marks(plan, {}, 0)], [False, False, False])


class Display(unittest.TestCase):
    def test_show_plan_prints_and_missing_plan_prints_nothing(self):
        import contextlib, io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            show_plan([], {}, None)
            show_plan(None, {}, None)
        self.assertEqual(buf.getvalue(), "")
        with contextlib.redirect_stdout(buf):
            show_plan(["Edit a.py"], {"a.py": "x"}, 0)
        self.assertIn("[x] 1. Edit a.py", buf.getvalue())

    def run_repair(self, replies, *extra):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "p"
            root.mkdir()
            (root / "a.py").write_text("X = 1\n")
            (root / "check.py").write_text("import a\nassert a.X == 3\n")
            (root / "super-singh.json").write_text(json.dumps({"commands": {"verify": [sys.executable, "check.py"]}}))
            with bench.server(replies) as port:
                out = subprocess.run([sys.executable, kirat.__file__, "--root", str(root), "repair", "x", "--scope", "a.py",
                                      "--read", "check.py", "--test", "verify", "--approve", "--model", "m",
                                      "--port", port, "--rounds", "3", "--preview", *extra],
                                     capture_output=True, text=True, timeout=60).stdout
            disk = (root / "a.py").read_text()
        return out, disk

    def replies(self, plan=True):
        first = ("Plan: set X in a.py\n" if plan else "") + EDIT
        second = ("Plan: set X to three in a.py\n" if plan else "") + "a.py\n<<<<<<< SEARCH\nX = 2\n=======\nX = 3\n>>>>>>> REPLACE\n"
        # canned server picks by prompt text: round 2 prompt mentions earlier changes
        return [{"when": "Your earlier changes", "reply": second}, {"when": None, "reply": first}]

    def test_checklist_between_rounds_open_then_done(self):
        out, disk = self.run_repair(self.replies())
        first, _, last = out.partition("Candidate 2")
        self.assertIn("[ ] 1. set X in a.py", first)
        self.assertIn("[x] 1. set X to three in a.py", last)
        self.assertEqual(disk, "X = 1\n")  # preview: display never changes files

    def test_quiet_plan_hides_checklist(self):
        out, _ = self.run_repair(self.replies(), "--quiet-plan")
        self.assertNotIn("Plan:", out)
        self.assertIn("Candidate 2 verify: exit 0", out)

    def test_no_plan_prints_no_checklist_and_still_works(self):
        out, _ = self.run_repair(self.replies(plan=False))
        self.assertNotIn("Plan:", out)
        self.assertIn("Candidate 2 verify: exit 0", out)


if __name__ == "__main__":
    unittest.main()
