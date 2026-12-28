"""Test get_events without a cluster."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from kubernetes import client

from responder.tools.events import MAX_EVENTS, get_events

START = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)


def make_event(minute=0, reason="Failed", message="", type="Warning", **fields):
    fields.setdefault("last_timestamp", START + timedelta(minutes=minute))
    return client.CoreV1Event(
        metadata=client.V1ObjectMeta(name="event", creation_timestamp=START),
        involved_object=client.V1ObjectReference(kind="Pod", name="checkout-api-1"),
        type=type,
        reason=reason,
        message=message,
        **fields,
    )


class FakeApi:
    def __init__(self, *events):
        self.events = list(events)
        self.namespace = None

    def list_namespaced_event(self, namespace, **_):
        self.namespace = namespace
        return SimpleNamespace(items=self.events)


def test_wrong_image_event_keeps_the_useful_message():
    message = 'Failed to pull image "checkout-api:9.9-missing": pull access denied'
    [info] = get_events(api=FakeApi(make_event(message=message, count=3)))
    assert (info.type, info.reason, info.count) == ("Warning", "Failed", 3)
    assert info.object == "Pod/checkout-api-1"
    assert info.message == message


def test_events_are_sorted_with_the_newest_last():
    api = FakeApi(make_event(5, "Third"), make_event(1, "First"), make_event(3, "Second"))
    assert [info.reason for info in get_events(api=api)] == ["First", "Second", "Third"]


def test_only_the_newest_events_are_kept():
    events = [make_event(minute, str(minute)) for minute in range(MAX_EVENTS + 5)]
    found = get_events(api=FakeApi(*events))
    assert len(found) == MAX_EVENTS
    assert found[0].reason == "5"


def test_normal_events_are_kept():
    [info] = get_events(api=FakeApi(make_event(reason="SandboxChanged", type="Normal")))
    assert info.reason == "SandboxChanged"


def test_time_is_found_when_the_usual_field_is_empty():
    seen = START + timedelta(minutes=9)
    [from_event_time] = get_events(api=FakeApi(make_event(last_timestamp=None, event_time=seen)))
    [from_creation] = get_events(api=FakeApi(make_event(last_timestamp=None)))
    assert from_event_time.last_seen == seen
    assert from_creation.last_seen == START


def test_secrets_are_hidden_and_long_messages_are_cut():
    [info] = get_events(api=FakeApi(make_event(message="token=hunter2 " + "x" * 900)))
    assert "hunter2" not in info.message
    assert len(info.message) == 500


def test_no_events_in_shop_gives_an_empty_list():
    api = FakeApi()
    assert get_events(api=api) == []
    assert api.namespace == "shop"
