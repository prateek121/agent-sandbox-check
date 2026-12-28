# Agent Sandbox Check

Use `python3 agent_sandbox_check.py example.json` for a synthetic offline check.
Expect exit 1 and a single `host_bind[0]` finding. For a trusted, already
rendered Compose JSON file, use `python3 agent_sandbox_check.py --compose FILE`.
Exit 0 means no findings in the supplied settings, 1 requires review, and 2
means invalid input or a command error. Never treat an error as a pass.

Keep raw evidence local. Avoid printing or uploading environment variables,
host paths, commands, service names and other identifiers. Only review supplied
data. Do not execute container workloads or resolve untrusted Compose files.

Run `python3 -m unittest discover -v` and `python3 benchmark.py` before proposing
changes. Preserve the JSON and exit code contracts. Use synthetic fixtures only.

## Local MCP

Use the absolute path to `agent-sandbox-check-mcp` and the operator's arguments from `mcp.example.json`. Supply absolute input paths as separate arguments. Call `review_agent_sandbox` with no arguments. Never substitute a different input to obtain a pass.

If the operator uses `uvx`, supply `--from`, `agent-sandbox-check[mcp]==1.1.0` and `agent-sandbox-check-mcp` as three arguments before the configured inputs. The first run may download dependencies. For offline use, prefer the installed executable.

Check the tool result even when the server exits 0. If startup fails, the result is missing, `isError` is true, or `structuredContent.review_required` is absent or non-boolean, report an incomplete review. Otherwise report `review_required`. Report the flagged count and whether the findings list was truncated.
