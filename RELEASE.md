# Seva Bots invocation and release materials

Invoke Kirat on the host running Ollama. Keep source scope, check selection and approval with the operator. Example arguments after the Python interpreter:

    ["/path/to/kirat.py","--root","/path/to/trusted-checkout","repair",
     "Fix the price calculation and display format","--scope","src/*.py",
     "--read","check.py","--test","verify","--rounds","3","--approve"]

Pass the user task as one argument. Inspect the diff and independently rerun the approved check. This invocation contract is ready for integration. Native Seva Bots configuration is pending.

## GitHub and website download copy

**Kirat CLI 1.0.0** is an MIT-licensed local coding assistant for small, scoped repairs. Describe a bug, select editable sources, and give it an existing check. Kirat checks a staged copy, retries unsuccessful proposals and applies passing changes. The source ZIP includes launchers, dependency notices and reproducible examples. Version 0.8.1 was exercised on macOS with synthetic local model responses. Earlier repair inference used Ollama and Qwen2.5 Coder 7B.

Use this source tree as the GitHub repository contents and link kirat-cli-source-v1.0.0.zip from the download page. Linux and Windows launchers await live testing. No publication was performed.
