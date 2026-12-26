# Kirat CLI

## Quick start (1.0)

1. Install Python 3.9+. Nothing else to install for Kirat itself (pure standard library).
2. Pick a free brain and write a starter config in your project: `./kirat init --brain ollama` (or `local`, or `nvidia`).
   - `ollama`: install Ollama, then `ollama pull qwen2.5-coder:7b`.
   - `local`: any OpenAI-compatible server, e.g. `llama-server -m model.gguf --port 8080` (also LM Studio, MLX).
   - `nvidia`: free key from build.nvidia.com in your own shell: `export NVIDIA_API_KEY=...` (Windows: `setx NVIDIA_API_KEY ...`). The key is never written to any file.
3. Run `./kirat doctor`. It checks Python, your OS, the config and whether the brain answers, and prints a plain `Fix:` line for each problem. `--probe` sends one tiny test question.
4. `./kirat ask "What does this project do?" --attach README.md`

If a model returns no usable edit, repair now says why (no edit block, answer cut off, text not matching the file) and what to try, instead of failing silently.

Environment shortcuts: `KIRAT_API_URL`, `KIRAT_API_KEY_ENV` (the *name* of the variable holding the key) and `KIRAT_MODEL`.


Kirat is an MIT-licensed coding assistant. It uses local Ollama by default, discovers scoped project files, proposes edits across multiple files, and retries after a failed test. A subscription and native model tool calls are unnecessary.

Install Python 3.9+ and Ollama, start Ollama, and run:

    ollama pull qwen2.5-coder:7b

Extract the source archive. Use ./kirat on macOS or Linux, or kirat.cmd on Windows. In your project, add an approved check to kirat.json:

    {"commands":{"verify":["python3","check.py"]}}

From the extracted Kirat directory:

    ./kirat --root /path/to/project repair 'Fix the price calculation and display format' \
      --scope 'src/*.py' --read check.py --test verify --rounds 3 --approve

Use python or an absolute Python executable in the project configuration where appropriate. Scope only editable sources and list test scripts and dependencies as read-only inputs. Kirat stages the selected files, confirms the original fails, and applies changes after the unchanged check passes. The command and generated code execute with the current OS permissions. Use a trusted or independently sandboxed checkout.

Run the reproducible examples:

    python3 examples/project-repair-smoke.py
    python3 -m unittest discover -s tests -v

The live workflow was exercised on macOS with Qwen2.5 Coder 7B. Linux and Windows launchers are included and await live verification.

See [Seva Bots and release materials](RELEASE.md), [all features](FEATURES.md), [scope and limits](SPEC.md), and [dependency notices](NOTICE.md).

## Checkpoints, project guidance and resume

- `./kirat checkpoints` lists checkpoint IDs. Approved file edits and passing repairs record previous contents locally before writing. `./kirat restore ID --approve` verifies all affected files still match before making any changes. Restore creates its own checkpoint. Checkpoints include plain project contents encoded as Base64 and belong in the ignored local state directory.
- `./kirat instructions enable --approve` approves reading root `AGENTS.md` for local chat and repair in this project. Kirat reloads up to 8 KiB from disk for each task, including new and resumed chats. `./kirat instructions status` shows approval and `./kirat instructions revoke` stops future automatic loads. Moving or copying the project requires separate approval.
- `--project-instructions` continues to allow one request, including explicitly selected hosted routes. Persistent approval applies to local chat and repair only. Helpers and the HTTP API retain their existing scope. Guidance grants no command, edit or integration permission and is never saved automatically as an attachment in chat history. A model reply may quote guidance. Revocation does not erase earlier prompts or replies.
- `./kirat ask --resume draft "Explain the last proposal"` continues an existing named chat and rejects unknown names. `history draft` shows saved turns. Repair runs remain separate from chats.
- `repair --preview --approve` runs the existing staged acceptance check and prints a passing diff without writing the candidate. Approval is still required for executing the check.
- `./kirat inspect` outputs configured command, hook, helper and MCP server names as JSON for review or scripts. The command launches none of them and omits command arguments.

## VS Code review

Install the companion `kirat-review-0.8.1.vsix` from **Install from VSIX**. [Editor setup and review workflow](editor/README.md).

## 0.9.0 changes (2026-11-22)

