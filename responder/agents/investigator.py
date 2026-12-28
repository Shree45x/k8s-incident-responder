"""The Investigator: uses the read tools to find the cause of an incident.

Start the read server first, then: python -m responder.agents.investigator
"""

import asyncio

from langchain.agents import create_agent
from langchain.agents.middleware import wrap_tool_call
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage

from responder.agents.model import get_model
from responder.agents.prompts import INVESTIGATOR
from responder.agents.read_tools import load_read_tools

MAX_STEPS = 25

@wrap_tool_call
async def reject_invented_inputs(request, handler):
    """Refuse a call with inputs the tool does not have.

    The AI once "called" get_logs with log lines it had made up, then used
    them as proof.
    """
    invented = set(request.tool_call["args"]) - set(request.tool.args)
    if invented:
        return ToolMessage(
            f"Refused: this tool has no input named {', '.join(sorted(invented))}. "
            "Those values are not evidence. Call the tool again with only its real inputs.",
            tool_call_id=request.tool_call["id"],
            name=request.tool_call["name"],
            status="error",
        )
    return await handler(request)
@wrap_tool_call
async def plain_text(request, handler):
    """Send each tool result to the AI as simple text, without extra fields."""
    message = await handler(request)
    return message.model_copy(update={"content": message.text})


async def investigate(alert: str) -> list[BaseMessage]:
    """Let the AI call tools until it can answer. Return the whole conversation."""
    agent = create_agent(
        get_model(),
        await load_read_tools(),
        system_prompt=INVESTIGATOR,
        middleware=[reject_invented_inputs, plain_text],
    )
    result = await agent.ainvoke(
        {"messages": [{"role": "user", "content": alert}]},
        {"recursion_limit": MAX_STEPS},
    )
    return result["messages"]


async def main() -> None:
    messages = await investigate("Alert: checkout-api in the shop namespace may have a problem.")
    replies = [message for message in messages if isinstance(message, AIMessage)]
    for reply in replies:
        for call in reply.tool_calls:
            print("Tool:", call["name"], call["args"])
    print("\n" + replies[-1].text)
    print("\nAI requests:", len(replies))
    print("Tokens:", sum(reply.usage_metadata["total_tokens"] for reply in replies))


if __name__ == "__main__":
    asyncio.run(main())