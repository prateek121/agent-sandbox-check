"""Exercise one installed MCP server as its configured synthetic input changes."""
import asyncio
import json
from pathlib import Path
import shutil
import tempfile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def check(client, required):
    """None means the input cannot be evaluated. A boolean expects a valid review."""
    response = await client.call_tool("review_agent_sandbox", {})
    assert "PRIVATE-MARKER" not in str(response)
    if required is None:
        assert response.isError is True
        assert response.structuredContent is None
        return
    assert response.isError is False
    data = response.structuredContent
    assert data == json.loads(response.content[0].text)
    assert data["review_required"] is required
    return data


def fixtures(compose):
    if compose:
        service = {"user": "10001", "read_only": True, "cap_drop": ["ALL"], "network_mode": "none"}
        document = {"services": {"PRIVATE-MARKER": service}}
        clean = json.dumps(document)
        service["post_start"] = [{"command": ["PRIVATE-MARKER"], "privileged": True}]
        return clean, json.dumps(document), "post_start[0].privileged"

    example = Path(__file__).with_name("example.json").read_text(encoding="utf-8")
    clean = json.loads(example)
    clean[0]["Mounts"] = []
    return json.dumps(clean), example, "host_bind[0]"


async def exercise(folder, compose):
    target = folder / "PRIVATE-MARKER.json"
    args = ["--compose", str(target)] if compose else [str(target)]
    command = shutil.which("agent-sandbox-check-mcp")
    if command is None:
        raise RuntimeError("Install agent-sandbox-check[mcp] and activate the environment")
    params = StdioServerParameters(command=str(Path(command).absolute()), args=args, cwd=folder)
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as client:
            await client.initialize()
            tools = (await client.list_tools()).tools
            assert len(tools) == 1 and tools[0].name == "review_agent_sandbox"
            assert tools[0].annotations.readOnlyHint
            assert not tools[0].inputSchema.get("properties")

            await check(client, None)  # Missing file at startup.
            clean, example, expected = fixtures(compose)
            target.write_text(clean, encoding="utf-8")
            report = await check(client, False)
            assert report["checked"] == 1 and report["flagged"] == 0
            assert report["findings"] == []

            # A bad update must never reuse the preceding clean result.
            target.write_text("{", encoding="utf-8")
            await check(client, None)
            target.write_text(example, encoding="utf-8")
            report = await check(client, True)
            assert report["checked"] == report["flagged"] == 1
            assert report["findings"][0]["findings"] == [expected]
            print(report)


if __name__ == "__main__":
    for compose in (False, True):
        with tempfile.TemporaryDirectory(prefix="MCP smoke ") as tmp:
            asyncio.run(exercise(Path(tmp).resolve(), compose))
