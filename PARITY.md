# Kirat CLI compared with Claude Code

This compares publicly documented Claude Code capabilities with the supplied Kirat CLI source.

| Capability | Claude Code | Kirat CLI |
|---|---|---|
| Read, edit, run, repair | Agent explores the codebase, coordinates edits across files and chooses tools | **Partial.** Single-file or glob-scoped multi-file repair, up to four read-only inputs, one approved test command, up to three rounds, and a passing diff preview |
| Session continuity | Interactive sessions and resumption | **Partial.** Named saved text chats, explicit resumption and JSON history. Repairs are separate bounded runs |
| Project context and memory | Project instructions, automatic memory, and a context management system | **Partial.** One-time project approval with revocation for reloading root AGENTS.md, explicit attachments and recent chat history. No automatic memory or hierarchical instructions |
| Approvals and isolation | Tool-specific rules, modes and OS sandbox options | **Partial.** Explicit approvals, staged preview, fixed command allowlist, path validation and temporary staging. Process OS permissions still apply |
| Hooks | Configurable lifecycle events and hook handlers | **Partial.** Local pre-run and pre-edit commands, with non-executing configuration inventory |
| Subagents and extensions | Subagents, skills, plugins and Agent SDK | **Partial.** Configured text-only helpers with scoped attachments. Plugin distribution, custom skills and SDK are absent |
| MCP | Server integrations and tool use in tasks | **Partial.** Operator-approved local stdio listing and calls. Models cannot invoke MCP. Remote transports and authentication are absent |
| Checkpoints | Per-tool edit tracking and rewind | **Partial.** Kirat edits and accepted repairs create local checkpoints. Approved restore refuses changed files. External editor changes are outside checkpoint coverage |
| IDE, desktop, web and collaboration | IDE, desktop, web, CI and collaboration integrations | **Partial.** VS Code review extension for one active file, tested diff approval and output, plus terminal and local text API. Desktop and hosted collaboration remain outside this release |
| Model runtime | Claude Code supports Anthropic and documented third-party provider routes | **Different runtime.** Loopback Ollama chat with bounded ordered failover and optional NVIDIA Build GLM inference. No Codex sign-in or service is required by the CLI |

Sources: [Claude Code overview](https://code.claude.com/docs/en/overview), [extensions](https://code.claude.com/docs/en/features-overview), [permissions](https://code.claude.com/docs/en/permissions), [sandboxing](https://code.claude.com/docs/en/sandboxing), [checkpointing](https://code.claude.com/docs/en/checkpointing).

## Runtime choices

The built-in runtime uses Ollama at `127.0.0.1`. With an installed model and local Ollama running, inference requires no paid endpoint. OpenCode is a separate coding CLI with documented local Ollama support. See [OpenCode model setup](https://opencode.ai/docs/models/) and [OpenCode providers](https://opencode.ai/docs/providers/).

NVIDIA Build GLM is opt-in. See [NVIDIA setup and verification limits](NVIDIA.md).
