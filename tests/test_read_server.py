"""Test the MCP read server without a cluster or a network."""

import asyncio

import pytest
from kubernetes.client import ApiException
from mcp.shared.memory import create_connected_server_and_client_session

from responder.tools import events, logs, pods
from responder.tools.read_server import server


def ask(question):
    """Connect a client to the server inside this program and ask one thing."""

    async def run():
        async with create_connected_server_and_client_session(server) as session:
            return await question(session)

    return asyncio.run(run())


def call(name, **arguments):
    return ask(lambda session: session.call_tool(name, arguments))


@pytest.fixture
def tools():
    return ask(lambda session: session.list_tools()).tools


def test_only_the_five_read_tools_are_offered(tools):
    assert {tool.name for tool in tools} == {
        "get_pods",
        "get_logs",
        "get_events",
        "get_rollout_history",
        "compare_with_known_good",
    }
    assert all(tool.annotations.readOnlyHint for tool in tools)


def test_every_tool_is_explained_to_the_ai(tools):
    assert all(tool.description for tool in tools)


def test_an_agent_cannot_choose_the_namespace(tools):
    assert all("namespace" not in tool.inputSchema["properties"] for tool in tools)


def test_get_pods_returns_the_facts(monkeypatch):
    pod = pods.PodInfo(name="checkout-api-1", status="Running", ready=True, restarts=1)
    monkeypatch.setattr(pods, "get_pods", lambda: [pod])
    result = call("get_pods")
    assert not result.isError
    assert result.structuredContent["pods"][0]["name"] == "checkout-api-1"


def test_get_logs_passes_the_pod_name(monkeypatch):
    monkeypatch.setattr(
        logs, "get_logs", lambda pod: logs.PodLogs(pod=pod, current=["ready"], previous=None)
    )
    assert call("get_logs", pod="checkout-api-1").structuredContent["pod"] == "checkout-api-1"


def test_an_empty_answer_is_still_visible(monkeypatch):
    monkeypatch.setattr(events, "get_events", lambda: [])
    [block] = call("get_events").content
    assert "events" in block.text


def test_kubernetes_errors_are_short_and_marked_as_errors(monkeypatch):
    def fail(pod):
        raise ApiException(status=404, reason="Not Found")

    monkeypatch.setattr(logs, "get_logs", fail)
    result = call("get_logs", pod="wrong-name")
    assert result.isError
    assert result.content[0].text.endswith("Kubernetes answered 404 Not Found")
