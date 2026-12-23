"""Public representation of author role requests."""

from ctc_engine.services.author_request_service import AuthorRequestView


def public_author_request(request: AuthorRequestView) -> dict[str, object]:
    """Return author request data that is safe to send to the client."""
    return {
        "id": str(request.id),
        "status": request.status,
        "rejection_reason": request.rejection_reason,
        "created_at": request.created_at.isoformat(),
        "decided_at": None if request.decided_at is None else request.decided_at.isoformat(),
        "user": {
            "id": str(request.user_id),
            "first_name": request.first_name,
            "last_name": request.last_name,
            "email": request.email,
        },
    }
