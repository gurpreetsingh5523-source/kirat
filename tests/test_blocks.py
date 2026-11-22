import unittest
from kirat import apply_blocks, run_model, THINK, lost_names, whole_file_fallback

SRC = {"a.py": "def f(x):\n    return x + 1\n\n\ndef g():\n    return 2\n", "b.py": "X = 1\n"}


class Blocks(unittest.TestCase):
    def test_single_block(self):
        ans = "Plan: fix f.\na.py\n<<<<<<< SEARCH\n    return x + 1\n=======\n    return x + 2\n>>>>>>> REPLACE\n"
        changed, err = apply_blocks(ans, SRC, ["a.py", "b.py"])
        self.assertIsNone(err)
        self.assertEqual(changed, {"a.py": SRC["a.py"].replace("x + 1", "x + 2")})

    def test_two_files(self):
        ans = ("a.py\n<<<<<<< SEARCH\ndef g():\n    return 2\n=======\ndef g():\n    return 3\n>>>>>>> REPLACE\n"
               "b.py\n<<<<<<< SEARCH\nX = 1\n=======\nX = 5\n>>>>>>> REPLACE\n")
        changed, err = apply_blocks(ans, SRC, ["a.py", "b.py"])
        self.assertIsNone(err)
        self.assertEqual(changed["b.py"], "X = 5\n")
        self.assertIn("return 3", changed["a.py"])

    def test_missing_search_is_reported(self):
        ans = "a.py\n<<<<<<< SEARCH\n    return y\n=======\n    return 0\n>>>>>>> REPLACE\n"
        changed, err = apply_blocks(ans, SRC, ["a.py"])
        self.assertEqual(changed, {})
        self.assertIn("not found", err)

    def test_ambiguous_search_is_reported(self):
        src = {"a.py": "x = 1\nx = 1\n"}
        ans = "a.py\n<<<<<<< SEARCH\nx = 1\n=======\nx = 2\n>>>>>>> REPLACE\n"
        self.assertIn("2 times", apply_blocks(ans, src, ["a.py"])[1])

    def test_out_of_scope_file_refused(self):
        ans = "test_visible.py\n<<<<<<< SEARCH\nX = 1\n=======\nX = 2\n>>>>>>> REPLACE\n"
        changed, err = apply_blocks(ans, {"test_visible.py": "X = 1\n", **SRC}, ["a.py"])
        self.assertEqual(changed, {})
        self.assertIn("not an editable file", err)

    def test_trailing_space_tolerated(self):
        src = {"a.py": "y = 1   \nz = 2\n"}
        ans = "a.py\n<<<<<<< SEARCH\ny = 1\nz = 2\n=======\ny = 3\nz = 2\n>>>>>>> REPLACE\n"
        changed, err = apply_blocks(ans, src, ["a.py"])
        self.assertIsNone(err)
        self.assertIn("y = 3", changed["a.py"])

    def test_copied_folder_prefix_matches_unique_file(self):
        ans = "path/of/a.py\n<<<<<<< SEARCH\n    return x + 1\n=======\n    return x + 3\n>>>>>>> REPLACE\n"
        changed, err = apply_blocks(ans, SRC, ["a.py", "b.py"])
        self.assertIsNone(err)
        self.assertIn("x + 3", changed["a.py"])

    def test_lost_indentation_is_restored(self):
        src = {"p.py": "def total(items):\n    subtotal = sum(items)\n    return subtotal\n"}
        ans = "```python\n<<<<<<< SEARCH\nsubtotal = sum(items)\nreturn subtotal\n=======\nsubtotal = sum(items)\nreturn subtotal * 2\n>>>>>>> REPLACE\n```"
        changed, err = apply_blocks(ans, src, ["p.py"])
        self.assertIsNone(err)
        self.assertEqual(changed["p.py"], "def total(items):\n    subtotal = sum(items)\n    return subtotal * 2\n")

    def test_pathless_block_needs_single_file(self):
        ans = "<<<<<<< SEARCH\nX = 1\n=======\nX = 2\n>>>>>>> REPLACE\n"
        self.assertIn("not an editable file", apply_blocks(ans, SRC, ["a.py", "b.py"])[1])

    def test_lost_names_catches_dropped_functions(self):
        self.assertEqual(lost_names(SRC["a.py"], "def f(x):\n    return x\n"), ["g"])
        self.assertEqual(lost_names(SRC["a.py"], SRC["a.py"] + "def h():\n    pass\n"), [])

    def test_whole_file_fence_only_for_one_file(self):
        ans = "Here:\n```python\nX = 2\n```"
        self.assertEqual(whole_file_fallback(ans, SRC, ["b.py"]), {"b.py": "X = 2\n"})
        self.assertIsNone(whole_file_fallback(ans, SRC, ["a.py", "b.py"]))

    def test_think_stripped(self):
        self.assertEqual(THINK.sub("", "<think>long</think>\nanswer"), "answer")

    def test_api_url_must_be_http(self):
        with self.assertRaises(ValueError):
            run_model("m", [], 1, 1, api={"url": "file:///etc"})


if __name__ == "__main__":
    unittest.main()
