from ctc_engine.models.user import User


def public_user(user: User) -> dict[str, str | None]:
    """Return user data that is safe to send to the client."""
    return {
        "id": str(user.id),
        "first_name": user.first_name,
        "last_name": user.last_name,
        "email": user.email,
        "date_of_birth": user.date_of_birth.isoformat(),
        "gender": user.gender,
        "country": user.country,
        "street": user.street,
        "street_number": user.street_number,
        "profile_image_key": user.profile_image_key,
        "role": user.role,
        "created_at": user.created_at.isoformat(),
    }
