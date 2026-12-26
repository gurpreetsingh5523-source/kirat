import contextlib
import http.server
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest

CLI = Path(__file__).resolve().parents[1] / "kirat.py"
MCP = Path(__file__).with_name("fixture_mcp.py").resolve()


@contextlib.contextmanager
def model_server(requests, respond=lambda body: "synthetic response"):
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append(body)
            if body["model"] == "missing":
                self.send_error(404)
                return
            if body["model"] == "slow":
                time.sleep(1.5)
            response = json.dumps({"message": {"content": respond(body)}}).encode()
            self.send_response(200)
            self.end_headers()
            with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                self.wfile.write(response)

        def log_message(self, *args):
            pass

    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield str(server.server_port)
        finally:
            server.shutdown()
            thread.join()


class CliTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.write("patch.txt", "synthetic replacement")
        self.write("original.txt", "original")

    def write(self, file, content):
        (self.root / file).write_text(content)

    def configure(self, **config):
        self.write("super-singh.json", json.dumps(config))

    def invoke(self, *arguments, success=True, extra_env=None):
        result = subprocess.run([sys.executable, str(CLI), "--root", str(self.root), *arguments],
                                capture_output=True, text=True, timeout=8,
                                env={**os.environ, **(extra_env or {})})
        self.assertEqual(result.returncode, 0 if success else 1, result.stderr)
        return result

    def test_legacy_entry_point_config_and_state(self):
        self.write("super-singh.json", json.dumps(
            {"commands": {"legacy": [sys.executable, "-c", "print('legacy command')"]}}))
        state = self.root / ".super-singh"
        state.mkdir()
        (state / "old.json").write_text('[{"role":"user","content":"old chat"}]')
        legacy = CLI.with_name("super_singh.py")
        result = subprocess.run([sys.executable, str(legacy), "--root", str(self.root),
                                 "history", "old"], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout)[0]["content"], "old chat")
        self.assertEqual(self.invoke("run", "legacy", "--approve").stdout.strip(), "legacy command")
        self.configure(commands={"new": [sys.executable, "-c", "print('new command')"]})
        self.assertEqual(self.invoke("run", "new", "--approve").stdout.strip(), "new command")

    def test_edit_permission_path_and_hook(self):
        self.configure(hooks={"before-edit": [sys.executable, "-c", "raise SystemExit(3)"]})
        command = ("edit", "original.txt", "--source", "patch.txt")
        self.assertIn("--approve", self.invoke(*command, success=False).stderr)
        self.invoke(*command, "--approve", success=False)
        self.assertEqual((self.root / "original.txt").read_text(), "original")
        self.configure()
        paths = ["../escape", ".git/config", ".kirat/chat.json", ".super-singh/chat.json"]
        try:
            (self.root / "link").symlink_to("original.txt")
        except OSError:
            pass  # Windows may require Developer Mode or elevated privileges.
        else:
            paths.append("link")
        for path in paths:
            self.invoke("edit", path, "--source", "patch.txt", "--approve", success=False)
        self.invoke(*command, "--approve")
        self.assertEqual((self.root / "original.txt").read_text(), "synthetic replacement")

    def test_terminal_uses_config_and_hook_after_approval(self):
        make_marker = "from pathlib import Path; Path('marker').touch()"
        self.configure(commands={"check": [sys.executable, "-c", "print('ran')"]},
                       hooks={"before-run": [sys.executable, "-c", make_marker]})
        self.invoke("run", "check", success=False)
        self.invoke("run", "unknown", "--approve", success=False)
        self.assertFalse((self.root / "marker").exists())
        self.assertEqual(self.invoke("run", "check", "--approve").stdout.strip(), "ran")
        self.assertTrue((self.root / "marker").exists())

    def test_chat_attachments_resume_and_failover(self):
        requests = []
        with model_server(requests) as port:
            result = self.invoke("ask", "first", "--chat", "trial", "--port", port,
                                 "--model", "missing", "--model", "slow", "--model", "ok",
                                 "--timeout", "1", "--attach", "patch.txt")
            self.assertIn("Model failed: missing", result.stderr)
            self.assertIn("Model failed: slow (timeout", result.stderr)
            self.assertIn("Model: ok", result.stderr)
            self.invoke("ask", "second", "--chat", "trial", "--port", port, "--model", "ok")
        self.assertEqual([item["model"] for item in requests], ["missing", "slow", "ok", "ok"])
        self.assertIn("synthetic replacement", requests[2]["messages"][-1]["content"])
        self.assertEqual(requests[-1]["messages"][1]["content"], "first")
        self.assertEqual(self.invoke("chats").stdout.strip(), "trial")
        history = json.loads(self.invoke("history", "trial").stdout)
        self.assertEqual([item["content"] for item in history],
                         ["first", "synthetic response", "second", "synthetic response"])

    def test_explicit_resume_and_project_instructions(self):
        self.write("AGENTS.md", "Prefer plain function names.")
        requests = []
        with model_server(requests) as port:
            options = ("--port", port, "--model", "ok")
            self.invoke("ask", "missing", "--resume", "absent", *options, success=False)
            self.assertEqual(requests, [])
            self.invoke("ask", "first", "--chat", "work", "--project-instructions", *options)
            self.invoke("ask", "second", "--resume", "work", *options)
        self.assertIn("Prefer plain function names", requests[0]["messages"][-1]["content"])
        self.assertEqual(requests[1]["messages"][1]["content"], "first")
        self.assertNotIn("Prefer plain function names", json.dumps(requests[1]))

    def test_project_instruction_approval_reloads_revokes_and_isolates(self):
        self.write("AGENTS.md", "original project preference")
        self.invoke("instructions", "enable", success=False)
        self.assertIn("Disabled", self.invoke("instructions", "status").stdout)
        with tempfile.TemporaryDirectory() as second:
            other = Path(second)
            (other / "AGENTS.md").write_text("unapproved other project")
            requests = []
            with model_server(requests) as port:
                options = ("--port", port, "--model", "ok")
                self.invoke("ask", "before approval", *options)
                self.invoke("instructions", "enable", "--approve")
                self.invoke("ask", "--chat", "one", "first session", *options)
                self.write("AGENTS.md", "updated project preference")
                self.invoke("ask", "--chat", "two", "next session", *options)
                approval = self.root / ".kirat" / "instructions-approval"
                (other / ".kirat").mkdir()
                (other / ".kirat" / "instructions-approval").write_bytes(approval.read_bytes())
                subprocess.run([sys.executable, str(CLI), "--root", second,
                                "ask", "other project", *options], check=True, capture_output=True)
                self.invoke("ask", "--nvidia-build", "hosted route opted in", *options,
                            extra_env={"NVIDIA_API_KEY": ""})
                self.invoke("instructions", "revoke")
                self.assertIn("Disabled", self.invoke("instructions", "status").stdout)
                self.invoke("ask", "--resume", "two", "after revocation", *options)
        payloads = [json.dumps(body) for body in requests]
        self.assertNotIn("original project preference", payloads[0])
        self.assertIn("original project preference", payloads[1])
        self.assertIn("updated project preference", payloads[2])
        self.assertNotIn("unapproved other project", payloads[3])
        self.assertNotIn("updated project preference", payloads[4])
        self.assertNotIn("updated project preference", payloads[5])

    def test_restore_conflict_and_approval(self):
        self.invoke("edit", "original.txt", "--source", "patch.txt", "--approve")
        checkpoint = self.invoke("checkpoints").stdout.strip()
        self.invoke("restore", checkpoint, success=False)
        self.write("original.txt", "later edit")
        result = self.invoke("restore", checkpoint, "--approve", success=False)
        self.assertIn("File changed since checkpoint", result.stderr)
        self.assertEqual((self.root / "original.txt").read_text(), "later edit")
        self.write("original.txt", "synthetic replacement")
        self.invoke("restore", checkpoint, "--approve")
        self.assertEqual((self.root / "original.txt").read_text(), "original")
        self.invoke("edit", "new.txt", "--source", "patch.txt", "--approve")
        entries = self.invoke("checkpoints").stdout.splitlines()
        self.assertEqual(len(entries), 3)
        created = next(item for item in entries if "new.txt" in
                       (self.root / ".kirat" / "checkpoints" / (item + ".json")).read_text())
        self.invoke("restore", created, "--approve")
        self.assertFalse((self.root / "new.txt").exists())

    def test_repair_preview_never_publishes(self):
        self.write("calc.py", "result = 0\n")
        self.write("check.py", "from calc import result\nassert result == 42\n")
        self.configure(commands={"check": [sys.executable, "check.py"]})
        with model_server([], lambda _: "result = 42\n") as port:
            result = self.invoke("repair", "fix result", "--write", "calc.py",
                                 "--read", "check.py", "--test", "check", "--preview",
                                 "--port", port, "--model", "ok", "--approve")
        self.assertIn("+result = 42", result.stdout)
        self.assertEqual((self.root / "calc.py").read_text(), "result = 0\n")
        self.assertEqual(self.invoke("checkpoints").stdout, "")

    def test_inspect_discloses_names_without_launch_or_arguments(self):
        marker = "from pathlib import Path; Path('started').touch()"
        argv = [sys.executable, "-c", marker]
        self.configure(commands={"verify": argv}, hooks={"before-run": argv},
                       mcp={"local": argv}, helpers={"review": {"instruction": "private fixture"}})
        result = self.invoke("inspect")
        report = json.loads(result.stdout)
        self.assertEqual(report["commands"], ["verify"])
        self.assertEqual(report["hooks"], ["before-run"])
        self.assertEqual(report["mcp_servers"], ["local"])
        self.assertEqual(report["helpers"], ["review"])
        self.assertNotIn("private fixture", result.stdout)
        self.assertFalse((self.root / "started").exists())

    def test_reviewed_proposal_rechecks_applies_and_checkpoints(self):
        self.write("calc.py", "result = 0\n")
        self.write("check.py", "from calc import result\nassert result == 42\nprint('check passed')\n")
        command = [sys.executable, "check.py"]
        self.configure(commands={"check": command})
        requests = []
        with model_server(requests, lambda _: "result = 42\n") as port:
            preview = self.invoke("repair", "--write", "calc.py", "--read", "check.py",
                                  "--test", "check", "--proposal", "--approve", "--port", port,
                                  "--model", "ok", "--", "-Fix result")
        self.assertIn("+result = 42", preview.stdout)
        self.assertIn("check passed", preview.stdout)
        proposal = preview.stdout.strip().splitlines()[-1].split()[-1]
        self.assertEqual(len(proposal), 64)
        self.assertEqual((self.root / "calc.py").read_text(), "result = 0\n")
        self.assertFalse(self.invoke("checkpoints").stdout.strip())
        self.invoke("apply-proposal", proposal, success=False)
        self.write("calc.py", "later edit")
        self.assertIn("Repair input changed", self.invoke(
            "apply-proposal", proposal, "--approve", success=False).stderr)
        self.write("calc.py", "result = 0\n")
        self.configure(commands={"check": [sys.executable, "-c", "pass"]})
        self.assertIn("configuration changed", self.invoke(
            "apply-proposal", proposal, "--approve", success=False).stderr)
        self.configure(commands={"check": command})
        saved = self.root / ".kirat" / "proposals" / (proposal + ".json")
        document = saved.read_text()
        saved.write_text(document + " ")
        self.assertIn("reviewed ID", self.invoke(
            "apply-proposal", proposal, "--approve", success=False).stderr)
        saved.write_text(document)
        result = self.invoke("apply-proposal", proposal, "--approve")
        self.assertIn("Recheck check: exit 0", result.stdout)
        self.assertIn("check passed", result.stdout)
        self.assertEqual((self.root / "calc.py").read_text(), "result = 42\n")
        self.assertEqual(len(requests), 1)
        self.invoke("restore", self.invoke("checkpoints").stdout.strip(), "--approve")
        self.assertEqual((self.root / "calc.py").read_text(), "result = 0\n")

    def test_exhausted_models_do_not_save_a_turn(self):
        requests = []
        with model_server(requests) as port:
            result = self.invoke("ask", "test", "--port", port, "--model", "missing", success=False)
        self.assertIn("All configured models failed", result.stderr)
        self.assertEqual(self.invoke("chats").stdout, "")

    def test_helper_attachment_scope_and_isolation(self):
        requests = []
        self.configure(helpers={"reviewer": {"instruction": "Review only", "files": ["patch.txt"]}})
        with model_server(requests) as port:
            base = ("helper", "reviewer", "review", "--port", port, "--model", "ok")
            result = self.invoke(*base, "--attach", "original.txt", success=False)
            self.assertIn("outside this helper's scope", result.stderr)
            self.invoke(*base, "--attach", "patch.txt")
        self.assertEqual(len(requests), 1)
        self.assertIn("Review only", requests[0]["messages"][0]["content"])
        self.assertFalse((self.root / ".kirat").exists())

    def test_repair_retries_from_test_evidence_and_changes_only_target(self):
        self.write("calc.py", "result = 0\n")
        check = "from calc import result\nassert result == 42, f'got {result}'\n"
        self.write("check.py", check)
        self.configure(commands={"check": [sys.executable, "check.py"]})
        requests = []

        def respond(body):
            return "result = 41\n" if len(requests) == 1 else "```python\nresult = 42\n```"

        with model_server(requests, respond) as port:
            command = ("repair", "fix result", "--write", "calc.py", "--read", "check.py",
                       "--test", "check", "--port", port, "--model", "ok")
            self.assertIn("--approve", self.invoke(*command, success=False).stderr)
            self.assertEqual(requests, [])
            self.assertEqual((self.root / "calc.py").read_text(), "result = 0\n")
            result = self.invoke(*command, "--approve")
        self.assertIn("Baseline check: exit 1", result.stdout)
        self.assertIn("Candidate 1 check: exit 1", result.stdout)
        self.assertIn("Candidate 2 check: exit 0", result.stdout)
        evidence = json.loads(requests[1]["messages"][-1]["content"])
        self.assertIn("got 41", evidence["test_output"])
        self.assertEqual((self.root / "calc.py").read_text(), "result = 42\n")
        self.assertEqual((self.root / "check.py").read_text(), check)

    def test_project_repair_stages_retries_and_guards_changes(self):
        (self.root / "src").mkdir()
        self.write("src/a.py", "a = 0\n")
        self.write("src/b.py", "b = 0\n")
        check = "from src.a import a\nfrom src.b import b\nassert a == b == 2\n"
        self.write("check.py", check)
        command = {"verify": [sys.executable, "check.py"]}
        command_args = ("repair", "Make both values equal two", "--scope", "src/*.py",
                        "--read", "check.py", "--test", "verify", "--rounds", "3",
                        "--approve", "--model", "ok")
        requests = []
        answers = [
            {"check.py": "pass"},
            {"src/a.py": "a = 1\n", "src/b.py": "b = 2\n"},
            {"src/a.py": "a = 2\n", "src/b.py": "b = 2\n"},
        ]
        self.configure(commands=command)
        with model_server(requests, lambda _: json.dumps(answers[len(requests) - 1])) as port:
            result = self.invoke(*command_args, "--port", port)
        self.assertIn("Candidate 1: no usable edit", result.stdout)
        self.assertIn("Candidate 2 verify: exit 1", result.stdout)
        self.assertIn("Candidate 3 verify: exit 0", result.stdout)
        self.assertIn("AssertionError", requests[-1]["messages"][-1]["content"])
        self.assertEqual((self.root / "check.py").read_text(), check)
        self.assertEqual((self.root / "src/b.py").read_text(), "b = 2\n")
        checkpoint = self.invoke("checkpoints").stdout.strip()
        self.invoke("restore", checkpoint, "--approve")
        self.assertEqual((self.root / "src/a.py").read_text(), "a = 0\n")
        self.assertEqual((self.root / "src/b.py").read_text(), "b = 0\n")
        self.assertEqual((self.root / "check.py").read_text(), check)


        self.write("src/a.py", "a = 0\n")
        self.write("src/b.py", "b = 0\n")
        self.configure(commands=command, hooks={
            "before-edit": [sys.executable, "-c",
                            "from pathlib import Path; Path('src/b.py').write_text('b = 9')"],
        })
        with model_server([], lambda _: json.dumps(answers[-1])) as port:
            result = self.invoke(*command_args, "--port", port, success=False)
        self.assertIn("Repair input changed: src/b.py", result.stderr)
        self.assertEqual((self.root / "src/a.py").read_text(), "a = 0\n")
        self.assertEqual((self.root / "src/b.py").read_text(), "b = 9")

    def test_repair_exhaustion_leaves_project_intact(self):
        self.write("calc.py", "result = 0\n")
        self.write("check.py", "from calc import result\nassert result == 42\n")
        self.configure(commands={"check": [sys.executable, "check.py"]})
        with model_server([], lambda body: "result = 41\n") as port:
            result = self.invoke("repair", "fix result", "--write", "calc.py",
                                 "--read", "check.py", "--test", "check", "--rounds", "1",
                                 "--port", port, "--model", "ok", "--approve", success=False)
        self.assertIn("no candidate passed", result.stderr)
        self.assertEqual((self.root / "calc.py").read_text(), "result = 0\n")

    def test_mcp_permission_listing_and_call(self):
        self.configure(mcp={"local": [sys.executable, str(MCP)]})
        self.invoke("mcp", "local", "list", success=False)
        self.assertFalse((self.root / "mcp-started").exists())
        tools = json.loads(self.invoke("mcp", "local", "list", "--approve").stdout)
        self.assertEqual(tools["tools"][0]["name"], "echo")
        result = self.invoke("mcp", "local", "call", "echo", "--approve",
                             "--arguments", '{"text": "synthetic"}')
        self.assertEqual(json.loads(result.stdout)["content"][0]["text"], "synthetic")


if __name__ == "__main__":
    unittest.main()
