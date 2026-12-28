"""Call the running read server the way an agent will.

First start the server in another terminal: python -m responder.tools.read_server
"""

import asyncio

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

URL = "http://127.0.0.1:8001/mcp"


async def main() -> None:
    async with streamable_http_client(URL) as (read, write, _), ClientSession(read, write) as session:
        await session.initialize()
        tools = (await session.list_tools()).tools
        print("Tools:", ", ".join(tool.name for tool in tools))
        for name in ("get_pods", "compare_with_known_good"):
            result = await session.call_tool(name)
            print(f"\n{name} ({'ERROR' if result.isError else 'ok'})")
            print(result.content[0].text)


if __name__ == "__main__":
    asyncio.run(main())
