"""Email integration & Gmail statement discovery API router — /api/v1/email."""

from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select

from app.config import get_settings
from app.dependencies import CurrentUser, DbSession
from app.models.email import EmailConnection, EmailImport
from app.schemas.email import (
    EmailConnectionRead,
    EmailImportRead,
    GmailAuthUrlResponse,
    GmailCallbackRequest,
    GmailSyncRequest,
    GmailSyncResponse,
    SandboxConnectRequest,
)
from app.services.gmail_service import GMAIL_SCOPES, GmailService
from app.services.statement_passwords import issuer_key
from app.services.token_encryption import encrypt_token

router = APIRouter(prefix="/email")


@router.get("/connections", response_model=list[EmailConnectionRead])
async def list_connections(
    user: CurrentUser,
    db: DbSession,
) -> list[EmailConnectionRead]:
    """List connected email accounts for statement discovery."""
    stmt = (
        select(EmailConnection)
        .where(EmailConnection.user_id == user.id)
        .order_by(EmailConnection.created_at.desc())
    )
    res = await db.execute(stmt)
    return list(res.scalars().all())


@router.get("/auth-url", response_model=GmailAuthUrlResponse)
async def get_auth_url(
    user: CurrentUser,
) -> GmailAuthUrlResponse:
    """Generate Google OAuth authorization URL requesting read-only Gmail access."""
    settings = get_settings()
    state = secrets.token_urlsafe(16)
    is_configured = bool(settings.google_client_id and settings.google_client_secret)
    url = GmailService.build_auth_url(state) if is_configured else ""
    return GmailAuthUrlResponse(
        auth_url=url,
        state=state,
        configured=is_configured,
        client_id=settings.google_client_id or None,
        redirect_uri=settings.google_redirect_uri,
    )


@router.post(
    "/sandbox-connect",
    response_model=EmailConnectionRead,
    status_code=status.HTTP_201_CREATED,
)
async def handle_sandbox_connect(
    user: CurrentUser,
    db: DbSession,
    body: SandboxConnectRequest,
) -> EmailConnectionRead:
    """Connect an email in sandbox mode to simulate statement discovery."""
    email_address = body.email_address.strip()
    stmt = select(EmailConnection).where(
        EmailConnection.user_id == user.id,
        EmailConnection.email_address == email_address,
    )
    connection = (await db.execute(stmt)).scalar_one_or_none()

    if not connection:
        connection = EmailConnection(
            user_id=user.id,
            email_address=email_address,
            provider="gmail",
            encrypted_access_token=encrypt_token(f"mock_access_{uuid.uuid4().hex}"),
            encrypted_refresh_token=encrypt_token(f"mock_refresh_{uuid.uuid4().hex}"),
            scopes=GMAIL_SCOPES,
            sync_status="idle",
        )
        db.add(connection)
    else:
        connection.sync_status = "idle"
        connection.error_message = None

    await db.commit()
    await db.refresh(connection)
    return connection


@router.post("/callback", response_model=EmailConnectionRead, status_code=status.HTTP_201_CREATED)
async def handle_oauth_callback(
    user: CurrentUser,
    db: DbSession,
    body: GmailCallbackRequest,
) -> EmailConnectionRead:
    """Exchange OAuth code for tokens and store encrypted connection credentials."""
    try:
        tokens = await GmailService.exchange_code(body.code)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"OAuth authorization failed: {exc}",
        ) from exc

    granted_scopes = tokens.get("scope")
    if granted_scopes is not None and GMAIL_SCOPES[0] not in granted_scopes.split():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Gmail read access was not granted. Click 'Connect Gmail' again and tick "
                "'Read your email messages and settings' on the Google consent screen."
            ),
        )

    email_address = tokens.get("email", user.email)
    access_token = tokens.get("access_token")
    refresh_token = tokens.get("refresh_token")
    token_expiry = datetime.now(UTC).replace(tzinfo=None) + timedelta(
        seconds=int(tokens.get("expires_in", 3600))
    )

    # Check if connection already exists for this email
    stmt = select(EmailConnection).where(
        EmailConnection.user_id == user.id,
        EmailConnection.email_address == email_address,
    )
    connection = (await db.execute(stmt)).scalar_one_or_none()

    if not connection:
        connection = EmailConnection(
            user_id=user.id,
            email_address=email_address,
            provider="gmail",
            encrypted_access_token=encrypt_token(access_token),
            encrypted_refresh_token=encrypt_token(refresh_token),
            token_expiry=token_expiry,
            scopes=GMAIL_SCOPES,
            sync_status="idle",
        )
        db.add(connection)
    else:
        connection.encrypted_access_token = encrypt_token(access_token)
        connection.token_expiry = token_expiry
        if refresh_token:
            connection.encrypted_refresh_token = encrypt_token(refresh_token)
        connection.sync_status = "idle"
        connection.error_message = None

    await db.commit()
    await db.refresh(connection)
    return connection


@router.post("/sync", response_model=GmailSyncResponse)
async def sync_statements(
    user: CurrentUser,
    db: DbSession,
    body: GmailSyncRequest,
) -> GmailSyncResponse:
    """Trigger on-demand statement email discovery and ingestion."""
    if body.connection_id:
        stmt = select(EmailConnection).where(
            EmailConnection.id == body.connection_id,
            EmailConnection.user_id == user.id,
        )
        connection = (await db.execute(stmt)).scalar_one_or_none()
    else:
        stmt = (
            select(EmailConnection)
            .where(EmailConnection.user_id == user.id)
            .order_by(EmailConnection.created_at.desc())
        )
        connection = (await db.execute(stmt)).scalars().first()

    if not connection and GmailService.is_configured():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No Gmail account connected. Click 'Connect Gmail' to sign in with Google.",
        )
    if not connection:
        # Sandbox mode: create a default local connection if none exists
        connection = EmailConnection(
            user_id=user.id,
            email_address=user.email,
            provider="gmail",
            encrypted_access_token=encrypt_token(f"mock_token_{uuid.uuid4().hex}"),
            scopes=GMAIL_SCOPES,
            sync_status="idle",
        )
        db.add(connection)
        await db.commit()
        await db.refresh(connection)

    if body.start_date and body.end_date and body.end_date < body.start_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="end_date must not be before start_date."
        )
    return await GmailService.sync_statements(
        db,
        connection,
        days_back=body.days_back,
        start_date=body.start_date,
        end_date=body.end_date,
        issuer=body.issuer,
    )


@router.delete("/connections/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_connection(
    user: CurrentUser,
    db: DbSession,
    id: uuid.UUID,
) -> None:
    """Disconnect email provider and revoke stored tokens."""
    stmt = select(EmailConnection).where(
        EmailConnection.id == id,
        EmailConnection.user_id == user.id,
    )
    conn = (await db.execute(stmt)).scalar_one_or_none()
    if not conn:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Email connection not found.",
        )
    await db.delete(conn)
    await db.commit()


@router.get("/imports", response_model=list[EmailImportRead])
async def list_email_imports(
    user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[EmailImportRead]:
    """Retrieve audit history of discovered statement emails and status."""
    stmt = (
        select(EmailImport)
        .where(EmailImport.user_id == user.id)
        .order_by(EmailImport.received_at.desc())
        .limit(limit)
    )
    res = await db.execute(stmt)
    return [
        EmailImportRead.model_validate(row).model_copy(
            update={"issuer": issuer_key(row.sender, row.attachment_name)}
        )
        for row in res.scalars().all()
    ]
