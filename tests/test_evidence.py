"""The AI may only quote what a tool really returned."""

import pytest
from langchain_core.messages import AIMessage, ToolMessage

from responder.agents.evidence import find_invented
from responder.schemas import Evidence

POD = '{"pods": [{"restarts": 1, "last_exit_reason": "OOMKilled", "last_exit_code": 137}]}'
MADE_UP = "Missing required environment variable DATABASE_URL"

MESSAGES = [
    ToolMessage(POD, name="get_pods", tool_call_id="1"),
    # The real mistake of 28 December 2026: log lines invented as tool inputs.
    AIMessage(
        "",
        tool_calls=[{"name": "get_logs", "args": {"pod": "a", "previous": [MADE_UP]}, "id": "2"}],
    ),
    ToolMessage("Refused: no input named previous", name="get_logs", tool_call_id="2", status="error"),
]


@pytest.mark.parametrize(
    "quote",
    [
        '"last_exit_reason": "OOMKilled"',
        "last_exit_reason: OOMKilled, last_exit_code: 137",
        "restarts: 1",
    ],
)
def test_real_quotes_are_accepted(quote):
    assert find_invented([Evidence(source="get_pods", quote=quote)], MESSAGES) == []


@pytest.mark.parametrize(
    ("source", "quote"),
    [
        ("get_logs", MADE_UP),  # the AI wrote this itself
        ("get_logs", "no input named previous"),  # an error is not evidence
        ("get_events", "OOMKilled"),  # a real quote, but from another tool
        ("get_pods", "last_exit_code: 255"),  # a wrong number
        ("get_pods", ""),  # an empty quote proves nothing
        ("get_pods", "[]"),
    ],
)
def test_invented_quotes_are_found(source, quote):
    item = Evidence(source=source, quote=quote)
    assert find_invented([item], MESSAGES) == [item]