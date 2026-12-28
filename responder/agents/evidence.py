"""Check that the AI's evidence is real. Plain Python, no AI."""

import re

from langchain_core.messages import BaseMessage, ToolMessage

from responder.schemas import Evidence


def simplify(text: str) -> str:
    """Keep only letters, digits and _, so different quotes or spaces do not matter."""
    return re.sub(r"\W+", "", text).lower()


def real_results(messages: list[BaseMessage]) -> dict[str, str]:
    """Collect what each tool really returned. What the AI wrote itself is never proof."""
    results: dict[str, str] = {}
    for message in messages:
        if isinstance(message, ToolMessage) and message.status != "error":
            results[message.name] = results.get(message.name, "") + "\n" + message.text
    return results


def find_invented(evidence: list[Evidence], messages: list[BaseMessage]) -> list[Evidence]:
    """Return the evidence whose quote is not in any result from the tool it names."""
    results = real_results(messages)
    invented = []
    for item in evidence:
        quote = simplify(item.quote)
        if not quote or quote not in simplify(results.get(item.source, "")):
            invented.append(item)
    return invented