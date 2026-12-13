from mcp.server.mcpserver import MCPServer

from sandbox import connect

server = MCPServer("Deucalion")


@server.tool()
def evidence(incident: int, source: str) -> dict:
    """Read one captured observation by its ID."""
    with connect() as db:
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
