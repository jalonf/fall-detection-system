"""Password rules (used by the sign-up form and by `python -m src.create_admin`)."""

MIN_LENGTH = 8
# bcrypt only uses the first 72 bytes of a password, and bcrypt 5 gives an error for longer ones.
MAX_BYTES = 72


def requirements(password: str) -> dict[str, bool]:
    """Returns which rules the password meets (same keys as the sign-up checklist)."""
    return {
        "length": len(password) >= MIN_LENGTH,
        "upper": any(char.isupper() for char in password),
        "number": any(char.isdigit() for char in password),
        "symbol": any(not char.isalnum() and not char.isspace() for char in password),
    }


def too_long(password: str) -> bool:
    """Checks if the password is longer than bcrypt's 72-byte limit.

    Args:
        password: The password as typed.

    Returns:
        True if it takes more than `MAX_BYTES` bytes in UTF-8.
    """
    return len(password.encode("utf-8")) > MAX_BYTES
