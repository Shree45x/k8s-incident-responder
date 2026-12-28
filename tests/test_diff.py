from responder.tools.diff import diff


def container(**fields):
    return {"spec": {"containers": [{"name": "checkout-api", **fields}]}}


def test_same_settings_have_no_differences():
    assert diff(container(image="a:1"), container(image="a:1")) == []


def test_changed_added_and_removed_settings():
    assert diff({"a": 1, "b": 2}, {"a": 5, "c": 3}) == [
        "a: 1 -> 5",
        "b: 2 -> (not set)",
        "c: (not set) -> 3",
    ]


def test_list_items_are_matched_by_name_not_by_position():
    url, mode = {"name": "URL", "value": "x"}, {"name": "MODE", "value": "y"}
    assert diff(container(env=[url, mode]), container(env=[mode, url])) == []


def test_secret_values_are_hidden_completely():
    old = container(env=[{"name": "DB_PASSWORD", "value": "hunter2 with spaces"}])
    new = container(env=[{"name": "DB_PASSWORD", "value": "swordfish"}])
    [line] = diff(old, new)
    assert line.endswith("DB_PASSWORD.value: [hidden] -> [hidden]")
