"""Statement PDF password management — /api/v1/statement-passwords.

Passwords are stored encrypted per user and issuer. They are never logged or returned.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, status
from fastapi.responses import Response

from app.dependencies import CurrentUser, DbSession
from app.schemas.statement_password import StatementPasswordIn, StatementPasswordStatus
from app.services import statement_passwords as sp

router = APIRouter(prefix="/statement-passwords")

IssuerPath = Annotated[str, Path(min_length=1, max_length=30)]


@router.get("", response_model=list[StatementPasswordStatus])
async def list_statement_passwords(
    user: CurrentUser, db: DbSession
) -> list[StatementPasswordStatus]:
    """Which issuers have a saved password (no values)."""
    rows = await sp.list_saved(db, user.id)
    return [
        StatementPasswordStatus(
            issuer=row.issuer,
            issuer_label=sp.ISSUER_LABELS.get(row.issuer, row.issuer),
            label=row.label,
            updated_at=row.updated_at or row.created_at,
        )
        for row in rows
    ]


@router.put("/{issuer}", status_code=status.HTTP_204_NO_CONTENT)
async def save_statement_password(
    issuer: IssuerPath,
    body: StatementPasswordIn,
    user: CurrentUser,
    db: DbSession,
) -> Response:
    """Save or replace the statement password for an issuer."""
    try:
        await sp.save_password(db, user.id, issuer, body.password, body.label)
    except (sp.UnsupportedIssuerError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{issuer}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_statement_password(
    issuer: IssuerPath,
    user: CurrentUser,
    db: DbSession,
    label: Annotated[str, Query(max_length=30)] = "",
) -> Response:
    """Remove one saved statement password for an issuer (and label, if any)."""
    try:
        await sp.delete_password(db, user.id, issuer, label)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
