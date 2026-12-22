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

For local MCP use `agent-sandbox-check-mcp` with the operator configuration in `mcp.example.json`. Call `review_agent_sandbox` with no arguments. Report `review_required` and the returned counts. Treat missing or invalid inputs as errors. Never substitute a different input to obtain a pass.
