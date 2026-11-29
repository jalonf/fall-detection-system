"""Unit tests of the e-mail normalisation (`normalize_email` in `src/repositories/user_repository.py`)."""

import pytest

from src.repositories.user_repository import normalize_email


@pytest.mark.parametrize(
    ("typed", "stored"),
    [
        ("ana@example.com", "ana@example.com"),
        ("Ana@Example.COM", "ana@example.com"),
        ("  ana@example.com\t\n", "ana@example.com"),
        ("  ANA.Lopez+alerts@Example.com ", "ana.lopez+alerts@example.com"),
    ],
)
def test_email_is_trimmed_and_lower_cased(typed, stored):
    """Surrounding spaces are removed and the address is compared in lower case."""
    assert normalize_email(typed) == stored


def test_normalising_twice_changes_nothing():
    """Normalising an already normalised e-mail returns it unchanged."""
    once = normalize_email(" Ana@Example.com ")
    assert normalize_email(once) == once
