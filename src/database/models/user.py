"""User model: the accounts of the application (all roles)."""

import datetime

from peewee import CharField, Check, DateTimeField

from src.database.models.base_model import BaseModel
from src.domain.roles import ROLES, is_admin

# Valid roles written as an SQL list, for the CHECK constraint of the table
_ROLE_VALUES = ", ".join("'" + role.replace("'", "''") + "'" for role in ROLES)


class User(BaseModel):
    """Model for the users table (the roles are in `src/domain/roles.py`).

    The role is checked in `save` and also by a CHECK constraint in the table, so an unknown role
    cannot be saved even with plain SQL.
    """
    name = CharField()
    email = CharField(unique=True)
    phone = CharField(null=True)
    password = CharField()
    role = CharField(choices=[(role, role) for role in ROLES], constraints=[Check(f"role IN ({_ROLE_VALUES})")])
    created_at = DateTimeField(default=datetime.datetime.now)

    @property
    def is_admin(self) -> bool:
        """True if the account is an administrator."""
        return is_admin(self)

    def save(self, *args, **kwargs):
        """Checks the role and saves the user.

        Raises:
            ValueError: If the role is not one of `roles.ROLES`.
        """
        if self.role not in ROLES:
            raise ValueError(f"Unknown user role: {self.role!r}")
        return super().save(*args, **kwargs)
