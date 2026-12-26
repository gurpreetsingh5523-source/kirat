# Kirat CLI

Kirat CLI is a local coding CLI. It sends prompts to an Ollama-compatible API on loopback. The CLI uses the Python standard library and defaults to the locally installed `qwen2.5-coder:7b` model. The CLI targets macOS, Linux and Windows. This bundle was exercised on macOS. Run the examples from a project directory and replace `/path/to/kirat-cli` with the extracted source path.

```sh
/path/to/kirat-cli/kirat.py ask --chat refactor --attach src/example.py "Explain this module"
/path/to/kirat-cli/kirat.py ask --chat refactor "Suggest a smaller API"
/path/to/kirat-cli/kirat.py chats
/path/to/kirat-cli/kirat.py history refactor
/path/to/kirat-cli/kirat.py edit src/example.py --source candidate.py --approve
/path/to/kirat-cli/kirat.py run tests --approve
/path/to/kirat-cli/kirat.py helper reviewer --attach src/example.py "Review this file"
/path/to/kirat-cli/kirat.py mcp local list --approve
/path/to/kirat-cli/kirat.py mcp local call echo --arguments '{"text":"sample"}' --approve
```

Pass `--root /path/to/project` before the subcommand to select a project without changing directories. Start Ollama and install a local model before using `ask` or `helper`. Repeat `--model` up to three times to override the configured sequence for one call.

Create `kirat.json` in the project root for optional settings. This example uses sample paths. Configure a local MCP server you trust before running the MCP examples.

```json
{
  "models": ["qwen2.5-coder:7b"],
  "commands": {"tests": ["python3", "-m", "unittest", "discover"]},
  "helpers": {"reviewer": {"instruction": "Review readability and correctness.", "files": ["src/example.py"]}},
  "hooks": {"before-edit": ["/usr/bin/true"], "before-run": ["/usr/bin/true"]},
  "mcp": {"local": ["python3", "path/to/your_mcp_server.py"]}
}
```

Review the project configuration and scripts before approving a command. Subprocesses run with your OS permissions and can access files and the network as your user. Chat output can repeat attachment content. Saved chat files are local plaintext.

## Model-driven repair

Name one editable file, the other files needed by your check, and one configured test command. For example, if the configuration maps `verify` to `["python3", "check.py"]`:

```sh
./kirat.py --root /path/to/project repair 'Fix the square calculation' \
  --write math_tools.py --read check.py --test verify --rounds 2 --approve
```

Kirat CLI confirms that the original fails the check, asks the local model for a replacement, then tests the candidate in a fresh temporary directory. It feeds a failed candidate and the test output into the next attempt. It updates the original project file only after a passing check. Include every required project dependency using `--read`.

Approval covers running the configured test and its hook against generated code, and applying a candidate that passes. Use this with a disposable or independently sandboxed project when running unfamiliar generated code. Temporary staging leaves normal test artifacts outside the original project. Test subprocesses still have your OS access.

See [PARITY.md](PARITY.md) for the capability comparison and runtime boundaries.

## OpenCode with the same local model

OpenCode is a separate CLI. The verification used `opencode-ai@1.19.6` with an empty home and configuration directory, and this `opencode.json` in a disposable project:

```json
{
  "enabled_providers": ["local-ollama"],
  "permission": {"*": "deny"},
  "provider": {
    "local-ollama": {
      "npm": "@ai-sdk/openai-compatible",
      "name": "Local Ollama",
      "options": {"baseURL": "http://127.0.0.1:11434/v1"},
      "models": {"qwen2.5-coder:7b": {"name":"Qwen2.5 Coder 7B"}}
    }
  }
}
```

With Ollama running and that model installed, run this from the disposable project:

```sh
opencode run --format json --model local-ollama/qwen2.5-coder:7b \
  'Do not use tools. What does sum([2, 3]) return in Python? Reply with just the number.'
```

The tested run returned `5` with a reported inference cost of zero and no account sign-in. This uses the configuration format tested with 1.19.6. See [OpenCode's model documentation](https://opencode.ai/docs/models/) for current releases.

## Portable launchers

Extract the source ZIP and use Python 3.9 or newer. Run `./kirat --help` on macOS or Linux, or `kirat.cmd --help` in Windows Command Prompt. `python kirat.py --help` also works where the Python 3 executable is named `python`. Ollama and the model are installed separately. On Windows use a direct executable such as `python` in named command arrays. Keep the old `super_singh.py` beside `kirat.py` if you use the original command. Kirat prefers `kirat.json` and existing `.kirat` state, with fallback to the legacy config and chat directory.

Kirat is a terminal tool. It has no native mobile app or browser UI. A phone or browser terminal can invoke it on a desktop host through an independently configured remote terminal. Ollama still runs on the host. That access method was not tested here.

## Local HTTP API

Use `kirat serve` for loopback health checks and stateless model prompts. See [API.md](API.md) for the contract and examples.

## NVIDIA Build

See [NVIDIA.md](NVIDIA.md) for optional hosted GLM inference and the OpenCode example.

## Scoped multi-file repair

Use repair with --scope to discover editable sources and test proposals. See the [quick start](README.md).

## File blocks

A repair answer can create files (`+++ NEW FILE: path` ... `+++ END`) and delete files (`--- DELETE FILE: path`) inside `--scope`, with the same checks, preview, checkpoint and undo as edits. A new file is refused if it exists; a delete is refused if the file is missing or outside scope.

```
kirat repair "add the missing helper" --scope 'app/*.py' --read check.py --test verify --approve --preview
```

## Context grow (related files added after a failed round)

When a repair round fails (an edit block says `text not found in X`, no usable edit, or the check fails with an import or file error naming a project file), Kirat itself adds **one** related file as extra read-only input for the next round. It never runs anything and the model gets no shell. A related file is one named in the error, one that the editable file imports, or one that imports it (Python and relative JS/TS imports). It must be a plain UTF-8 text file inside the project root, not a symlink, dotfile or operator config, and it must still fit the existing input caps (`FILE_LIMIT` per file, `TOTAL_LIMIT` in total). At most 3 files are added per repair. Kirat prints one line, for example:

```
Added read-only context: core/limits.py (imported by core/engine.py)
```

Turn it off with `--no-grow`:

```
kirat repair "clamp must respect the limit" --scope 'core/engine.py' --read check.py --test verify --approve --no-grow
```

## Plan checklist

The model is asked for up to three short plan lines before its edit blocks. Kirat prints them as a running checklist after each repair round:

```
Plan:
  [ ] 1. set X in a.py
```

`[x]` means the check passed and the files the step names changed (a step naming no file counts once anything changed); everything else is `[ ]`. It is display only: nothing is written to disk because of it. With no plan in the answer, nothing is printed. Hide it with `--quiet-plan`:

```
kirat repair "fix it" --scope 'src/*.py' --read check.py --test verify --approve --quiet-plan
```
