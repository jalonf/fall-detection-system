"""FallEvent model: a fall detected for a patient."""

import datetime

from peewee import BooleanField, DateTimeField, FloatField, ForeignKeyField

from src.database.models.base_model import BaseModel
from src.database.models.patient import Patient


class FallEvent(BaseModel):
    """Model for the fall events: when, the model's probability and if the e-mail was sent."""
    patient_id = ForeignKeyField(Patient, backref="falls", on_delete="CASCADE")
    timestamp = DateTimeField(default=datetime.datetime.now)
    prediction_probability = FloatField()
    notification_sent = BooleanField(default=False)