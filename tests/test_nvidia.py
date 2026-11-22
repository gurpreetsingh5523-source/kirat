from contextlib import redirect_stderr
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import kirat


class NvidiaTests(unittest.TestCase):
    def route(self, enabled, key, status=200):
        requests = []

        def send(request, timeout):
            requests.append(request)
            if request.full_url == kirat.NVIDIA_URL:
                if status != 200:
                    raise HTTPError(request.full_url, status, "synthetic", {}, None)
                return io.BytesIO(b'{"choices":[{"message":{"content":"hosted fixture"}}]}')
            if request.full_url == "http://127.0.0.1:11434/api/chat":
                return io.BytesIO(b'{"message":{"content":"local fixture"}}')
            raise OSError("Unexpected destination")

        args = SimpleNamespace(model=None, port=11434, timeout=1, nvidia_build=enabled)
        stderr = io.StringIO()
        with patch.dict(os.environ, {"NVIDIA_API_KEY": key}), redirect_stderr(stderr), patch(
            "kirat.urllib.request.build_opener", return_value=SimpleNamespace(open=send)
        ) as opener:
            answer = kirat.model_answer(args, {}, [{"role": "user", "content": "dummy prompt"}])
            for call in opener.call_args_list:
                self.assertIsInstance(call.args[1], kirat.NoRedirect)
        self.assertNotIn("dummy-token", stderr.getvalue())
        return answer, requests, stderr.getvalue()

    def test_hosted_is_opt_in_and_missing_key_stays_local(self):
        for enabled, key in [(False, "dummy-token"), (True, "")]:
            with self.subTest(enabled=enabled):
                answer, requests, _ = self.route(enabled, key)
                self.assertEqual(answer, "local fixture")
                self.assertEqual(len(requests), 1)
                self.assertIsNone(requests[0].get_header("Authorization"))

    def test_hosted_request_has_fixed_destination_and_model(self):
        answer, requests, _ = self.route(True, "dummy-token")
        self.assertEqual(answer, "hosted fixture")
        self.assertEqual(len(requests), 1)
        request = requests[0]
        self.assertEqual(request.full_url, "https://integrate.api.nvidia.com/v1/chat/completions")
        self.assertEqual(request.get_header("Authorization"), "Bearer dummy-token")
        self.assertEqual(json.loads(request.data)["model"], "z-ai/glm-5.3-flash")

    def test_rate_limit_or_payment_required_falls_back_only_to_local(self):
        for status in [429, 402, 307]:
            with self.subTest(status=status):
                answer, requests, stderr = self.route(True, "dummy-token", status)
                self.assertEqual(answer, "local fixture")
                self.assertIn(f"HTTP {status}", stderr)
                self.assertEqual([request.full_url for request in requests], [
                    kirat.NVIDIA_URL, "http://127.0.0.1:11434/api/chat",
                ])
                self.assertIsNone(requests[-1].get_header("Authorization"))

    def test_opencode_example_has_only_prototype_and_local_routes(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "opencode-nvidia.json"
        config = json.loads(path.read_text())
        self.assertEqual(config["enabled_providers"], ["local-ollama", "nvidia-build"])
        self.assertEqual(config["model"], "local-ollama/qwen2.5-coder:7b")
        nvidia = config["provider"]["nvidia-build"]
        self.assertEqual(nvidia["options"], {
            "baseURL": "https://integrate.api.nvidia.com/v1",
            "apiKey": "{env:NVIDIA_API_KEY}",
        })
        self.assertEqual(list(nvidia["models"]), [kirat.NVIDIA_MODEL])
