# Kirat local HTTP API

Start Ollama with a local model installed, then run:

```sh
python3 kirat.py serve --model qwen2.5-coder:7b
curl --fail http://127.0.0.1:8765/health
curl --fail http://127.0.0.1:8765/ask -H 'Content-Type: application/json' \
  --data '{"prompt":"What is 2 + 2? Reply with just the number."}'
```

On Windows use `py -3 kirat.py serve` or `kirat.cmd serve`. Stop the service with Ctrl+C. The HTTP listener always binds to IPv4 loopback. Use `--listen-port` to change its port or set it to zero for a dynamically assigned port printed at startup. `--port` selects the local Ollama port. Repeat `--model` for up to three distinct fallback models, or set them in the project's `kirat.json`. `--timeout` is the per-model attempt budget in seconds and defaults to 30.

| Request | Success |
|---|---|
| `GET /health` | `200 {"status":"ok"}`. Checks the API process only. |
| `POST /ask` | `200 {"answer":"..."}`. Accepts one nonblank string field named `prompt`. |

Send UTF-8 JSON with a single Content-Length, a body of at most 16 KiB and a prompt of at most 4 KiB in UTF-8. Requests with an invalid host or browser-origin headers are rejected with 403. The service sends no CORS permission headers. Other application errors include 400 for invalid requests, 404 for unknown routes, 405 for a known route with the wrong supported method, 408 for an incomplete or timed-out body, 413 for a large body, 415 for a wrong media type, and 502 for exhausted model attempts.

This is a direct-client API. It does not expose project files, command execution, saved chats or repair operations. Kirat does not save API prompts or answers. Each request is processed in sequence, so a model call can delay a health check. Any local process can call the API. Loopback and browser checks do not authenticate local programs. Keep it on loopback and avoid forwarding it through a proxy or tunnel.

Use `--nvidia-build` to opt the API into hosted GLM inference with local fallback. See [NVIDIA.md](NVIDIA.md).
