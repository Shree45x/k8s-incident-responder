"""The Investigator: uses the read tools to find the cause of an incident.

Start the read server first, then: python -m responder.agents.investigator
"""
import asyncio

from langchain.agents import create_agent
from langchain.agents.middleware import wrap_tool_call
from langchain_core.callbacks import get_usage_metadata_callback
from langchain_core.messages import BaseMessage, ToolMessage

from responder.agents.evidence import find_invented, real_results
from responder.agents.model import get_model
from responder.agents.prompts import CONCLUDE, INVESTIGATOR
from responder.agents.read_tools import load_read_tools
from responder.schemas import Hypothesis

MAX_STEPS = 25
MAX_ANSWERS = 2  # the first answer and one retry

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


async def conclude(alert: str, messages: list[BaseMessage]) -> Hypothesis:
    """Stage 2: name the cause, using only what the tools really returned."""
    facts = "\n\n".join(
        f"Result of {tool}:{result}" for tool, result in real_results(messages).items()
    )
    model = get_model().with_structured_output(Hypothesis, method="json_schema", strict=True)
    question = [
        {"role": "system", "content": CONCLUDE},
        {"role": "user", "content": f"{alert}\n\n{facts}"},
    ]
    for _ in range(MAX_ANSWERS):
        hypothesis = await model.ainvoke(question)
        invented = find_invented(hypothesis.evidence, messages)
        if not invented:
            return hypothesis
        quotes = "\n".join(f"- {item.source}: {item.quote}" for item in invented)
        print(f"Refused, not in the tool results:\n{quotes}")
        question += [
            {"role": "assistant", "content": hypothesis.model_dump_json()},
            {
                "role": "user",
                "content": f"These quotes are not in the results of the tool you named:\n{quotes}\n"
                "Answer again. Copy each quote exactly.",
            },
        ]
    raise ValueError("The AI could not support its answer with real evidence.")


async def main() -> None:
    alert = "Alert: checkout-api in the shop namespace may have a problem."
    with get_usage_metadata_callback() as usage:
        messages = await investigate(alert)
        for message in messages:
            for call in getattr(message, "tool_calls", []):
                print("Tool:", call["name"], call["args"])
        hypothesis = await conclude(alert, messages)
    print(hypothesis.model_dump_json(indent=2))
    print("Tokens:", sum(model["total_tokens"] for model in usage.usage_metadata.values()))


if __name__ == "__main__":
    asyncio.run(main())