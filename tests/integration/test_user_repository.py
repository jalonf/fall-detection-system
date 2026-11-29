"""Integration tests of `UserRepository` on an in-memory SQLite database."""

import bcrypt
import pytest

from src.database.models.user import User
from src.domain.roles import ADMINISTRATOR, MEDICAL_STAFF
from src.repositories.user_repository import UserRepository


@pytest.fixture
def repo(memory_db):
    """A repository working on the in-memory database."""
    return UserRepository()


def test_create_user_stores_a_bcrypt_hash(repo, make_user):
    """The password is stored as a bcrypt hash that matches it, never as plain text."""
    user = make_user(password="Secret1!")
    stored = User.get_by_id(user.id).password
    assert stored != "Secret1!"
    assert stored.startswith("$2b$")
    assert bcrypt.checkpw(b"Secret1!", stored.encode("utf-8"))


def test_each_user_gets_a_different_salt(repo, make_user):
    """Two accounts with the same password get different hashes (random salt)."""
    first = make_user(email="ana@example.com", password="Secret1!")
    second = make_user(email="luis@example.com", password="Secret1!")
    assert first.password != second.password


def test_create_user_stores_the_email_normalised(repo, make_user):
    """The e-mail is saved trimmed and in lower case."""
    user = make_user(email="  Ana@Example.COM ")
    assert User.get_by_id(user.id).email == "ana@example.com"


def test_authenticate_with_the_right_password(repo, make_user):
    """The right e-mail and password return the account."""
    user = make_user(password="Secret1!")
    assert repo.authenticate("ana@example.com", "Secret1!") == user


def test_authenticate_with_a_wrong_password(repo, make_user):
    """A wrong password returns None."""
    make_user(password="Secret1!")
    assert repo.authenticate("ana@example.com", "secret1!") is None
    assert repo.authenticate("ana@example.com", "") is None


def test_authenticate_an_unknown_email(repo, make_user):
    """An e-mail without an account returns None."""
    make_user()
    assert repo.authenticate("nobody@example.com", "Secret1!") is None


def test_emails_are_compared_without_case(repo, make_user):
    """Signing in and looking up work whatever the case and surrounding spaces of the e-mail."""
    user = make_user(email="ana@example.com", password="Secret1!")
    assert repo.authenticate("  ANA@Example.com ", "Secret1!") == user
    assert repo.get_user_by_email("Ana@EXAMPLE.com") == user


def test_legacy_mixed_case_email_is_still_found(repo, memory_db):
    """An account stored before e-mails were normalised (mixed case) is found by its lower-case e-mail."""
    legacy = User.create(name="Old", email="Old.User@Example.com", password="x", role=MEDICAL_STAFF)
    assert repo.get_user_by_email("old.user@example.com") == legacy


def test_the_same_email_cannot_be_registered_twice(repo, make_user):
    """A second account with the same e-mail (in any case) is rejected: `create_user` returns None."""
    make_user(email="ana@example.com")
    assert repo.create_user("Ana 2", "ANA@example.com", None, "Secret1!", MEDICAL_STAFF) is None
    assert User.select().count() == 1


def test_an_unknown_role_is_rejected(repo, memory_db):
    """A role outside `ROLES` is never saved."""
    assert repo.create_user("Eve", "eve@example.com", None, "Secret1!", "Superuser") is None
    assert User.select().count() == 0


def test_administrator_accounts_are_users_too(repo, make_user):
    """An administrator is an ordinary row with the administrator role."""
    admin = make_user(email="admin@example.com", role=ADMINISTRATOR)
    assert admin.is_admin is True
    assert make_user(email="ana@example.com").is_admin is False
