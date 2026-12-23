"""Tests for author request decision validation."""

import pytest

from ctc_engine.services.author_request_validation import (
    AuthorRequestDecision,
    Decision,
    parse_decision,
)

pytestmark = pytest.mark.unit


def test_approval() -> None:
    assert parse_decision({"decision": "approve"}) == AuthorRequestDecision(Decision.APPROVE)
    assert parse_decision({"decision": "approve", "reason": None}) == AuthorRequestDecision(
        Decision.APPROVE
    )


def test_rejection_with_trimmed_reason() -> None:
    assert parse_decision({"decision": "reject", "reason": "  Nema dovoljno podataka. "}) == (
        AuthorRequestDecision(Decision.REJECT, "Nema dovoljno podataka.")
    )


@pytest.mark.parametrize(
    "payload",
    [
        None,
        [],
        {},
        {"decision": "maybe"},
        {"decision": "approve", "reason": "Ne treba razlog."},
        {"decision": "reject"},
        {"decision": "reject", "reason": ""},
        {"decision": "reject", "reason": "   "},
        {"decision": "reject", "reason": 42},
        {"decision": "reject", "reason": "a" * 1001},
        {"decision": "reject", "reason": "bad\x00byte"},
        {"decision": "approve", "role": "admin"},
        {"decision": "approve", "user_id": "x"},
    ],
)
def test_invalid_decision(payload: object) -> None:
    assert parse_decision(payload) is None
