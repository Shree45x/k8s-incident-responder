"""Test the Investigator's safety checks, without an AI."""

import asyncio
from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage, ToolMessage

from responder.agents import investigator
from responder.schemas import Evidence, Hypothesis

MADE_UP = "Missing required environment variable DATABASE_URL"
MESSAGES = [
    ToolMessage('{"pods": [{"last_exit_reason": "OOMKilled"}]}', name="get_pods", tool_call_id="1"),
    AIMessage("", tool_calls=[{"name": "get_logs", "args": {"previous": [MADE_UP]}, "id": "2"}]),
    ToolMessage("Refused", name="get_logs", tool_call_id="2", status="error"),
]


def answer(source, quote):
    evidence = [Evidence(source=source, quote=quote)]
    return Hypothesis(cause="out_of_memory", explanation="Test.", evidence=evidence)


GOOD = answer("get_pods", "last_exit_reason: OOMKilled")
INVENTED = answer("get_logs", MADE_UP)


class FakeModel:
    """Gives prepared answers and remembers every question."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.questions = []

    def with_structured_output(self, *_, **__):
        return self

    async def ainvoke(self, question):
        self.questions.append(str(question))
        return self.answers.pop(0)


def conclude(monkeypatch, *answers):
    model = FakeModel(*answers)
    monkeypatch.setattr(investigator, "get_model", lambda: model)
    return model, lambda: asyncio.run(investigator.conclude("Alert", MESSAGES))


def test_the_ai_never_sees_its_own_invented_lines(monkeypatch):
    model, run = conclude(monkeypatch, GOOD)
    assert run() == GOOD
    assert "OOMKilled" in model.questions[0]
    assert MADE_UP not in model.questions[0]


def test_invented_evidence_gets_one_retry(monkeypatch):
    model, run = conclude(monkeypatch, INVENTED, GOOD)
    assert run() == GOOD
    assert len(model.questions) == 2


def test_invented_evidence_twice_is_refused(monkeypatch):
    _, run = conclude(monkeypatch, INVENTED, INVENTED)
    with pytest.raises(ValueError, match="real evidence"):
        run()


def call_get_logs(**inputs):
    request = SimpleNamespace(
        tool_call={"name": "get_logs", "args": inputs, "id": "1"},
        tool=SimpleNamespace(args={"pod": {"type": "string"}}),
    )

    async def run_the_tool(_):
        return ToolMessage("real log lines", name="get_logs", tool_call_id="1")

    guard = investigator.reject_invented_inputs
    return asyncio.run(guard.awrap_tool_call(request, run_the_tool))


def test_a_correct_call_reaches_the_tool():
    assert call_get_logs(pod="checkout-api-1").text == "real log lines"


def test_a_call_with_invented_inputs_is_refused():
    result = call_get_logs(pod="checkout-api-1", previous=[MADE_UP])
    assert result.status == "error"
    assert MADE_UP not in result.text