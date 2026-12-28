"""MCP read server: gives AI agents the read tools, and nothing else.

MCP (Model Context Protocol) is a standard way to offer tools to an AI.
Start it: python -m responder.tools.read_server

The text under each tool is not a normal comment. The AI reads it to decide
which tool to use, so it is part of the prompt.
"""

import functools

from kubernetes.client import ApiException
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations

from responder.tools import events, known_good, logs, pods, rollouts

# 127.0.0.1 means only this computer can connect.
server = FastMCP("read-server", host="127.0.0.1", port=8001, stateless_http=True)


def read_tool(function):
    """Offer a function as a read-only tool, with short errors."""

    @functools.wraps(function)
    def with_short_errors(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except ApiException as error:
            # The full error has pages of headers that help nobody.
            raise ToolError(f"Kubernetes answered {error.status} {error.reason}") from error

    return server.tool(annotations=ToolAnnotations(readOnlyHint=True))(with_short_errors)


# No tool has a namespace setting, so an agent cannot look outside "shop".
# Each answer has a name, such as {"events": []}, so an empty list is still visible.


@read_tool
def get_pods() -> dict[str, list[pods.PodInfo]]:
    """Get the status, restart count and last exit reason of every pod. Start here."""
    return {"pods": pods.get_pods()}


@read_tool
def get_logs(pod: str) -> logs.PodLogs:
    """Get the last log lines of one pod. Use a pod name from get_pods.

    "previous" is the container that ran before the last restart. After a crash,
    the error is often only there. null means there is no such log. An empty list
    means the log held only passed health checks, which are left out.
    """
    return logs.get_logs(pod)


@read_tool
def get_events() -> dict[str, list[events.EventInfo]]:
    """Get recent Kubernetes events, oldest first, such as failed image pulls.

    Kubernetes deletes events after about an hour, so an empty list does not
    prove that nothing happened.
    """
    return {"events": events.get_events()}


@read_tool
def get_rollout_history(deployment: str = "checkout-api") -> dict[str, list[rollouts.RevisionInfo]]:
    """Get the last versions of a Deployment and what changed in each one.

    The last version is live. If only "restartedAt" changed, it was a restart
    with the same settings. ConfigMap changes are not shown here.
    """
    return {"revisions": rollouts.get_rollout_history(deployment)}


@read_tool
def compare_with_known_good() -> dict[str, list[known_good.Comparison]]:
    """Compare the live settings with the correct ones kept in Git.

    Each difference is "path: known good -> live". This is the only tool that
    shows a changed or deleted ConfigMap setting.
    """
    return {"comparisons": known_good.compare_with_known_good()}


if __name__ == "__main__":
    server.run(transport="streamable-http")
