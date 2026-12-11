"""Patient model: the person being monitored, linked to their caregiver."""

import datetime

from peewee import CharField, DateTimeField, ForeignKeyField, TextField

from src.database.models.base_model import BaseModel
from src.database.models.user import User
from src.domain.monitoring_profiles import DEFAULT_RISK_LEVEL


class Patient(BaseModel):
    """Model for the patient table."""
    caregiver_id = ForeignKeyField(User, backref="patients", on_delete="CASCADE")
    name = CharField()
    medical_notes = TextField(null=True)
    risk_level = CharField(default=DEFAULT_RISK_LEVEL)   # HIGH if it was not calculated
    created_at = DateTimeField(default=datetime.datetime.now)