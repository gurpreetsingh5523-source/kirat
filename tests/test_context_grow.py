import os
import sys
import tempfile
import unittest
from pathlib import Path

import kirat
from kirat import grow_context, FILE_LIMIT, TOTAL_LIMIT


class Grow(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name).resolve()
        self.put("a.py", "from b import X\nVALUE = X\n")
        self.put("b.py", "X = 1\n")
        self.put("c.py", "import a\n")
        self.files = {"a.py": (self.root / "a.py").read_text(), "check.py": "pass\n"}

    def put(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def test_adds_imported_file_after_text_not_found(self):
        name, text, why = grow_context(self.root, self.files, ["a.py"],
                                       error="Block 1: SEARCH text not found in a.py. Copy the lines exactly")
        self.assertEqual((name, text), ("b.py", "X = 1\n"))
        self.assertIn("imported by a.py", why)

    def test_adds_file_that_imports_the_edited_one(self):
        self.put("b.py", "X = 1\n")
        files = {"b.py": "X = 1\n"}
        got = grow_context(self.root, files, ["b.py"], error="text not found in b.py. Copy")
        self.assertEqual(got[0], "a.py")
        self.assertIn("imports b.py", got[2])

    def test_adds_file_named_by_import_error_with_stage_path(self):
        report = "File \"/tmp/kirat-check-abc123/a.py\", line 1\nModuleNotFoundError: No module named 'b'"
        self.assertEqual(grow_context(self.root, {"a.py": "x\n"}, ["a.py"], report=report)[0], "b.py")

    def test_skips_files_already_present(self):
        files = {**self.files, "b.py": "X = 1\n"}
        got = grow_context(self.root, files, ["a.py"], error="text not found in a.py. Copy")
        self.assertEqual(got[0], "c.py")

    def test_respects_per_file_and_total_caps(self):
        (self.root / "c.py").unlink()
        self.put("b.py", "X = 1\n" + "#" * FILE_LIMIT)
        self.assertIsNone(grow_context(self.root, self.files, ["a.py"], error="text not found in a.py. Copy"))
        self.put("b.py", "X = 1\n")
        big = {**self.files, "big.txt": "x" * (TOTAL_LIMIT - len(self.files["a.py"]) - len(self.files["check.py"]) - 2)}
        self.assertIsNone(grow_context(self.root, big, ["a.py"], error="text not found in a.py. Copy"))

    def test_never_adds_outside_root_or_special_files(self):
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        (Path(outside.name) / "evil.py").write_text("SECRET = 1\n")
        self.put("a.py", "from ..evil import S\nimport evil\n")
        os.symlink(Path(outside.name) / "evil.py", self.root / "evil.py")
        self.put(".env", "KEY=1\n")
        self.put("kirat.json", "{}")
        report = f"No such file or directory: '../evil.py' and '{outside.name}/evil.py' '.env' 'kirat.json' 'evil.py'"
        self.put("b.py", "X = 1\n")
        files = {"a.py": (self.root / "a.py").read_text()}
        got = grow_context(self.root, files, ["a.py"], error="text not found in a.py. Copy", report=report)
        self.assertNotIn(got and got[0], ("evil.py", "../evil.py", ".env", "kirat.json"))

    def test_binary_file_is_not_added(self):
        (self.root / "b.py").write_bytes(b"\xff\xfe\x00\x01")
        self.assertNotEqual((grow_context(self.root, self.files, ["a.py"], error="text not found in a.py. Copy") or [None])[0], "b.py")

    def test_javascript_relative_import(self):
        self.put("app.js", "const u = require('./util')\n")
        self.put("util.js", "module.exports = 1\n")
        got = grow_context(self.root, {"app.js": "const u = require('./util')\n"}, ["app.js"], error="text not found in app.js. Copy")
        self.assertEqual(got[0], "util.js")


class Flag(unittest.TestCase):
    def test_no_grow_flag_disables_and_default_enables(self):
        import bench_context_grow as bench
        task = bench.HERE / "t2_not_found_imported"
        self.assertTrue(bench.run(Path(kirat.__file__), task))
        self.assertFalse(bench.run(Path(kirat.__file__), task, ["--no-grow"]))

    def test_one_line_names_added_file(self):
        import bench_context_grow as bench, subprocess, json, shutil
        task = bench.HERE / "t3_importer_of_edited"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "p"
            shutil.copytree(task / "repo", root)
            (root / "super-singh.json").write_text(json.dumps({"commands": {"verify": [sys.executable, "check.py"]}}))
            with bench.server(json.loads((task / "replies.json").read_text())) as port:
                out = subprocess.run([sys.executable, kirat.__file__, "--root", str(root), "repair", "x", "--scope", "util.py",
                                      "--read", "check.py", "--test", "verify", "--approve", "--model", "m", "--port", port],
                                     capture_output=True, text=True, timeout=60).stdout
        lines = [l for l in out.splitlines() if l.startswith("Added read-only context:")]
        self.assertEqual(len(lines), 1)
        self.assertIn("app.py", lines[0])


if __name__ == "__main__":
    unittest.main()
