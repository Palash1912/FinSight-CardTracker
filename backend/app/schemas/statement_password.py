"""Schemas for saving statement PDF passwords. Passwords are input-only and never returned."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class StatementPasswordIn(BaseModel):
    """Password entered by the user for one issuer's statements."""

    password: str = Field(min_length=1, max_length=256)
    label: str = Field(default="", max_length=30)


class StatementPasswordStatus(BaseModel):
    """Whether a password is saved for an issuer. The value itself is never included."""

    model_config = ConfigDict(from_attributes=True)

    issuer: str
    issuer_label: str
    label: str
    updated_at: datetime | None
