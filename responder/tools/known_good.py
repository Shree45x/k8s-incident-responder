"""Read tool: compare the live settings with the correct ones kept in Git.

Plain Python, no AI. It only reads and never changes the cluster.
This is the tool that finds a deleted setting: Kubernetes does not keep the
old values of a ConfigMap, so the files in k8s/base are the only record.
Try it by hand: python -m responder.tools.known_good
"""

from pathlib import Path

import yaml
from kubernetes import client, config
from pydantic import BaseModel

from responder.tools.diff import diff, flatten

KNOWN_GOOD_FOLDER = Path(__file__).parents[2] / "k8s" / "base"


class Comparison(BaseModel):
    object: str  # such as "ConfigMap/checkout-api"
    found: bool  # False: it is not in the cluster at all
    differences: list[str]  # "path: known good -> live"


def compare_deployment(good: dict, live: dict) -> list[str]:
    """Compare only the settings that our file names.

    Kubernetes fills in dozens of default values that our file does not have.
    """
    good_settings, live_settings = flatten({"spec": good["spec"]}), flatten(live)
    return diff(
        good_settings,
        {path: value for path, value in live_settings.items() if path in good_settings},
    )


def compare_config_map(good: dict, live: dict) -> list[str]:
    """Compare every key, because Kubernetes adds nothing here by itself."""
    return diff({"data": good.get("data") or {}}, {"data": live.get("data") or {}})


def compare_with_known_good(
    namespace: str = "shop",
    folder: Path = KNOWN_GOOD_FOLDER,
    apps: client.AppsV1Api | None = None,
    core: client.CoreV1Api | None = None,
) -> list[Comparison]:
    """Return the differences for each Deployment and ConfigMap kept in Git."""
    if apps is None or core is None:
        config.load_config()  # your kubeconfig on a laptop, the service account in a pod
        apps, core = client.AppsV1Api(), client.CoreV1Api()

    checks = {
        "Deployment": (apps.read_namespaced_deployment, compare_deployment),
        "ConfigMap": (core.read_namespaced_config_map, compare_config_map),
    }
    results = []
    for file in sorted(folder.glob("*.yaml")):
        for good in yaml.safe_load_all(file.read_text(encoding="utf-8")):
            if not good or good["kind"] not in checks:  # such as a Service
                continue
            read, compare = checks[good["kind"]]
            name = good["metadata"]["name"]
            label = f"{good['kind']}/{name}"
            try:
                live = read(name, namespace, _request_timeout=10)
            except client.ApiException as error:
                if error.status != 404:
                    raise  # a refused permission must not look like a deleted object
                results.append(Comparison(object=label, found=False, differences=[]))
                continue
            live = client.ApiClient().sanitize_for_serialization(live)
            results.append(Comparison(object=label, found=True, differences=compare(good, live)))
    return results


if __name__ == "__main__":
    for info in compare_with_known_good():
        print(info.model_dump_json(indent=2))
