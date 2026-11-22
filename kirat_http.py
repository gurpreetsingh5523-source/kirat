"""Loopback-only HTTP interface for text inference."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import re
import time

LOOPBACK = "127.0.0.1"
MAX_BODY = 16384
MAX_PROMPT = 4096
READ_TIMEOUT = 5


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(READ_TIMEOUT)
        super().setup()

    def log_message(self, *args):
        # Do not log request paths, prompts or answers.
        pass

    def reply(self, status, body):
        data = json.dumps(body).encode("utf-8")
        self.close_connection = True
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)

    def error(self, status, message):
        self.reply(status, {"error": message})

    def allowed(self):
        hosts = {f"{LOOPBACK}:{self.server.server_port}"}
        if self.server.server_port == 80:
            hosts.add(LOOPBACK)
        values = self.headers.get_all("Host", [])
        browser_headers = ("Origin", "Referer", "Sec-Fetch-Site", "Sec-Fetch-Mode")
        if (len(values) != 1 or values[0] not in hosts
                or any(name in self.headers for name in browser_headers)):
            self.error(403, "Only direct loopback clients are allowed")
            return False
        return True

    def do_GET(self):
        if not self.allowed():
            return
        if self.path == "/health":
            self.reply(200, {"status": "ok"})
        elif self.path == "/ask":
            self.error(405, "Use POST for /ask")
        else:
            self.error(404, "Unknown path")

    def do_OPTIONS(self):
        if self.allowed():
            self.error(405, "OPTIONS is not supported")

    def do_POST(self):
        if not self.allowed():
            return
        if self.path != "/ask":
            self.error(405 if self.path == "/health" else 404, "POST is available at /ask")
            return
        lengths = self.headers.get_all("Content-Length", [])
        if ("Transfer-Encoding" in self.headers or len(lengths) != 1
                or not re.fullmatch(r"[0-9]{1,10}", lengths[0])):
            self.error(400, "Send a single valid Content-Length")
            return
        length = int(lengths[0])
        if length > MAX_BODY:
            self.error(413, "Body exceeds 16384 bytes")
            return
        if len(self.headers.get_all("Content-Type", [])) != 1 or (
                self.headers.get_content_type() != "application/json"):
            self.error(415, "Content-Type must be application/json")
            return
        try:
            deadline = time.monotonic() + READ_TIMEOUT
            body = bytearray()
            while len(body) < length:
                self.connection.settimeout(max(0.001, deadline - time.monotonic()))
                chunk = self.rfile.read1(length - len(body))
                if not chunk or time.monotonic() > deadline:
                    raise TimeoutError
                body.extend(chunk)
        except TimeoutError:
            self.connection.settimeout(READ_TIMEOUT)
            self.error(408, "Request body incomplete or timed out")
            return
        self.connection.settimeout(READ_TIMEOUT)
        try:
            payload = json.loads(body.decode("utf-8"))
            if not isinstance(payload, dict) or set(payload) != {"prompt"}:
                raise ValueError
            prompt = payload["prompt"]
            if not isinstance(prompt, str) or not prompt.strip() or len(prompt.encode()) > MAX_PROMPT:
                raise ValueError
        except (ValueError, RecursionError):
            self.error(400, "Send a nonblank prompt of at most 4096 UTF-8 bytes")
            return
        try:
            answer = self.server.infer(prompt)
        except ValueError:
            self.error(502, "Local model failed or timed out")
            return
        self.reply(200, {"answer": answer})


def serve(port, infer):
    if not 0 <= port <= 65535:
        raise ValueError("Invalid API listen port")
    with HTTPServer((LOOPBACK, port), Handler) as server:
        server.infer = infer
        print(f"Kirat API listening on http://{LOOPBACK}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