- **Any OpenAI-compatible brain:** `--api-url http://127.0.0.1:8091/v1 --model gemma4-12b` (a local llama.cpp/MLX server), or a hosted API with `--api-key-env NAME`. Also `"api": {"url": ..., "key_env": ...}` in kirat.json. Ollama stays the default.
- **Room to answer:** the answer budget was 512 tokens (about 2 KB of code), so full-file rewrites were cut off and the model dropped the rest of the file while the visible test still passed. Now 4096 by default (`--max-output`), and Ollama gets a 16k context instead of its small default.
- **Edit blocks instead of whole files:** project repair asks for `SEARCH/REPLACE` blocks, so untouched code cannot be lost and big files fit. Indentation the model drops is restored; a copied folder prefix or a missing path (single editable file) is accepted; unmatched or ambiguous blocks are sent back as feedback for the next round. The old JSON full-file answer still works.
- **Files shown as plain text**, not JSON-escaped strings.
- Limits: 64 KiB per file, 128 KiB in total, up to 5 rounds, model timeout up to 600 s.

## 1.1.0 changes

- New and deleted files in project repair: `+++ NEW FILE: path` ... `+++ END` and `--- DELETE FILE: path` (only inside `--scope`, undo with `restore`).
- Context grow: after a failed round Kirat adds one related read-only file (named in the error, imported, or importing), at most 3 per repair. `--no-grow` turns it off.
- Plan checklist: the model's short plan (up to 3 steps) is shown as `[ ]`/`[x]` between rounds. `--quiet-plan` hides it. Display only, nothing is written.

## 1.0.0 changes

- `kirat doctor` and `kirat init --brain ollama|local|nvidia`.
- Plain-language reasons when a model fails or returns no usable edit; failed model calls show the cause (cannot connect, key refused, timeout), not a class name.
- NVIDIA free API through the OpenAI-compatible route for every command: `--api-url https://integrate.api.nvidia.com/v1 --api-key-env NVIDIA_API_KEY --model z-ai/glm-5.3-flash`.
- Launchers: `kirat` follows symlinks and falls back from python3 to python; `kirat.cmd` tries py, python, python3. Console output is UTF-8 on Windows.

### New and deleted files in edit blocks

Besides `SEARCH/REPLACE`, a model answer may carry two more markers (project repair with `--scope` only):

```
+++ NEW FILE: pkg/helper.py
def double(x):
    return x * 2
+++ END
--- DELETE FILE: pkg/old.py
```

- `NEW FILE` holds the whole content up to a closing `+++ END` line (a code fence around the content is removed). The path must match one of the `--scope` globs (same directory, filename pattern), must not start with a dot or name an operator config, and must not exist yet. Up to four new files and 64 KiB each. A later round may rewrite a file this repair already created; a file already on disk is refused.
- `DELETE FILE` removes one existing file that `--scope` already selected. A missing file or one outside the scope is refused.
- Both go through the same staged check, `--preview`/`--proposal`, advisory lock, atomic write and checkpoint as ordinary edits. `kirat restore <id> --approve` brings a deleted file back and removes a created one (empty folders made for it are left).
- `--preview` prints `NEW FILE: path` / `DELETE FILE: path` with a diff against `/dev/null` and writes nothing.

How to use:

```
kirat repair "app.main imports app.util, which is missing" --scope 'app/*.py' \
  --read check.py --test verify --approve --preview
```

### Context grow (related files added after a failed round)

When a repair round fails (an edit block says `text not found in X`, no usable edit, or the check fails with an import or file error naming a project file), Kirat itself adds **one** related file as extra read-only input for the next round. It never runs anything and the model gets no shell. A related file is one named in the error, one that the editable file imports, or one that imports it (Python and relative JS/TS imports). It must be a plain UTF-8 text file inside the project root, not a symlink, dotfile or operator config, and it must still fit the existing input caps (`FILE_LIMIT` per file, `TOTAL_LIMIT` in total). At most 3 files are added per repair. Kirat prints one line, for example:

```
Added read-only context: core/limits.py (imported by core/engine.py)
```

Turn it off with `--no-grow`:

```
kirat repair "clamp must respect the limit" --scope 'core/engine.py' --read check.py --test verify --approve --no-grow
```

### Plan checklist

The model is asked for up to three short plan lines before its edit blocks. Kirat prints them as a running checklist after each repair round:

```
Plan:
  [ ] 1. set X in a.py
```

`[x]` means the check passed and the files the step names changed (a step naming no file counts once anything changed); everything else is `[ ]`. It is display only: nothing is written to disk because of it. With no plan in the answer, nothing is printed. Hide it with `--quiet-plan`:

```
kirat repair "fix it" --scope 'src/*.py' --read check.py --test verify --approve --quiet-plan
```
