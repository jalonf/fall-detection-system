"""Unit tests of the e-mail address rule shared by the forms and `create_admin`."""

import pytest

from src.domain.email_address import EMAIL_PATTERN


@pytest.mark.parametrize("address", ["ana@example.com", "ana.lopez+alerts@mail.example.es"])
def test_valid_addresses_are_accepted(address):
    """An address with text, "@", a domain and a dot after it is accepted."""
    assert EMAIL_PATTERN.match(address)


@pytest.mark.parametrize("address", ["", "ana", "ana@example", "@example.com", "ana @example.com"])
def test_invalid_addresses_are_rejected(address):
    """Without "@", without a dot in the domain, without a name or with spaces, it is rejected."""
    assert not EMAIL_PATTERN.match(address)
