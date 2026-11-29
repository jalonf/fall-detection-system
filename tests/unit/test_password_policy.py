"""Unit tests of the password rules."""

import pytest

from src.domain.password_policy import MAX_BYTES, MIN_LENGTH, requirements, too_long


def test_strong_password_meets_every_rule():
    """A password with length, upper case, a number and a symbol meets the four rules."""
    assert requirements("Secret1!") == {"length": True, "upper": True, "number": True, "symbol": True}


def test_empty_password_meets_no_rule():
    """An empty password meets none of the rules."""
    assert not any(requirements("").values())


@pytest.mark.parametrize(
    ("password", "failed_rule"),
    [
        ("Secr1!", "length"),       # 6 characters
        ("secret1!", "upper"),
        ("Secrets!", "number"),
        ("Secret12", "symbol"),
    ],
)
def test_each_rule_is_checked_on_its_own(password, failed_rule):
    """A password missing exactly one requirement fails that rule and passes the others."""
    result = requirements(password)
    assert result[failed_rule] is False
    assert all(ok for rule, ok in result.items() if rule != failed_rule)


def test_minimum_length_is_inclusive():
    """Exactly MIN_LENGTH characters is long enough; one fewer is not."""
    assert requirements("a" * MIN_LENGTH)["length"] is True
    assert requirements("a" * (MIN_LENGTH - 1))["length"] is False


def test_spaces_are_not_symbols():
    """A space is not counted as a symbol."""
    assert requirements("Secret 12")["symbol"] is False


def test_too_long_counts_bytes_not_characters():
    """The 72-byte bcrypt limit is measured on the UTF-8 encoding, not on the characters."""
    assert too_long("a" * MAX_BYTES) is False
    assert too_long("a" * (MAX_BYTES + 1)) is True
    # "ñ" takes two bytes in UTF-8: 37 of them are 37 characters but 74 bytes.
    assert too_long("ñ" * 37) is True
    assert too_long("ñ" * 36) is False
