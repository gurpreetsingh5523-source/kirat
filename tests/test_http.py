import contextlib
import http.client
import json
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import unittest

from test_cli import CLI, model_server


@contextlib.contextmanager
def kirat_server(root, model_port):
    with subprocess.Popen(
        [sys.executable, str(CLI), "--root", str(root), "serve", "--listen-port", "0",
         "--port", model_port, "--model", "missing", "--model", "ok", "--timeout", "2"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
    ) as process:
        lines = queue.Queue()
        threading.Thread(target=lambda: lines.put(process.stdout.readline()), daemon=True).start()
        try:
            banner = lines.get(timeout=5)
            yield int(banner.rsplit(":", 1)[-1])
        finally:
            process.terminate()


def request(port, method, path, body=None, **headers):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=8)
    try:
        conn.request(method, path, body, headers)
        reply = conn.getresponse()
        return reply.status, dict(reply.getheaders()), json.loads(reply.read())
    finally:
        conn.close()


class HttpTests(unittest.TestCase):
    def test_ask_uses_loopback_model_fallback_and_does_not_save(self):
        calls = []
        with tempfile.TemporaryDirectory() as root, model_server(calls) as model_port:
            with kirat_server(root, model_port) as port:
                self.assertEqual(request(port, "GET", "/health")[2], {"status": "ok"})
                self.assertEqual(calls, [])
                status, headers, payload = request(
                    port, "POST", "/ask", b'{"prompt":"synthetic"}',
                    **{"Content-Type": "application/json"},
                )
                self.assertEqual(status, 200)
                self.assertEqual(payload, {"answer": "synthetic response"})
                self.assertNotIn("Access-Control-Allow-Origin", headers)
                self.assertEqual(headers["Cache-Control"], "no-store")
                self.assertEqual([call["model"] for call in calls], ["missing", "ok"])
                self.assertEqual(calls[-1]["messages"][-1]["content"], "synthetic")
                self.assertFalse((Path(root) / ".kirat").exists())

    def test_rejections_do_not_invoke_model(self):
        calls = []
        with tempfile.TemporaryDirectory() as root, model_server(calls) as model_port:
            with kirat_server(root, model_port) as port:
                cases = [
                    ("OPTIONS", "/ask", None, {"Origin": "https://example.test"}, 403),
                    ("POST", "/ask", b'{"prompt":"test"}', {"Origin": "null"}, 403),
                    ("GET", "/health", None, {"Host": f"example.test:{port}"}, 403),
                    ("GET", "/health", None, {"Sec-Fetch-Site": "cross-site"}, 403),
                    ("GET", "/missing", None, {}, 404),
                    ("GET", "/ask", None, {}, 405),
                    ("POST", "/ask", b"test", {"Content-Type": "text/plain"}, 415),
                    ("POST", "/ask", b"x" * 16385, {}, 413),
                    ("POST", "/ask", b"x", {"Transfer-Encoding": "chunked"}, 400),
                ]
                for method, path, body, headers, expected in cases:
                    with self.subTest(path=path, headers=headers, status=expected):
                        status, response_headers, _ = request(port, method, path, body, **headers)
                        self.assertEqual(status, expected)
                        self.assertNotIn("Access-Control-Allow-Origin", response_headers)
                for invalid in [b"{", b"[]", b'{"prompt":""}', b'{"prompt":1}',
                                b'{"prompt":"a","model":"override"}',
                                json.dumps({"prompt": "a" * 4097}).encode()]:
                    status, _, _ = request(port, "POST", "/ask", invalid,
                                           **{"Content-Type": "application/json"})
                    self.assertEqual(status, 400)
        self.assertEqual(calls, [])

    def test_upstream_failure_returns_bad_gateway(self):
        calls = []
        with tempfile.TemporaryDirectory() as root, model_server(calls, lambda _: "") as model_port:
            with kirat_server(root, model_port) as port:
                status, _, payload = request(port, "POST", "/ask", b'{"prompt":"test"}',
                                             **{"Content-Type": "application/json"})
                self.assertEqual(status, 502)
                self.assertIn("Local model failed", payload["error"])
