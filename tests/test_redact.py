"""Secrets must be hidden, and useful error text must survive."""

import pytest

from responder.tools.redact import redact


@pytest.mark.parametrize(
    "line",
    [
        "DB_PASSWORD=hunter2",
        "password: hunter2",
        "password=hunter2,extra",
        '{"api_key": "hunter2", "user": "shree"}',
        '{"password":"my \\"hunter2\\" phrase"}',
        '"{\\"password\\":\\"hunter2\\"}"',
        "GET /pay?token=hunter2&id=5",
        "Authorization: Bearer hunter2abc",
        "connecting to postgres://shop:hunter2@db:5432/shop",
        "connecting to redis://:hunter2@cache:6379",
    ],
)
def test_secrets_are_hidden(line):
    result = redact(line)
    assert "hunter2" not in result
    assert "[hidden]" in result


@pytest.mark.parametrize(
    "line",
    [
        "RuntimeError: PAYMENT_URL is missing",
        "RuntimeError: DB_PASSWORD is missing",
        "KeyError: 'API_KEY'",
        "database connection timeout",
        "basic authentication failed",
        "Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)",
    ],
)
def test_useful_errors_are_not_changed(line):
    assert redact(line) == line
