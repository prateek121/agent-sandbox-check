"""Read-only local MCP server. Operators choose all inputs at launch."""
import argparse
import json
from pathlib import Path
from typing import Any

from agent_sandbox_check import review_document


def summary(args):
    rows = review_document(json.loads(args.export.read_bytes()), compose=args.compose)
    flagged = [row for row in rows if row["findings"]]
    return {"checked": len(rows), "flagged": len(flagged), "findings": flagged[:50],
            "truncated": len(flagged) > 50, "review_required": bool(flagged)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export", type=Path)
    parser.add_argument("--compose", action="store_true")
    args = parser.parse_args()
    try:
        from mcp.server.fastmcp import FastMCP
        from mcp.types import ToolAnnotations
    except ImportError:
        parser.error("Install the mcp extra with Python 3.10 or newer")

    server = FastMCP("agent-sandbox-check")

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False,
                                             idempotentHint=True, openWorldHint=False))
    def review_agent_sandbox() -> dict[str, Any]:
        """Review configured Docker JSON. Return indexed policy findings for up to 50 flagged entries."""
        try:
            return summary(args)
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            raise ValueError("Check the configured inputs locally with agent-sandbox-check") from None

    server.run(transport="stdio")
