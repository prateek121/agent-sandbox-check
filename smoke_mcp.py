"""Exercise the installed extra using an independent stdio client from this checkout."""
import asyncio
import json
from pathlib import Path
import tempfile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def exercise(args, invalid=False, expected="host_bind[0]"):
    params = StdioServerParameters(command="agent-sandbox-check-mcp", args=args)
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as client:
            await client.initialize()
            tools = (await client.list_tools()).tools
            assert len(tools) == 1 and tools[0].name == "review_agent_sandbox"
            assert tools[0].annotations.readOnlyHint
            assert not tools[0].inputSchema.get("properties")
            response = await client.call_tool(tools[0].name, {})
            assert response.isError == invalid
            assert "PRIVATE-MARKER" not in str(response)
            if not invalid:
                data = json.loads(response.content[0].text)
                assert response.structuredContent == data
                assert data["review_required"]
                assert data["findings"][0]["findings"] == [expected]
                print(data)


if __name__ == "__main__":
    inputs = ["example.json"]
    asyncio.run(exercise(inputs))
    asyncio.run(exercise(["PRIVATE-MARKER"] + inputs[1:], invalid=True))
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "rendered.json"
        service = {"user": "10001", "read_only": True, "cap_drop": ["ALL"], "network_mode": "none",
                   "post_start": [{"command": ["PRIVATE-MARKER"], "privileged": True}]}
        path.write_text(json.dumps({"services": {"PRIVATE-MARKER": service}}), encoding="utf-8")
        asyncio.run(exercise(["--compose", str(path)], expected="post_start[0].privileged"))
