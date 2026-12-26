import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace
from unittest.mock import patch

import kirat

ROOT = Path(__file__).resolve().parent.parent
ANSWER = {"text": "I would change the price code."}


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/v1/models":
            if os.environ.get("FAKE_NEED_KEY") and self.headers.get("Authorization") != "Bearer secret-test":
                return self._send({"error": "no"}, 401)
            return self._send({"data": [{"id": "fake-model"}]})
        self._send({}, 404)

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self._send({"choices": [{"message": {"content": ANSWER["text"]}}]})


class Server:
    def __enter__(self):
        self.httpd = HTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_port}/v1"
        return self

    def __exit__(self, *a):
        self.httpd.shutdown()
        self.httpd.server_close()


def run(*argv, cwd, env=None):
    return subprocess.run([sys.executable, str(ROOT / "kirat.py"), *argv], cwd=cwd, capture_output=True,
                          text=True, env={**os.environ, **(env or {})}, timeout=60)


class Doctor(unittest.TestCase):
    def test_version_is_1_0_0(self):
        out = run("--version", cwd=ROOT)
        self.assertEqual(out.stdout.strip(), "Kirat CLI 1.0.0")

    def test_doctor_ok_with_openai_endpoint(self):
        with Server() as srv, tempfile.TemporaryDirectory() as tmp:
            out = run("doctor", "--api-url", srv.url, "--model", "fake-model", "--probe", cwd=tmp)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("Brain answers", out.stdout)
        self.assertIn("Test question answered", out.stdout)
        self.assertIn("all good", out.stdout)

    def test_doctor_says_how_to_fix_dead_endpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = run("doctor", "--api-url", "http://127.0.0.1:9/v1", cwd=tmp)
        self.assertEqual(out.returncode, 1)
        self.assertIn("[FAIL] Brain does not answer", out.stdout)
        self.assertIn("Fix:", out.stdout)

    def test_doctor_missing_key_names_variable_and_hides_value(self):
        with Server() as srv, tempfile.TemporaryDirectory() as tmp:
            env = {"NVIDIA_API_KEY": ""}
            out = run("doctor", "--api-url", srv.url, "--api-key-env", "NVIDIA_API_KEY", cwd=tmp, env=env)
            self.assertEqual(out.returncode, 1)
            self.assertIn("NVIDIA_API_KEY is empty or not set", out.stdout)
            env = {"FAKE_NEED_KEY": "1", "MY_KEY": "secret-test"}
        with Server() as srv, tempfile.TemporaryDirectory() as tmp:
            out = run("doctor", "--api-url", srv.url, "--api-key-env", "MY_KEY", cwd=tmp, env=env)
        self.assertEqual(out.returncode, 0, out.stdout)
        self.assertNotIn("secret-test", out.stdout + out.stderr)

    def test_init_writes_config_without_key_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = run("init", "--brain", "nvidia", cwd=tmp)
            self.assertEqual(out.returncode, 0, out.stderr)
            config = json.loads((Path(tmp) / "kirat.json").read_text())
            self.assertEqual(config["api"]["key_env"], "NVIDIA_API_KEY")
            self.assertNotIn("nvapi", json.dumps(config))
            again = run("init", "--brain", "ollama", cwd=tmp)
            self.assertEqual(again.returncode, 1)
            self.assertIn("already exists", again.stderr)
            self.assertEqual(json.loads((Path(tmp) / "kirat.json").read_text()), config)


class NoEdit(unittest.TestCase):
    def test_diagnosis_texts(self):
        self.assertIn("text and no edit block", kirat.diagnose_answer("Sure, I will fix it.", "x", 4096))
        self.assertIn("cut off", kirat.diagnose_answer("a.py\n<<<<<<< SEARCH\nx\n=======\ny", "x", 4096))
        self.assertIn("empty answer", kirat.diagnose_answer("  ", "x", 4096))
        self.assertIn("SEARCH text not found", kirat.diagnose_answer(
            "a.py\n<<<<<<< SEARCH\nq\n=======\nr\n>>>>>>> REPLACE\n", "Block 1: SEARCH text not found", 4096))

    def test_repair_explains_prose_only_model(self):
        ANSWER["text"] = "I would change the price code."
        with Server() as srv, tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            (t / "calc.py").write_text("def price():\n    return 1\n")
            (t / "check.py").write_text("import calc\nassert calc.price() == 2\n")
            (t / "kirat.json").write_text(json.dumps({"commands": {"verify": [sys.executable, "check.py"]}}))
            out = run("--root", tmp, "repair", "make price 2", "--scope", "calc.py", "--read", "check.py",
                      "--test", "verify", "--rounds", "1", "--approve", "--api-url", srv.url, "--model", "m", cwd=tmp)
            self.assertEqual((t / "calc.py").read_text(), "def price():\n    return 1\n")
        self.assertEqual(out.returncode, 1)
        self.assertIn("no usable edit", out.stdout)
        self.assertIn("no edit block", out.stdout)
        self.assertIn("Last problem", out.stderr)


class Errors(unittest.TestCase):
    def test_describe_error(self):
        import urllib.error
        self.assertIn("cannot connect", kirat.describe_error(urllib.error.URLError("refused")))
        self.assertIn("rate limited", kirat.describe_error(urllib.error.HTTPError("u", 429, "x", {}, None)))
        self.assertEqual(kirat.describe_error(ValueError("Model returned no answer")), "Model returned no answer")


if __name__ == "__main__":
    unittest.main()
