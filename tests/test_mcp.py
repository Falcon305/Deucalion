import asyncio
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def test_read_only_adapter():
    asyncio.run(check_adapter())


async def check_adapter():
    params = StdioServerParameters(
        command=sys.executable,
        args=["diagnostics.py"],
        env={
            k: os.environ[k]
            for k in ("DATABASE_URL", "DEUCALION_ACCESS_FILE", "DEUCALION_MCP_KEY")
            if k in os.environ
        },
    )
    async with stdio_client(params) as streams:
        async with ClientSession(*streams) as session:
            await session.initialize()
            assert [tool.name for tool in (await session.list_tools()).tools] == [
                "evidence"
            ]
            result = await session.call_tool(
                "evidence", {"incident": -1, "source": "metric"}
            )
            assert "Source unavailable" in result.content[0].text
