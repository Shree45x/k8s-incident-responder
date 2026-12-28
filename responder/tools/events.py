"""Read tool: what Kubernetes itself reported, such as a failed image pull.

Plain Python, no AI. It only reads and never changes the cluster.
Kubernetes deletes events after about an hour, so an empty list is normal.
Try it by hand: python -m responder.tools.events
"""

from datetime import datetime

from kubernetes import client, config
from pydantic import BaseModel

from responder.tools.redact import redact

MAX_EVENTS = 15  # every event is sent to the AI again with each request
MAX_MESSAGE_LENGTH = 500


class EventInfo(BaseModel):
    last_seen: datetime
    type: str  # "Normal" or "Warning"
    reason: str  # such as "Failed" or "ScalingReplicaSet"
    object: str  # such as "Pod/checkout-api-1"
    message: str
    count: int


def summarize_event(event: client.CoreV1Event) -> EventInfo:
    # Kubernetes stores the time in different fields, depending on who sent the event.
    last_seen = (
        (event.series and event.series.last_observed_time)
        or event.last_timestamp
        or event.event_time
        or event.metadata.creation_timestamp
    )
    return EventInfo(
        last_seen=last_seen,
        type=event.type or "Normal",
        reason=event.reason or "",
        object=f"{event.involved_object.kind}/{event.involved_object.name}",
        message=redact(event.message or "")[:MAX_MESSAGE_LENGTH],
        count=(event.series and event.series.count) or event.count or 1,
    )


def get_events(namespace: str = "shop", api: client.CoreV1Api | None = None) -> list[EventInfo]:
    """Return the newest events in the namespace, oldest first."""
    if api is None:
        config.load_config()  # your kubeconfig on a laptop, the service account in a pod
        api = client.CoreV1Api()
    events = api.list_namespaced_event(namespace, _request_timeout=10).items
    # Keep "Normal" events too: a new rollout or a node restart is only "Normal".
    return sorted(map(summarize_event, events), key=lambda event: event.last_seen)[-MAX_EVENTS:]


if __name__ == "__main__":
    found = get_events()
    for info in found:
        print(info.model_dump_json(indent=2))
    print(f"{len(found)} events")
