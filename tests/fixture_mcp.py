"""Synthetic stdio MCP server for the CLI integration test."""
import json
from pathlib import Path
import sys

Path("mcp-started").touch()
initialized = False
for line in sys.stdin:
    message = json.loads(line)
    method = message["method"]
    if method == "initialize":
        assert message["params"]["protocolVersion"] == "2024-11-05"
        result = {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}},
                  "serverInfo": {"name": "fixture", "version": "1"}}
    elif method == "notifications/initialized":
        initialized = True
        continue
    elif method == "tools/list":
        assert initialized
        result = {"tools": [{"name": "echo", "inputSchema": {"type": "object"}}]}
    elif method == "tools/call":
        assert initialized
        assert message["params"]["name"] == "echo"
        result = {"content": [{"type": "text", "text": message["params"]["arguments"]["text"]}]}
    else:
        raise ValueError(method)
    print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}), flush=True)
