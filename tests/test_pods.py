"""Test get_pods without a cluster, using the pod states seen in Phase 1."""

from datetime import datetime, timezone
from types import SimpleNamespace

from kubernetes import client

from responder.tools.pods import get_pods


def waiting(reason):
    return client.V1ContainerState(waiting=client.V1ContainerStateWaiting(reason=reason))


def terminated(reason, exit_code):
    return client.V1ContainerState(
        terminated=client.V1ContainerStateTerminated(reason=reason, exit_code=exit_code)
    )


RUNNING = client.V1ContainerState(running=client.V1ContainerStateRunning())


def make_pod(phase="Running", state=None, last_state=None, ready=False, restarts=0, deleted=None):
    container = client.V1ContainerStatus(
        name="checkout-api",
        image="checkout-api:2.4",
        image_id="",
        ready=ready,
        restart_count=restarts,
        state=state,
        last_state=last_state,
    )
    return client.V1Pod(
        metadata=client.V1ObjectMeta(name="checkout-api-1", deletion_timestamp=deleted),
        status=client.V1PodStatus(phase=phase, container_statuses=[container] if state else None),
    )


class FakeApi:
    """Stands in for the cluster and remembers which namespace was asked for."""

    def __init__(self, *pods):
        self.pods = list(pods)
        self.namespace = None

    def list_namespaced_pod(self, namespace, **_):
        self.namespace = namespace
        return SimpleNamespace(items=self.pods)


def read_one(pod):
    [info] = get_pods(api=FakeApi(pod))
    return info


def test_healthy_pod():
    info = read_one(make_pod(state=RUNNING, ready=True))
    assert (info.status, info.ready, info.restarts) == ("Running", True, 0)
    assert info.last_exit_reason is None


def test_out_of_memory_shows_the_reason_after_the_restart():
    info = read_one(make_pod(state=RUNNING, last_state=terminated("OOMKilled", 137), restarts=1))
    assert (info.status, info.restarts) == ("Running", 1)
    assert (info.last_exit_reason, info.last_exit_code) == ("OOMKilled", 137)


def test_wrong_image_shows_the_container_reason_not_pending():
    info = read_one(make_pod(phase="Pending", state=waiting("ImagePullBackOff")))
    assert info.status == "ImagePullBackOff"
    assert info.last_exit_reason is None


def test_missing_setting_shows_crash_loop_and_exit_code():
    info = read_one(
        make_pod(state=waiting("CrashLoopBackOff"), last_state=terminated("Error", 1), restarts=2)
    )
    assert info.status == "CrashLoopBackOff"
    assert (info.last_exit_reason, info.last_exit_code) == ("Error", 1)


def test_pod_that_just_died_and_has_not_restarted_yet():
    info = read_one(make_pod(state=terminated("OOMKilled", 137)))
    assert (info.status, info.last_exit_code) == ("OOMKilled", 137)


def test_pod_without_containers_yet():
    info = read_one(make_pod(phase="Pending"))
    assert (info.status, info.ready, info.restarts) == ("Pending", False, 0)


def test_deleted_pod_is_terminating():
    info = read_one(make_pod(state=RUNNING, deleted=datetime.now(timezone.utc)))
    assert info.status == "Terminating"


def test_reads_the_shop_namespace_by_default():
    api = FakeApi()
    assert get_pods(api=api) == []
    assert api.namespace == "shop"
