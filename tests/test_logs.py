"""Test get_logs without a cluster."""

from types import SimpleNamespace

import pytest
from kubernetes.client import ApiException

from responder.tools.logs import MAX_LINES, READ_LINES, get_logs


class FakeApi:
    """Holds one answer for each container: some log text, or an error."""

    def __init__(self, current, previous):
        self.answers = {False: current, True: previous}
        self.calls = []

    def read_namespaced_pod_log(self, name, namespace, previous, **options):
        self.calls.append((name, namespace, previous, options["tail_lines"]))
        answer = self.answers[previous]
        if isinstance(answer, Exception):
            raise answer
        return SimpleNamespace(data=answer)


NO_LOG = ApiException(status=400)


def test_healthy_pod_has_no_previous_log():
    logs = get_logs("checkout-api-1", api=FakeApi(b"started\nready\n", NO_LOG))
    assert logs.current == ["started", "ready"]
    assert logs.previous is None


def test_missing_setting_error_is_in_the_previous_log():
    crash = b"RuntimeError: PAYMENT_URL is missing\n"
    logs = get_logs("checkout-api-1", api=FakeApi(b"", crash))
    assert logs.previous == ["RuntimeError: PAYMENT_URL is missing"]


def test_wrong_image_has_no_logs_at_all():
    logs = get_logs("checkout-api-1", api=FakeApi(NO_LOG, NO_LOG))
    assert logs.current is None
    assert logs.previous is None


@pytest.mark.parametrize("status", [403, 404])
def test_other_errors_are_not_reported_as_no_logs(status):
    with pytest.raises(ApiException):
        get_logs("checkout-api-1", api=FakeApi(ApiException(status=status), NO_LOG))


def test_secret_at_the_cut_point_is_still_hidden():
    line = b"x" * 280 + b" postgres://shop:hunter2hunter2@db"
    [result] = get_logs("checkout-api-1", api=FakeApi(line, NO_LOG)).current
    assert "hunter2" not in result
    assert result.endswith("[cut]")


def test_passed_health_checks_do_not_push_out_the_real_error():
    passed = b'INFO: 10.244.0.1:48248 - "GET /health HTTP/1.1" 200 OK\n'
    failed = b'INFO: 10.244.0.1:48249 - "GET /health HTTP/1.1" 500 Internal Server Error\n'
    log = b"database connection timeout\n" + failed + passed * 200
    logs = get_logs("checkout-api-1", api=FakeApi(log, NO_LOG))
    assert logs.current == ["database connection timeout", failed.decode().strip()]


def test_only_the_last_useful_lines_are_returned():
    log = "\n".join(f"line {number}" for number in range(MAX_LINES + 10)).encode()
    logs = get_logs("checkout-api-1", api=FakeApi(log, NO_LOG))
    assert len(logs.current) == MAX_LINES
    assert logs.current[-1] == f"line {MAX_LINES + 9}"


def test_asks_for_the_last_lines_of_both_containers_in_shop():
    api = FakeApi(b"", b"")
    get_logs("checkout-api-1", api=api)
    assert api.calls == [
        ("checkout-api-1", "shop", False, READ_LINES),
        ("checkout-api-1", "shop", True, READ_LINES),
    ]
