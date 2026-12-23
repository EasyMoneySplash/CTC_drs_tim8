"""Validation rules for administrator decisions on author requests."""

from dataclasses import dataclass
from enum import StrEnum

from ctc_engine.services.user_validation import parse_text

MAX_REJECTION_REASON_LENGTH = 1000


class Decision(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"


@dataclass(frozen=True, slots=True)
class AuthorRequestDecision:
    decision: Decision
    reason: str | None = None


def parse_decision(payload: object) -> AuthorRequestDecision | None:
    """Validate a decision; a rejection always needs a reason."""
    if not isinstance(payload, dict) or any(
        not isinstance(key, str) or key not in {"decision", "reason"} for key in payload
    ):
        return None

    decision: object = payload.get("decision")
    reason: object = payload.get("reason")

    if decision == Decision.APPROVE and reason is None:
        return AuthorRequestDecision(Decision.APPROVE)

    if decision == Decision.REJECT:
        parsed = parse_text(reason, MAX_REJECTION_REASON_LENGTH)

        if parsed is not None:
            return AuthorRequestDecision(Decision.REJECT, parsed)

    return None
