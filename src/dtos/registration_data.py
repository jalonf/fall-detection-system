"""RegistrationData: data that the sign-up form sends to the controller."""

from dataclasses import dataclass
from enum import Enum


class RegistrationField(Enum):
    """Sign-up fields that the controller can mark as wrong."""

    EMAIL = "email"   # already in use
    ROLE = "role"     # not one of the sign-up roles


@dataclass(frozen=True)
class RegistrationData:
    """Data of the sign-up form (patients are added later).

    Attributes:
        name: Full name of the caregiver.
        email: E-mail to sign in and to receive the fall alerts.
        phone: Phone number with country code.
        password: Password as typed (it is hashed in the repository).
        role: One of `domain.roles.SIGNUP_ROLES`.
    """

    name: str
    email: str
    phone: str
    password: str
    role: str
