"""Read tool: the last log lines of a pod, before and after a restart.

Plain Python, no AI. It only reads and never changes the cluster.
Try it by hand: python -m responder.tools.logs
"""

import re

from kubernetes import client, config
from pydantic import BaseModel

from responder.tools.pods import get_pods
from responder.tools.redact import redact

READ_LINES = 1000  # read more than we return, because most lines are health checks
MAX_LINES = 50
MAX_LINE_LENGTH = 300
PASSED_HEALTH_CHECK = re.compile(r'"GET /health HTTP/[\d.]+" 200')


class PodLogs(BaseModel):
    """Passed health checks are left out. Failed ones are kept."""

    pod: str
    current: list[str] | None  # None: this container never started
    previous: list[str] | None  # None: there was no container before this one


def clean(raw: bytes) -> list[str]:
    """Hide secrets first, then cut. Cutting first could split a secret and miss it."""
    lines = redact(raw.decode("utf-8", errors="replace")).splitlines()
    useful = [line for line in lines if not PASSED_HEALTH_CHECK.search(line)]
    return [
        line if len(line) <= MAX_LINE_LENGTH else line[:MAX_LINE_LENGTH] + " [cut]"
        for line in useful[-MAX_LINES:]
    ]


def read_log(api: client.CoreV1Api, pod: str, namespace: str, previous: bool) -> list[str] | None:
    try:
        response = api.read_namespaced_pod_log(
            pod,
            namespace,
            previous=previous,
            tail_lines=READ_LINES,
            _request_timeout=10,
            _preload_content=False,  # give us the raw text, not a guess at its type
        )
    except client.ApiException as error:
        if error.status == 400:  # Kubernetes says there is no such container log
            return None
        raise  # a missing pod or a refused permission must not look like "no logs"
    return clean(response.data)


def get_logs(pod: str, namespace: str = "shop", api: client.CoreV1Api | None = None) -> PodLogs:
    """Return the last lines of the current container and of the one before it."""
    if api is None:
        config.load_config()  # your kubeconfig on a laptop, the service account in a pod
        api = client.CoreV1Api()
    return PodLogs(
        pod=pod,
        current=read_log(api, pod, namespace, previous=False),
        previous=read_log(api, pod, namespace, previous=True),
    )


if __name__ == "__main__":
    for info in get_pods():
        print(get_logs(info.name).model_dump_json(indent=2))
