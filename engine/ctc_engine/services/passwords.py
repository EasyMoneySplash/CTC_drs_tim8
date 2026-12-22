"""Password hashing and verification utilities."""

from werkzeug.security import check_password_hash, generate_password_hash

# Public scrypt parameters, not a password.
PASSWORD_HASH_METHOD = "scrypt:32768:8:3"  # nosec B105


def hash_password(password: str) -> str:
    """Generate a secure hash for a plaintext password."""
    return generate_password_hash(
        password,
        method=PASSWORD_HASH_METHOD,
    )


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored hash."""
    try:
        return check_password_hash(stored_hash, password)
    except ValueError:
        return False
