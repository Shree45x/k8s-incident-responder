"""Data formats shared by every agent. See document 02, "Data formats".

An agent's answer must fit one of these shapes. Pydantic raises a
ValidationError when it does not, so bad data stops here.
"""

from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field


class Evidence(BaseModel):
    source: str  # tool name, such as "get_events"
    quote: str  # the exact line or number seen


class Incident(BaseModel):
    id: str
    service: str
    severity: Literal["low", "medium", "critical"]
    summary: str


class Hypothesis(BaseModel):
    cause: Literal[
        "out_of_memory",
        "bad_image",
        "missing_config",
        "external_dependency",
        "unknown",
    ]
    explanation: str
    evidence: list[Evidence] = Field(min_length=1)


class Review(BaseModel):
    verdict: Literal["accepted", "rejected"]
    reason: str
    evidence: list[Evidence]


# The only four fixes the system can propose.


class RollbackDeployment(BaseModel):
    action: Literal["rollback_deployment"]
    deployment: str
    to_revision: int


class PatchMemoryLimit(BaseModel):
    action: Literal["patch_memory_limit"]
    deployment: str
    memory_mb: int = Field(ge=64, le=1024)


class SetImage(BaseModel):
    action: Literal["set_image"]
    deployment: str
    image: str


class RestoreConfigKey(BaseModel):
    action: Literal["restore_config_key"]
    config_map: str
    key: str  # the value comes from the known-good file in Git


# Pydantic reads "action" first, then checks only the matching fix.
Fix = Annotated[
    Union[RollbackDeployment, PatchMemoryLimit, SetImage, RestoreConfigKey],
    Field(discriminator="action"),
]


class SandboxResult(BaseModel):
    passed: bool
    restarts: int
    error_rate: float


class FixPlan(BaseModel):
    fix: Fix
    reason: str
    result: SandboxResult | None = None  # empty until the sandbox test has run
