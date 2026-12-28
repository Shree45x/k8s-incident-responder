"""Check that the AI's evidence is real. Plain Python, no AI."""

import re

from langchain_core.messages import BaseMessage, ToolMessage

from responder.schemas import Evidence


def simplify(text: str) -> str:
    """Keep only letters, digits and _, so different quotes or spaces do not matter."""
    return re.sub(r"\W+", "", text).lower()


def find_invented(evidence: list[Evidence], messages: list[BaseMessage]) -> list[Evidence]:
    """Return the evidence whose quote is not in any result from the tool it names."""
    results: dict[str, str] = {}
    for message in messages:
        # Only real tool results count. What the AI wrote itself is never proof.
        if isinstance(message, ToolMessage) and message.status != "error":
            results[message.name] = results.get(message.name, "") + "\n" + message.text

    invented = []
    for item in evidence:
        quote = simplify(item.quote)
        if not quote or quote not in simplify(results.get(item.source, "")):
            invented.append(item)
    return invented