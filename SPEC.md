# Kirat CLI CLI specification

- **Chat.** `ask` stores successful prompt and answer pairs per project and chat name in `.kirat`. It keeps up to twelve turns under a 256 KiB storage cap. A per-chat advisory lock serializes cooperating CLI calls, and atomic replacement protects the stored file during writes. `chats` enumerates saved chats and `history` emits JSON.
- **Attachments.** Each model call accepts up to four explicitly selected UTF-8 project files of at most 32 KiB each. Raw attachment bodies are sent with that request. Saved turns contain the typed prompt and answer.
- **Model failover.** Attempts follow the explicit model order, with a maximum of three distinct models. The per-attempt wall-time budget defaults to 90 seconds and is configurable from 1 to 120 seconds. HTTP, protocol, empty response and timeout failures advance to the next model. Exhaustion exits with an error. A timed-out server may continue inference.
- **Edits.** `edit` requires `--approve` and an existing UTF-8 source file up to 256 KiB. It atomically replaces or creates the target in an existing directory and preserves the permission bits of an existing target. Direct path checks reject escapes, symlinks present at validation, Git metadata and chat state. This assumes a trusted local project without concurrent hostile filesystem changes.
- **Terminal and hooks.** `run` requires `--approve` and selects a named argument array from the project config. The CLI invokes no shell implicitly. Approved edit and run commands invoke their configured pre-hook if present. Hook failure aborts the main operation. Each command or hook gets a 30-second timeout and a minimal inherited environment. POSIX cleanup targets the process group. Windows cleanup targets the direct child. Approval covers the configured hook and the requested action. These controls govern CLI invocation. There is no OS sandbox or protection against a child deliberately escaping its process group.
- **Helpers.** `helper` uses a configured role and explicit file scope. It makes a fresh text-only model call without reading or saving a chat. General chat also produces text only. Models have no execution interface.
- **MCP.** Approved `mcp SERVER list` and `mcp SERVER call TOOL` each start a configured stdio JSON-RPC server, negotiate version `2024-11-05` and make one tool request in a 15-second session budget. Listing accepts a pagination cursor. Call output stays separate from model prompts. Remote transports, resources, sampling and MCP authentication are outside this version.
- **Repair loop.** `repair` requires `--approve`, one existing write target, up to four additional UTF-8 inputs, and one configured test name. Each file fits within 8 KiB. The baseline must fail. Each of one to three rounds sends the scoped files, previous candidate and first 8 KiB of combined test output to the same loopback model interface. Each check runs in a fresh directory containing the selected files and uses the existing terminal timeout. A before-run hook executes in that directory. A before-edit hook executes in the actual project before the final write. The CLI checks for changes to the staged candidate and to the original scoped inputs. A successful check permits one atomic file replacement. No OS sandbox, interactive approval prompts, arbitrary model-selected commands or multi-file commit are included.

## Public workflow evidence

The capability comparison uses Anthropic's published documentation and a REA process capture of the public `claude --help` output. The help flags corroborate directory scope, tool permissions, MCP configuration and session resumption as distinct capabilities. Kirat CLI exposes explicit per-invocation paths and approvals, a separate MCP command and named chat histories. The second REA capture verifies that an unapproved Kirat CLI repair exits with status 1. The [scenarios and capture summary](evidence/README.md) record the exact inputs and observed results. Neither capture tests Claude model behavior or establishes permission parity.

## Scoped multi-file repair

Use repeatable --scope in place of --write. Up to four relative nonrecursive filename globs select a maximum of eight existing editable files. Supply one to four read-only test or support inputs. Inputs are capped at 64 KiB per file and 128 KiB total (the `FILE_LIMIT` and `TOTAL_LIMIT` constants in `kirat.py`). The single-file `--write` repair keeps its 8 KiB per file limit. The model returns complete replacements keyed by discovered paths. Invalid, out-of-scope and failing proposals consume an attempt. Three candidates are tried by default, at most five (`--rounds`).

A fresh stage receives the selected files and the same operator-approved command for baseline and candidates. Kirat checks that hooks and tests leave staged inputs unchanged. After a passing test, Kirat verifies the scope and original file contents under an advisory lock shared by cooperating multi-file commits. Each file is replaced atomically. On an error, Kirat attempts to restore earlier writes still matching what it wrote and reports conflicts. The replacement sequence is not a filesystem transaction. A process crash or outside edit between checks and writes may still require recovery. Staging does not provide OS sandboxing.

## File blocks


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
