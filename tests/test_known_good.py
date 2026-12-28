"""Test compare_with_known_good without a cluster, against the real files in k8s/base."""

import copy

import pytest
import yaml
from kubernetes.client import ApiException

from responder.tools.known_good import KNOWN_GOOD_FOLDER, compare_with_known_good


def load(name):
    return yaml.safe_load((KNOWN_GOOD_FOLDER / name).read_text(encoding="utf-8"))


class FakeCluster:
    """Starts with the same settings as Git. Each test then breaks one thing."""

    def __init__(self):
        self.deployment = copy.deepcopy(load("deployment.yaml"))
        self.config_map = copy.deepcopy(load("configmap.yaml"))

    @property
    def container(self):
        return self.deployment["spec"]["template"]["spec"]["containers"][0]

    def answer(self, value):
        if isinstance(value, Exception):
            raise value
        return value

    def read_namespaced_deployment(self, name, namespace, **_):
        return self.answer(self.deployment)

    def read_namespaced_config_map(self, name, namespace, **_):
        return self.answer(self.config_map)


@pytest.fixture
def cluster():
    return FakeCluster()


def compare(cluster):
    results = compare_with_known_good(apps=cluster, core=cluster)
    return {result.object: result for result in results}


def test_healthy_app_has_no_differences(cluster):
    results = compare(cluster)
    assert set(results) == {"ConfigMap/checkout-api", "Deployment/checkout-api"}
    assert all(result.found and result.differences == [] for result in results.values())


def test_deleted_setting_is_found(cluster):
    del cluster.config_map["data"]
    assert compare(cluster)["ConfigMap/checkout-api"].differences == [
        "data.PAYMENT_URL: http://payments.example -> (not set)"
    ]


def test_extra_setting_is_found(cluster):
    cluster.config_map["data"]["DEBUG"] = "true"
    assert compare(cluster)["ConfigMap/checkout-api"].differences == [
        "data.DEBUG: (not set) -> true"
    ]


def test_lower_memory_limit_is_found(cluster):
    cluster.container["resources"]["limits"]["memory"] = "128Mi"
    [line] = compare(cluster)["Deployment/checkout-api"].differences
    assert line.endswith("resources.limits.memory: 512Mi -> 128Mi")


def test_wrong_image_is_found(cluster):
    cluster.container["image"] = "checkout-api:9.9-missing"
    [line] = compare(cluster)["Deployment/checkout-api"].differences
    assert line.endswith("image: checkout-api:2.4 -> checkout-api:9.9-missing")


def test_defaults_added_by_kubernetes_are_ignored(cluster):
    cluster.deployment["spec"]["progressDeadlineSeconds"] = 600
    cluster.container["terminationMessagePath"] = "/dev/termination-log"
    assert compare(cluster)["Deployment/checkout-api"].differences == []


def test_deleted_object_is_reported(cluster):
    cluster.config_map = ApiException(status=404)
    assert compare(cluster)["ConfigMap/checkout-api"].found is False


def test_refused_permission_is_not_reported_as_deleted(cluster):
    cluster.config_map = ApiException(status=403)
    with pytest.raises(ApiException):
        compare(cluster)
