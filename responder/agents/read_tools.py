"""Get the read tools from the MCP server, ready for a LangChain agent.

Try it by hand: python -m responder.agents.read_tools
"""

import asyncio

from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient

READ_SERVER = {
    "read": {"transport": "streamable_http", "url": "http://127.0.0.1:8001/mcp"},
}


async def load_read_tools() -> list[BaseTool]:
    """Ask the server which tools it has."""
    return await MultiServerMCPClient(READ_SERVER).get_tools()


async def main() -> None:
    tools = {tool.name: tool for tool in await load_read_tools()}
    print("Tools:", ", ".join(tools))
    print(await tools["get_pods"].ainvoke({}))


if __name__ == "__main__":
    asyncio.run(main())