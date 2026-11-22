# NVIDIA Build prototype inference

NVIDIA's Build page lists GLM 5.3 Flash as available on its free prototype endpoint, with model ID `z-ai/glm-5.3-flash`. Its current DeepSeek V4.1 Flash page marks the free endpoint deprecated. OpenRouter's exact DeepSeek V4.1 Flash listing shows per-token prices. Kirat includes the GLM route only. Checked 20 November 2026. [NVIDIA GLM](https://build.nvidia.com/z-ai/glm-5-3-flash/build) · [NVIDIA DeepSeek](https://build.nvidia.com/deepseek-ai/deepseek-v4.1-flash) · [OpenRouter DeepSeek](https://openrouter.ai/deepseek/deepseek-v4.1-flash)

Supply a designated NVIDIA Build prototype key to your process as `NVIDIA_API_KEY` through your secure credential setup. Use a synthetic smoke prompt:

```sh
./kirat ask --nvidia-build --chat nvidia-smoke 'What does len([1, 2]) return? Reply with the number.'
```

Without the flag, inference uses Ollama. With the flag, Kirat tries NVIDIA's fixed HTTPS chat URL once, then falls back to your configured local models on failure or rate limiting. Missing credentials skip the hosted attempt. Kirat sends the prompt, saved conversation context and any selected attachments to NVIDIA when opted in. Use a fresh chat and approved inputs. The named chat still saves turns locally. Repair and helper modes use local models.

The local HTTP API can also opt in using `./kirat serve --nvidia-build`. This sends eligible clients' text prompts to NVIDIA first. Its default remains local. Both modes log the selected model so a successful local fallback can be distinguished from hosted success.

## OpenCode

For the OpenCode 1.19.6 configuration format, copy [the example](examples/opencode-nvidia.json) as `opencode.json` in a fresh synthetic project. Launch with the same environment variable. The primary and small model defaults point to local Ollama. Select NVIDIA explicitly:

```sh
opencode run --model nvidia-build/z-ai/glm-5.3-flash 'What is 2 + 2? Reply with the number.'
```

The example grants no tools and lists only NVIDIA Build and Ollama. On failure, rerun with `--model local-ollama/qwen2.5-coder:7b`. The ordered automatic fallback described above belongs to Kirat. [OpenCode provider documentation](https://opencode.ai/docs/providers/)

NVIDIA determines account eligibility, quotas and service availability. Kirat has no paid partner or OpenRouter route. This release was tested with simulated NVIDIA responses, including rate limiting and a payment-required response. Authenticated NVIDIA inference is pending.
