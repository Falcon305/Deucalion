import os

from mcp.server.mcpserver import MCPServer

from access import directory, identify
from sandbox import scoped

server = MCPServer("Deucalion")


@server.tool()
def evidence(incident: int, source: str) -> dict:
    """Read one captured observation by its ID."""
    member = identify(os.getenv("DEUCALION_MCP_KEY"), directory())
    if member is None or member.role == "alerts":
        return {"error": "Source unavailable"}
    with scoped(member.workspace) as db:
        row = db.execute(
            "SELECT report FROM incident WHERE id=%s", (incident,)
        ).fetchone()
    if row and row["report"]:
        for item in row["report"]["evidence"] + row["report"].get("context", []):
            if item["id"] == source:
                return item
    return {"error": "Source unavailable"}


if __name__ == "__main__":
    server.run()
