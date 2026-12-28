"""List the differences between two sets of Kubernetes settings."""

from responder.tools.redact import HIDDEN, redact


def flatten(value, path: str = "") -> dict[str, object]:
    """Turn nested settings into one flat list, such as {"spec.replicas": 1}."""
    if isinstance(value, dict):
        children = value.items()
    elif isinstance(value, list):
        # Use the item's name when it has one: "containers.checkout-api", not "containers.0".
        children = [
            (item["name"] if isinstance(item, dict) and "name" in item else index, item)
            for index, item in enumerate(value)
        ]
    else:
        return {path: value}
    flat = {}
    for key, child in children:
        flat.update(flatten(child, f"{path}.{key}" if path else str(key)))
    return flat


def show(path: str, value: object) -> str:
    if value is None:
        return "(not set)"
    text = f"{path}={value}"
    return HIDDEN if redact(text) != text else str(value)


def diff(old: dict, new: dict) -> list[str]:
    """Return one line for each setting that changed: "path: old -> new"."""
    before, after = flatten(old), flatten(new)
    return [
        f"{path}: {show(path, before.get(path))} -> {show(path, after.get(path))}"
        for path in sorted(before.keys() | after.keys())
        if before.get(path) != after.get(path)
    ]
