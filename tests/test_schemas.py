"""Check that good answers are accepted and bad answers are rejected."""

import pytest
from pydantic import ValidationError

from responder.schemas import FixPlan, Hypothesis, PatchMemoryLimit

OOM_EVIDENCE = {"source": "get_pods", "quote": "Reason: OOMKilled, Exit Code: 137"}


def test_hypothesis_with_evidence_is_accepted():
    hypothesis = Hypothesis.model_validate(
        {
            "cause": "out_of_memory",
            "explanation": "The container went over its 128Mi limit.",
            "evidence": [OOM_EVIDENCE],
        }
    )
    assert hypothesis.evidence[0].source == "get_pods"


def test_hypothesis_without_evidence_is_rejected():
    with pytest.raises(ValidationError, match="at least 1 item"):
        Hypothesis(cause="out_of_memory", explanation="A guess.", evidence=[])


def test_cause_outside_the_list_is_rejected():
    with pytest.raises(ValidationError, match="cause"):
        Hypothesis.model_validate(
            {
                "cause": "database_timeout",
                "explanation": "A log line mentions the database.",
                "evidence": [OOM_EVIDENCE],
            }
        )


def test_action_decides_the_fix_type():
    plan = FixPlan.model_validate(
        {
            "fix": {
                "action": "patch_memory_limit",
                "deployment": "checkout-api",
                "memory_mb": 512,
            },
            "reason": "Restore the known-good limit.",
        }
    )
    assert isinstance(plan.fix, PatchMemoryLimit)
    assert plan.result is None


def test_fix_outside_the_four_is_rejected():
    with pytest.raises(ValidationError, match="delete_namespace"):
        FixPlan.model_validate(
            {
                "fix": {"action": "delete_namespace", "namespace": "shop"},
                "reason": "A log line said to.",
            }
        )


@pytest.mark.parametrize("memory_mb", [63, 1025])
def test_memory_limit_outside_the_range_is_rejected(memory_mb):
    with pytest.raises(ValidationError, match="memory_mb"):
        PatchMemoryLimit(
            action="patch_memory_limit",
            deployment="checkout-api",
            memory_mb=memory_mb,
        )
