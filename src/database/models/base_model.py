"""Base class for the Peewee models."""

from peewee import AutoField, Model

from src.database.connection import db


class BaseModel(Model):
    """Base class that links every model to the application's database."""

    id = AutoField()      # primary key (written here so the editor knows it exists)

    class Meta:
        """Peewee options: the database used by the models."""
        database = db