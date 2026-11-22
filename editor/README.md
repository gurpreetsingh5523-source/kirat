# Kirat Review for VS Code

Kirat Review runs the bundled Kirat CLI against the active file in a trusted local workspace. It needs Python 3.9+, a local Ollama installation with a model already installed, and a project `kirat.json` with an existing check. It downloads no models. Set `kirat.python` or `kirat.ollamaPort` in user settings when using a custom installation. Set your model in the project's Kirat configuration.

Example check configuration, using the appropriate Python command for your platform:

```json
{"commands":{"verify":["python3","check.py"]}}
```

1. Install the supplied VSIX using **Extensions → … → Install from VSIX**.
2. Open the target source file in a trusted workspace and save your edits. Run **Kirat: Test and Preview Repair** from the Command Palette.
3. Enter the task, the check script and any required read-only paths, then choose the configured check. Approve running the staged checks. The **Kirat Tests** output shows the baseline, candidate exit results and any output from the passing check. Review the diff in the opened editor.
4. With that diff active, run **Kirat: Approve and Apply Reviewed Repair**. Confirm the second dialog to recheck and apply the same candidate. Kirat creates a local checkpoint. The **Kirat Tests** output shows the result and the checkpoint ID.

Kirat refuses changed source files, changed check inputs, changed check or hook commands, and altered proposals. It stages and reruns the check before writing. Project tests and hooks run with your normal OS permissions. Use trusted projects and scripts. Source snapshots live under the ignored project-local Kirat state directory as plaintext JSON.

The editor extension reviews one active file at a time. Its approved proposal is bound to the active review document in the current editor session. The CLI also supports saving and applying scoped multi-file proposals using `repair --proposal --approve` and `apply-proposal ID --approve`.

For project guidance in editor repairs, first run `kirat instructions enable --approve` from the project root. Kirat reloads root AGENTS.md for each new local repair until you run `kirat instructions revoke`.
