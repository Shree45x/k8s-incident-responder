"""Test get_rollout_history without a cluster."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from kubernetes import client

from responder.tools.rollouts import MAX_REVISIONS, get_rollout_history

START = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
MEMORY = "spec.containers.checkout-api.resources.limits.memory"


def version(revision, old="", image="checkout-api:2.4", memory="512Mi", restarted=None, owner="checkout-api"):
    notes = {"deployment.kubernetes.io/revision": str(revision)}
    if old:
        notes["deployment.kubernetes.io/revision-history"] = old
    container = client.V1Container(
        name="checkout-api",
        image=image,
        resources=client.V1ResourceRequirements(limits={"memory": memory}),
    )
    return client.V1ReplicaSet(
        metadata=client.V1ObjectMeta(
            annotations=notes,
            creation_timestamp=START + timedelta(minutes=revision),
            owner_references=[
                client.V1OwnerReference(api_version="apps/v1", kind="Deployment", name=owner, uid="1")
            ],
        ),
        spec=client.V1ReplicaSetSpec(
            selector=client.V1LabelSelector(),
            template=client.V1PodTemplateSpec(
                metadata=client.V1ObjectMeta(
                    labels={"app": "checkout-api", "pod-template-hash": f"hash{revision}"},
                    annotations={"restartedAt": restarted} if restarted else None,
                ),
                spec=client.V1PodSpec(containers=[container]),
            ),
        ),
    )


class FakeApi:
    def __init__(self, *versions):
        self.versions = list(versions)

    def list_namespaced_replica_set(self, namespace, **_):
        return SimpleNamespace(items=self.versions)


def test_shows_the_memory_change():
    first, second = get_rollout_history(api=FakeApi(version(2, memory="128Mi"), version(1)))
    assert first.changes is None
    assert second.changes == [f"{MEMORY}: 512Mi -> 128Mi"]


def test_shows_the_image_change():
    history = get_rollout_history(api=FakeApi(version(1), version(2, image="checkout-api:9.9-missing")))
    assert history[-1].image == "checkout-api:9.9-missing"
    assert len(history[-1].changes) == 1


def test_restart_alone_shows_that_no_setting_changed():
    history = get_rollout_history(api=FakeApi(version(1), version(2, restarted="today")))
    assert history[-1].changes == ["metadata.annotations.restartedAt: (not set) -> today"]


def test_rollback_keeps_the_full_story():
    # 1 was good, 2 was bad, then a rollback turned version 1 into version 3.
    api = FakeApi(version(3, old="1"), version(2, memory="128Mi"))
    first, bad, live = get_rollout_history(api=api)
    assert (first.revision, first.renumbered_to) == (1, 3)
    assert bad.changes == [f"{MEMORY}: 512Mi -> 128Mi"]
    assert live.changes == [f"{MEMORY}: 128Mi -> 512Mi"]
    assert (live.revision, live.renumbered_to, live.created_at) == (3, None, None)


def test_a_gap_in_the_history_is_not_compared():
    history = get_rollout_history(api=FakeApi(version(1), version(3, memory="128Mi")))
    assert history[-1].changes is None


def test_other_deployments_are_ignored():
    history = get_rollout_history(api=FakeApi(version(1), version(2, owner="payments")))
    assert [info.revision for info in history] == [1]


def test_only_the_newest_versions_are_returned():
    api = FakeApi(*[version(number) for number in range(1, 9)])
    history = get_rollout_history(api=api)
    assert len(history) == MAX_REVISIONS
    assert history[-1].revision == 8
    assert history[0].changes == []
    
def test_only_the_newest_version_is_current():
    api = FakeApi(version(3, old="1"), version(2, image="checkout-api:9.9-missing"))
    assert [info.current for info in get_rollout_history(api=api)] == [False, False, True]    
