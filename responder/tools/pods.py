"""Read tool: the state of every pod, the first thing to check in an incident.

Plain Python, no AI. It only reads and never changes the cluster.
Try it by hand: python -m responder.tools.pods
"""

from kubernetes import client, config
from pydantic import BaseModel


class PodInfo(BaseModel):
    name: str
    status: str  # such as "Running" or "ImagePullBackOff"
    ready: bool
    restarts: int
    last_exit_reason: str | None = None  # such as "OOMKilled"
    last_exit_code: int | None = None


def summarize_pod(pod: client.V1Pod) -> PodInfo:
    """Keep only the facts an agent needs. Our pods have one container each."""
    name = pod.metadata.name
    # "Terminating" is not a phase. A deletion time is the only sign of it.
    status = "Terminating" if pod.metadata.deletion_timestamp else pod.status.phase

    if not pod.status.container_statuses:  # not placed on a node yet
        return PodInfo(name=name, status=status, ready=False, restarts=0)

    container = pod.status.container_statuses[0]
    now, before = container.state, container.last_state

    # The phase stays "Pending" or "Running" during a fault. The real reason,
    # such as CrashLoopBackOff, is on the container.
    if status != "Terminating" and now and (now.waiting or now.terminated):
        status = (now.waiting or now.terminated).reason or status

    # How the container ended: just now, or before the last restart.
    ended = (now and now.terminated) or (before and before.terminated)
    return PodInfo(
        name=name,
        status=status,
        ready=container.ready,
        restarts=container.restart_count,
        last_exit_reason=ended.reason if ended else None,
        last_exit_code=ended.exit_code if ended else None,
    )


def get_pods(namespace: str = "shop", api: client.CoreV1Api | None = None) -> list[PodInfo]:
    """Return the state of every pod in the namespace."""
    if api is None:
        config.load_config()  # your kubeconfig on a laptop, the service account in a pod
        api = client.CoreV1Api()
    pods = api.list_namespaced_pod(namespace, _request_timeout=10)
    return [summarize_pod(pod) for pod in pods.items]


if __name__ == "__main__":
    for info in get_pods():
        print(info.model_dump_json(indent=2))
