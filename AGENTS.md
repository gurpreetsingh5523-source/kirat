# Working on Kirat CLI

Use Python 3.9 or newer. Keep the command compatible with macOS, Linux and Windows. Run `python3 -m unittest discover -s tests -v` before committing. The suite uses temporary projects, a synthetic loopback model endpoint, and a synthetic MCP process. Keep fixtures free of personal data, credentials and paid services.

Model replies, attachments and MCP responses are untrusted data. Keep execution behind direct operator commands. Changes to path checks, subprocess handling or model fallback should preserve the behavior exercised by the CLI tests.
