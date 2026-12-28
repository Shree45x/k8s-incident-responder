"""Hide secrets before any text reaches an AI. Best effort, not a guarantee."""

import re

HIDDEN = "[hidden]"

# A value in quotes, or everything up to the next space.
VALUE = r"""(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\S+)"""

RULES = [
    # Authorization: Bearer abc123
    (re.compile(r"\b(bearer|basic)\s+(?=\S*[\d=])\S{8,}", re.I), rf"\1 {HIDDEN}"),
    # postgres://user:password@host
    (re.compile(r"(://[^/\s:@]*:)[^\s/]+@"), rf"\1{HIDDEN}@"),
    # DB_PASSWORD=abc, "api_key": "abc"
    (
        re.compile(
            r"((?:password|passwd|pwd|secret|token|api[_-]?key)[\w.-]{0,40}[\\\"']*\s*[=:]\s*)"
            + VALUE,
            re.I,
        ),
        rf"\1{HIDDEN}",
    ),
]


def redact(text: str) -> str:
    for pattern, replacement in RULES:
        text = pattern.sub(replacement, text)
    return text
