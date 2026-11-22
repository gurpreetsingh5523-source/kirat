# REA evidence

REA is [morluto/rea](https://github.com/morluto/rea). This project used its [process capture command](https://github.com/morluto/rea/blob/main/docs/guides/runtime/process-capture.md) with REA 6.10.1 and Node 24.22.1 in an isolated temporary package directory. From the project root, run `rea capture-process evidence/rea-claude-help-scenario.json --json` and `rea capture-process evidence/rea-approval-scenario.json --json` with the corresponding CLIs installed. These calls read public CLI help and test the approval gate of the earlier Super Singh release. No Claude inference, sign-in, private sessions, binary inspection, or provider registration was involved.

The included `rea-capture-summary.json` retains the exit status, observed flags or denial message, and raw capture digest for each run. It is a projection of the captured data that leaves out local paths, process IDs, and full terminal dumps. REA reported truncation, so the observations cover the listed flags and denial message only.

Ghidra is a [native-code analysis framework](https://www.nsa.gov/serve-from-netstorage/ghidra/index.html). The workflow questions were answerable from public help, documentation and this project's executable source. There was no native binary question to investigate, so Ghidra was not run.
