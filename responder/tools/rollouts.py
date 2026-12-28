"""Read tool: the versions of a Deployment and what changed in each one.

Plain Python, no AI. It only reads and never changes the cluster.
Try it by hand: python -m responder.tools.rollouts
"""

from datetime import datetime

from kubernetes import client, config
from pydantic import BaseModel

from responder.tools.diff import diff

MAX_REVISIONS = 5
REVISION = "deployment.kubernetes.io/revision"
OLD_REVISIONS = "deployment.kubernetes.io/revision-history"


class RevisionInfo(BaseModel):
    revision: int
    current: bool  # True only for the newest version. The others are history
    created_at: datetime | None  # None: an old version was used again, so no time is stored
    image: str
    changes: list[str] | None  # None: the version before it is no longer kept
    # After a rollback, Kubernetes gives the old version a new number.
    # Only the new number can be used for the next rollback.
    renumbered_to: int | None = None


def belongs_to(replica_set: client.V1ReplicaSet, deployment: str) -> bool:
    owners = replica_set.metadata.owner_references or []
    return any(owner.kind == "Deployment" and owner.name == deployment for owner in owners)


def settings(replica_set: client.V1ReplicaSet) -> dict:
    """Return the pod settings of one version as a plain dictionary."""
    template = client.ApiClient().sanitize_for_serialization(replica_set.spec.template)
    # Kubernetes adds this label itself, and it is different in every version.
    template["metadata"].get("labels", {}).pop("pod-template-hash", None)
    return template


def get_rollout_history(
    deployment: str = "checkout-api",
    namespace: str = "shop",
    api: client.AppsV1Api | None = None,
) -> list[RevisionInfo]:
    """Return the newest versions of a Deployment, oldest first. The last one is live."""
    if api is None:
        config.load_config()  # your kubeconfig on a laptop, the service account in a pod
        api = client.AppsV1Api()

    # Kubernetes keeps one ReplicaSet for each version. A version that was used
    # more than once has several numbers, so list every number it ever had.
    versions = {}
    for replica_set in api.list_namespaced_replica_set(namespace, _request_timeout=10).items:
        notes = replica_set.metadata.annotations or {}
        if belongs_to(replica_set, deployment) and REVISION in notes:
            old = [int(number) for number in notes.get(OLD_REVISIONS, "").split(",") if number]
            newest = int(notes[REVISION])
            for number in [*old, newest]:
                versions[number] = (replica_set, min([*old, newest]), newest)

    history = []
    for number in sorted(versions):
        replica_set, first, newest = versions[number]
        before = versions.get(number - 1)
        history.append(
            RevisionInfo(
                revision=number,
                current=number == max(versions),
                created_at=replica_set.metadata.creation_timestamp if number == first else None,
                image=replica_set.spec.template.spec.containers[0].image,
                changes=diff(settings(before[0]), settings(replica_set)) if before else None,
                renumbered_to=newest if newest != number else None,
            )
        )
    return history[-MAX_REVISIONS:]


if __name__ == "__main__":
    for info in get_rollout_history():
        print(info.model_dump_json(indent=2))
