"""User roles (one users table and one role for each account).

All accounts, administrators too, are rows of the `user` table and sign in the same way. The role
decides which screen is shown and what the account can do.

The sign-up form only offers the monitoring roles. Administrators are the testers: they have no
patients and are created with `python -m src.create_admin`, so nobody can make themselves an
administrator from the sign-up form.
"""

CAREGIVER = "Family / Caregiver"
MEDICAL_STAFF = "Medical Staff"
ADMINISTRATOR = "Administrator"

# All the valid roles (values saved in the database)
ROLES = (CAREGIVER, MEDICAL_STAFF, ADMINISTRATOR)
# Roles that can be chosen in the sign-up form
SIGNUP_ROLES = (CAREGIVER, MEDICAL_STAFF)


def is_admin(user) -> bool:
    """True if `user` (or anything with a `role`) is an administrator."""
    return getattr(user, "role", None) == ADMINISTRATOR
