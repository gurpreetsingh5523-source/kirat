import json
import sys
import unittest

from kirat import apply_blocks
from test_cli import CliTests as _Base, model_server

SRC = {"pkg/a.py": "A = 1\n", "pkg/old.py": "OLD = 1\n", "check.py": "pass\n"}
WRITABLE = ["pkg/a.py", "pkg/old.py"]
SCOPE = ["pkg/*.py"]
NEW = "+++ NEW FILE: pkg/new.py\nVALUE = 2\n+++ END\n"


class Parser(unittest.TestCase):
    def test_create(self):
        changed, err = apply_blocks(NEW, SRC, WRITABLE, SCOPE)
        self.assertIsNone(err)
        self.assertEqual(changed, {"pkg/new.py": "VALUE = 2\n"})

    def test_delete(self):
        changed, err = apply_blocks("--- DELETE FILE: pkg/old.py\n", SRC, WRITABLE, SCOPE)
        self.assertIsNone(err)
        self.assertEqual(changed, {"pkg/old.py": None})

    def test_refuse_existing_file(self):
        changed, err = apply_blocks("+++ NEW FILE: pkg/a.py\nA = 9\n+++ END\n", SRC, WRITABLE, SCOPE)
        self.assertEqual(changed, {})
        self.assertIn("already exists", err)

    def test_refuse_path_outside_scope(self):
        for path in ("other/x.py", "../x.py", "/tmp/x.py", "pkg/sub/x.py", "pkg/.hidden.py", "pkg/x.txt"):
            changed, err = apply_blocks(f"+++ NEW FILE: {path}\nX = 1\n+++ END\n", SRC, WRITABLE, SCOPE)
            self.assertEqual(changed, {}, path)
            self.assertIn("outside the editable scope", err, path)
        self.assertIn("outside", apply_blocks("--- DELETE FILE: check.py\n", SRC, WRITABLE, SCOPE)[1])

    def test_refuse_delete_missing(self):
        self.assertIn("does not exist", apply_blocks("--- DELETE FILE: pkg/gone.py\n", SRC, WRITABLE, SCOPE)[1])

    def test_no_scope_refuses_new(self):
        self.assertIn("outside", apply_blocks(NEW, SRC, WRITABLE)[1])

    def test_unterminated_new_file(self):
        self.assertIn("+++ END", apply_blocks("+++ NEW FILE: pkg/n.py\nX = 1\n", SRC, WRITABLE, SCOPE)[1])

    def test_edit_a_file_created_in_same_answer(self):
        ans = NEW + "pkg/new.py\n<<<<<<< SEARCH\nVALUE = 2\n=======\nVALUE = 3\n>>>>>>> REPLACE\n"
        self.assertEqual(apply_blocks(ans, SRC, WRITABLE, SCOPE)[0], {"pkg/new.py": "VALUE = 3\n"})

    def test_rewrite_of_file_staged_by_this_repair(self):
        cur = {**SRC, "pkg/new.py": "VALUE = 1\n"}
        self.assertEqual(apply_blocks(NEW, cur, WRITABLE + ["pkg/new.py"], SCOPE, ["pkg/new.py"])[0],
                         {"pkg/new.py": "VALUE = 2\n"})
        self.assertIn("already exists", apply_blocks(NEW, cur, WRITABLE + ["pkg/new.py"], SCOPE)[1])

    def test_fenced_content_unwrapped(self):
        ans = "+++ NEW FILE: pkg/new.py\n```python\nVALUE = 2\n```\n+++ END\n"
        self.assertEqual(apply_blocks(ans, SRC, WRITABLE, SCOPE)[0], {"pkg/new.py": "VALUE = 2\n"})


class Cli(_Base):
    def setUp(self):
        super().setUp()
        (self.root / "pkg").mkdir()
        self.write("pkg/a.py", "import pkg.new\nVALUE = pkg.new.VALUE\n")
        self.write("pkg/old.py", "raise SystemExit('stale module')\n")
        self.write("check.py", "import pathlib, sys\nsys.path.insert(0, '.')\nfrom pkg.a import VALUE\n"
                   "assert VALUE == 2\nassert not pathlib.Path('pkg/old.py').exists()\n")
        self.configure(commands={"verify": [sys.executable, "check.py"]})
        self.answer = NEW + "--- DELETE FILE: pkg/old.py\n"
        self.args = ("repair", "make check pass", "--scope", "pkg/*.py", "--read", "check.py", "--test", "verify",
                     "--approve", "--model", "ok")

    def run_repair(self, *extra, answer=None, success=True):
        with model_server([], lambda _: answer or self.answer) as port:
            return self.invoke(*self.args, "--port", port, *extra, success=success)

    # baseline must fail for the repair to start; pkg.new missing makes it fail
    def test_preview_writes_nothing_and_shows_both(self):
        result = self.run_repair("--preview")
        self.assertIn("NEW FILE: pkg/new.py", result.stdout)
        self.assertIn("DELETE FILE: pkg/old.py", result.stdout)
        self.assertIn("Preview only", result.stdout)
        self.assertFalse((self.root / "pkg/new.py").exists())
        self.assertTrue((self.root / "pkg/old.py").exists())
        self.assertEqual(self.invoke("checkpoints").stdout.strip(), "")

    def test_apply_creates_deletes_and_undo_reverses(self):
        self.run_repair()
        self.assertEqual((self.root / "pkg/new.py").read_text(), "VALUE = 2\n")
        self.assertFalse((self.root / "pkg/old.py").exists())
        checkpoint = self.invoke("checkpoints").stdout.strip()
        self.invoke("restore", checkpoint, "--approve")
        self.assertFalse((self.root / "pkg/new.py").exists())
        self.assertEqual((self.root / "pkg/old.py").read_text(), "raise SystemExit('stale module')\n")

    def test_new_file_outside_scope_is_not_written(self):
        result = self.run_repair(answer="+++ NEW FILE: elsewhere.py\nVALUE = 2\n+++ END\n", success=False)
        self.assertIn("outside the editable scope", result.stderr)
        self.assertFalse((self.root / "elsewhere.py").exists())

    def test_existing_file_refused_in_cli(self):
        self.write("pkg/new.py", "VALUE = 1\n")
        result = self.run_repair(answer="+++ NEW FILE: pkg/new.py\nVALUE = 2\n+++ END\n", success=False)
        self.assertIn("already exists", result.stderr)
        self.assertEqual((self.root / "pkg/new.py").read_text(), "VALUE = 1\n")

    def test_proposal_round_trip(self):
        result = self.run_repair("--proposal")
        identifier = [l for l in result.stdout.splitlines() if l.startswith("Proposal ID:")][0].split()[-1]
        self.assertFalse((self.root / "pkg/new.py").exists())
        self.invoke("apply-proposal", identifier, "--approve")
        self.assertTrue((self.root / "pkg/new.py").exists())
        self.assertFalse((self.root / "pkg/old.py").exists())


del _Base

if __name__ == "__main__":
    unittest.main()
