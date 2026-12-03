"""Pydantic v2 schemas for email connections and statement ingestion (Phase 7)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class EmailConnectionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email_address: str
    provider: str
    sync_status: str
    last_synced_at: datetime | None
    error_message: str | None
    created_at: datetime


class EmailImportRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    connection_id: uuid.UUID
    statement_id: uuid.UUID | None
    card_id: uuid.UUID | None
    sender: str
    subject: str
    received_at: datetime
    attachment_name: str
    status: str
    error_message: str | None
    created_at: datetime
    # Issuer key (e.g. 'icici') used to pick the saved statement password; None if unknown.
    issuer: str | None = None


class GmailAuthUrlResponse(BaseModel):
    """Google OAuth consent screen URL."""

    auth_url: str
    state: str
    configured: bool = False
    client_id: str | None = None
    redirect_uri: str | None = None


class SandboxConnectRequest(BaseModel):
    """Payload to connect an email in local/sandbox mode without Google Cloud."""

    email_address: str = Field(min_length=3, max_length=320)


class GmailCallbackRequest(BaseModel):
    """Payload received from Google OAuth redirection."""

    code: str
    state: str | None = None


class GmailSyncRequest(BaseModel):
    """Request to trigger statement discovery over connected email."""

    connection_id: uuid.UUID | None = None
    days_back: int = Field(default=90, ge=1, le=365)
    # Optional explicit window (overrides days_back). Used for bulk back-fills such as a past year.
    start_date: date | None = None
    end_date: date | None = None
    # Restrict statement discovery to one issuer's senders.
    issuer: Literal["icici"] | None = None


class GmailSyncResponse(BaseModel):
    """Outcome of Gmail statement discovery and ingestion."""

    connection_id: uuid.UUID
    email_address: str
    messages_found: int
    attachments_downloaded: int
    statements_created: int
    duplicates_skipped: int
    payments_recorded: int = 0
    credits_recorded: int = 0
    errors: list[str] = []
