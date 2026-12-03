"""Gmail OAuth integration, statement discovery and payment-alert sync (Phase 7)."""

from __future__ import annotations

import base64
import hashlib
import logging
import re
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.card import CreditCard
from app.models.email import EmailConnection, EmailImport
from app.models.payment import Payment
from app.models.statement import Statement
from app.parsers.base import ParsedStatementData
from app.parsers.detector import EncryptedPDFError, detect_and_parse
from app.schemas.email import GmailSyncResponse
from app.schemas.payment import PaymentCreate
from app.services.email_alerts import CardAlert, html_to_text, parse_card_alert
from app.services.payment_service import PaymentService
from app.services.statement_passwords import ISSUER_LABELS, candidate_passwords, issuer_key
from app.services.statement_service import (
    DuplicateStatementError,
    PasswordProtectedPDFError,
    StatementService,
)
from app.services.token_encryption import decrypt_token, encrypt_token
from app.storage.local import LocalStorageProvider

logger = logging.getLogger(__name__)

GOOGLE_AUTH_BASE = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_API_BASE = "https://gmail.googleapis.com/gmail/v1/users/me"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"

GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/userinfo.email",
]

# Card statement senders seen in this mailbox (old + new .bank.in domains).
# Add "federalbank.co.in" here when Scapia support lands.
STATEMENT_SENDERS = (
    "icicibank.com OR icici.bank.in OR hdfcbank.net OR hdfcbank.bank.in OR hdfc.bank.in"
    " OR hsbc.co.in OR hsbc.bank.in OR axisbank.com OR axis.bank.in OR sbicard.com"
)
BANK_ISSUER_QUERIES = [
    f"(from:({STATEMENT_SENDERS}) filename:pdf)",
    '(has:attachment filename:pdf ("credit card statement" OR "e-statement"))',
]

# Attachments that look like T&C / audit / KYC documents, not statements
NON_STATEMENT_RE = re.compile(
    r"terms|conditions|mitc|audit\s*trail|kyc|boiler\s*plate|welcome|brochure|tariff"
    r"|application\s*form|no[-_\s]*due|certificate",
    re.I,
)
# Savings/bank-account statements that reach the card query (not credit card statements)
ACCOUNT_STATEMENT_RE = re.compile(
    r"BOM_Statement|Statement_\d{4}MTH\d+_|mahabank|mahaalert", re.I
)
STATEMENT_LIST_LIMIT = 300
ICICI_STATEMENT_SENDERS = "icicibank.com OR icici.bank.in"

# Payment / credit alert e-mails (no PDF) — parsed by app.services.email_alerts
ALERT_SENDERS = (
    "hsbc.bank.in OR hsbc.co.in OR icicibank.com OR icici.bank.in OR hdfcbank.net"
    " OR hdfcbank.com OR hdfc.bank.in OR axisbank.com OR axis.bank.in OR sbicard.com"
)
ALERT_QUERY = (
    f"(from:({ALERT_SENDERS}) subject:(payment OR received OR credit OR credited"
    " OR cashback OR refund))"
    ' OR ("credit card" ("bill payment" OR "payment of") (received OR successful))'
    " OR (from:scapiacards@federalbank.co.in subject:(repayment OR payment OR received))"
)
ALERT_DUPLICATE_WINDOW_DAYS = 3
MAX_MESSAGES_PER_QUERY = 100

# Boilerplate attachments that ride along with real statements (never a statement themselves)
TERMS_ATTACHMENT_RE = re.compile(r"terms|most[\s_-]+important", re.IGNORECASE)

# SBI Cards is deferred: its statements are recorded as ignored, never asked for a password.
SBI_CARD_RE = re.compile(r"sbicard|sbi\s*card", re.IGNORECASE)

# Import statuses that mean "this message is fully handled, never re-process it"
FINAL_IMPORT_STATUSES = (
    "ingested",
    "skipped_duplicate",
    "payment_recorded",
    "credit_recorded",
    "covered_by_statement",
    "ignored",
)


@dataclass
class _SyncCounters:
    messages_found: int = 0
    attachments_downloaded: int = 0
    statements_created: int = 0
    duplicates_skipped: int = 0
    payments_recorded: int = 0
    credits_recorded: int = 0
    errors: list[str] = field(default_factory=list)


@dataclass
class _MessageMeta:
    msg_id: str
    thread_id: str | None
    sender: str
    subject: str
    received_at: datetime


def _walk_parts(part: dict[str, Any]) -> Iterator[dict[str, Any]]:
    yield part
    for child in part.get("parts", []) or []:
        yield from _walk_parts(child)


def _decode_body(data: str) -> str:
    padded = data + "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(padded.encode("utf-8")).decode("utf-8", errors="replace")


def extract_message_text(payload: dict[str, Any]) -> str:
    """Return the plain-text body of a Gmail message payload (HTML is flattened)."""
    plain: list[str] = []
    html_parts: list[str] = []
    for part in _walk_parts(payload):
        data = (part.get("body") or {}).get("data")
        if not data or part.get("filename"):
            continue
        mime = part.get("mimeType", "")
        if mime == "text/plain":
            plain.append(_decode_body(data))
        elif mime == "text/html":
            html_parts.append(_decode_body(data))
    if plain:
        return "\n".join(plain)
    return "\n".join(html_to_text(h) for h in html_parts)


class GmailService:
    """Manages Gmail OAuth token exchange, statement discovery and payment-alert sync."""

    @classmethod
    def build_auth_url(cls, state: str) -> str:
        """Construct the Google OAuth consent URL requesting read-only access."""
        settings = get_settings()
        client_id = (
            settings.google_client_id
            or "placeholder_client_id.apps.googleusercontent.com"
        )
        params = {
            "client_id": client_id,
            "redirect_uri": settings.google_redirect_uri,
            "response_type": "code",
            "scope": " ".join(GMAIL_SCOPES),
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
        }
        return f"{GOOGLE_AUTH_BASE}?{urlencode(params)}"

    @staticmethod
    def _date_clause(days_back: int, start: date | None, end: date | None) -> str:
        """Gmail date filter: an explicit window when given, otherwise the last N days."""
        if start is None:
            cutoff_date = (datetime.now(UTC) - timedelta(days=days_back)).strftime("%Y/%m/%d")
            return f"after:{cutoff_date}"
        # Gmail's `before:` is exclusive, so add a day to include the end date.
        last_day = (end or datetime.now(UTC).date()) + timedelta(days=1)
        return f"after:{start:%Y/%m/%d} before:{last_day:%Y/%m/%d}"

    @classmethod
    def build_search_query(
        cls,
        days_back: int = 90,
        start: date | None = None,
        end: date | None = None,
        issuer: str | None = None,
    ) -> str:
        """Compose search query for bank statement PDF attachments within the date window."""
        if issuer == "icici":
            # Only ICICI senders: skip the generic "credit card statement" clause, which can match other banks.
            sources = f"(from:({ICICI_STATEMENT_SENDERS}) filename:pdf)"
        else:
            sources = " OR ".join(BANK_ISSUER_QUERIES)
        return f"({sources}) {cls._date_clause(days_back, start, end)}"

    @classmethod
    def build_alert_query(cls, days_back: int = 90) -> str:
        """Compose search query for card payment / credit alert e-mails."""
        cutoff_date = (datetime.now(UTC) - timedelta(days=days_back)).strftime("%Y/%m/%d")
        return f"({ALERT_QUERY}) -filename:pdf after:{cutoff_date}"

    @staticmethod
    def is_configured() -> bool:
        settings = get_settings()
        return bool(settings.google_client_id and settings.google_client_secret)

    @classmethod
    async def exchange_code(cls, code: str) -> dict[str, Any]:
        """Exchange authorization code for OAuth tokens."""
        settings = get_settings()
        if not cls.is_configured():
            # Simulated exchange for local sandbox testing
            return {
                "access_token": f"mock_access_{uuid.uuid4().hex}",
                "refresh_token": f"mock_refresh_{uuid.uuid4().hex}",
                "expires_in": 3600,
                "email": settings.local_user_email,
            }

        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "code": code,
                    "client_id": settings.google_client_id,
                    "client_secret": settings.google_client_secret,
                    "redirect_uri": settings.google_redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            if resp.status_code != 200:
                raise RuntimeError(f"Google token exchange failed: {resp.text[:300]}")
            data = resp.json()

            # Retrieve user email address
            access_token = data["access_token"]
            profile_resp = await client.get(
                f"{GMAIL_API_BASE}/profile",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            email_addr = settings.local_user_email
            if profile_resp.status_code == 200:
                email_addr = profile_resp.json().get("emailAddress", email_addr)
            else:
                userinfo_resp = await client.get(
                    GOOGLE_USERINFO_URL, headers={"Authorization": f"Bearer {access_token}"}
                )
                if userinfo_resp.status_code == 200:
                    email_addr = userinfo_resp.json().get("email", email_addr)

            data["email"] = email_addr
            return data

    @classmethod
    async def refresh_access_token(cls, refresh_token: str) -> tuple[str, int]:
        """Refresh an expired Google OAuth access token. Returns (token, expires_in)."""
        settings = get_settings()
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "refresh_token": refresh_token,
                    "client_id": settings.google_client_id,
                    "client_secret": settings.google_client_secret,
                    "grant_type": "refresh_token",
                },
            )
            if resp.status_code != 200:
                raise RuntimeError(
                    "Google token refresh failed — please disconnect and reconnect Gmail. "
                    f"({resp.text[:200]})"
                )
            body = resp.json()
            return body["access_token"], int(body.get("expires_in", 3600))

    @classmethod
    async def sync_statements(
        cls,
        db: AsyncSession,
        connection: EmailConnection,
        days_back: int = 90,
        start_date: date | None = None,
        end_date: date | None = None,
        issuer: str | None = None,
    ) -> GmailSyncResponse:
        """Discover statement PDFs and payment/credit alerts in the connected Gmail account.

        With an explicit ``start_date`` the sync only looks for statement PDFs in that window
        (payment alerts are skipped), which is used for back-filling older statements.
        """
        plain_access = decrypt_token(connection.encrypted_access_token)
        is_sandbox_token = bool(plain_access and plain_access.startswith("mock_"))

        if not cls.is_configured():
            connection.sync_status = "syncing"
            await db.commit()
            sim_res = await cls._simulate_statement_sync(db, connection)
            connection.sync_status = "idle"
            connection.last_synced_at = datetime.now(UTC).replace(tzinfo=None)
            await db.commit()
            return sim_res

        counters = _SyncCounters()
        if is_sandbox_token or not plain_access:
            msg = (
                f"{connection.email_address} is a sandbox connection. Disconnect it and click "
                "'Connect Gmail' to sign in with Google."
            )
            connection.sync_status = "error"
            connection.error_message = msg
            await db.commit()
            counters.errors.append(msg)
            return cls._response(connection, counters)

        connection.sync_status = "syncing"
        connection.error_message = None
        await db.commit()

        try:
            access_token = await cls._ensure_access_token(db, connection, plain_access)
            settings = get_settings()
            stmt_service = StatementService(
                db, LocalStorageProvider(settings.storage_path), settings
            )

            async with httpx.AsyncClient(timeout=30.0) as client:
                client.headers["Authorization"] = f"Bearer {access_token}"

                statement_ids = await cls._list_message_ids(
                    client,
                    cls.build_search_query(days_back, start_date, end_date, issuer),
                    limit=STATEMENT_LIST_LIMIT,
                )
                alert_ids: list[str] = []
                if start_date is None:
                    alert_ids = await cls._list_message_ids(
                        client, cls.build_alert_query(days_back), limit=MAX_MESSAGES_PER_QUERY
                    )
                all_ids = list(dict.fromkeys(statement_ids + alert_ids))
                counters.messages_found = len(all_ids)

                handled: set[str] = set()
                if all_ids:
                    handled_res = await db.execute(
                        select(EmailImport.message_id).where(
                            EmailImport.connection_id == connection.id,
                            EmailImport.message_id.in_(all_ids),
                            EmailImport.status.in_(FINAL_IMPORT_STATUSES),
                        )
                    )
                    handled = set(handled_res.scalars())

                for msg_id in all_ids:
                    if msg_id in handled:
                        continue
                    m_resp = await client.get(f"{GMAIL_API_BASE}/messages/{msg_id}")
                    if m_resp.status_code != 200:
                        counters.errors.append(f"Could not fetch message {msg_id}")
                        continue
                    m_data = m_resp.json()
                    payload = m_data.get("payload", {})
                    meta = cls._message_meta(msg_id, m_data)

                    pdf_parts = [
                        p
                        for p in _walk_parts(payload)
                        if p.get("filename", "").lower().endswith(".pdf")
                        and (p.get("body") or {}).get("attachmentId")
                    ]
                    if pdf_parts:
                        # Drop earlier "password needed" rows for this message; it is retried now.
                        await db.execute(
                            delete(EmailImport).where(
                                EmailImport.connection_id == connection.id,
                                EmailImport.message_id == msg_id,
                                EmailImport.status == "password_required",
                            )
                        )
                        await cls._ingest_pdf_parts(
                            db, client, connection, stmt_service, meta, pdf_parts, counters
                        )
                    else:
                        body_text = extract_message_text(payload) or m_data.get("snippet", "")
                        await cls._process_alert(db, connection, meta, body_text, counters)

            connection.sync_status = "idle"
            connection.last_synced_at = datetime.now(UTC).replace(tzinfo=None)
            await db.commit()

        except Exception as exc:
            logger.error("Gmail sync failed: %s", exc, exc_info=True)
            await db.rollback()
            await db.refresh(connection)
            connection.sync_status = "error"
            connection.error_message = str(exc)
            await db.commit()
            counters.errors.append(str(exc))

        return cls._response(connection, counters)

    @staticmethod
    def _response(connection: EmailConnection, c: _SyncCounters) -> GmailSyncResponse:
        return GmailSyncResponse(
            connection_id=connection.id,
            email_address=connection.email_address,
            messages_found=c.messages_found,
            attachments_downloaded=c.attachments_downloaded,
            statements_created=c.statements_created,
            duplicates_skipped=c.duplicates_skipped,
            payments_recorded=c.payments_recorded,
            credits_recorded=c.credits_recorded,
            errors=c.errors,
        )

    @classmethod
    async def _ensure_access_token(
        cls, db: AsyncSession, connection: EmailConnection, access_token: str
    ) -> str:
        now_naive = datetime.now(UTC).replace(tzinfo=None)
        expiry = connection.token_expiry
        if expiry and expiry > now_naive + timedelta(minutes=2):
            return access_token
        plain_refresh = decrypt_token(connection.encrypted_refresh_token)
        if not plain_refresh:
            if expiry is None:
                return access_token
            raise RuntimeError("Gmail access expired — please disconnect and reconnect Gmail.")
        new_token, expires_in = await cls.refresh_access_token(plain_refresh)
        connection.encrypted_access_token = encrypt_token(new_token)
        connection.token_expiry = now_naive + timedelta(seconds=expires_in)
        await db.commit()
        return new_token

    @staticmethod
    async def _list_message_ids(client: httpx.AsyncClient, query: str, limit: int) -> list[str]:
        ids: list[str] = []
        page_token: str | None = None
        while len(ids) < limit:
            params: dict[str, Any] = {"q": query, "maxResults": min(100, limit - len(ids))}
            if page_token:
                params["pageToken"] = page_token
            resp = await client.get(f"{GMAIL_API_BASE}/messages", params=params)
            if resp.status_code == 403:
                if "insufficient authentication scopes" in resp.text.lower():
                    raise RuntimeError(
                        "Gmail read access was not granted. Disconnect, click 'Connect Gmail' "
                        "and tick 'Read your email messages and settings' on Google's screen."
                    )
                raise RuntimeError(
                    "Gmail API access denied — enable the Gmail API in Google Cloud Console "
                    f"for this OAuth client. ({resp.text[:200]})"
                )
            resp.raise_for_status()
            body = resp.json()
            ids.extend(m["id"] for m in body.get("messages", []))
            page_token = body.get("nextPageToken")
            if not page_token:
                break
        return ids

    @staticmethod
    def _message_meta(msg_id: str, m_data: dict[str, Any]) -> _MessageMeta:
        headers = {
            h["name"].lower(): h["value"] for h in m_data.get("payload", {}).get("headers", [])
        }
        internal_ms = int(m_data.get("internalDate", "0"))
        received_at = (
            datetime.fromtimestamp(internal_ms / 1000, tz=UTC).replace(tzinfo=None)
            if internal_ms
            else datetime.now(UTC).replace(tzinfo=None)
        )
        return _MessageMeta(
            msg_id=msg_id,
            thread_id=m_data.get("threadId"),
            sender=headers.get("from", "Unknown Sender")[:255],
            subject=headers.get("subject", "(no subject)")[:500],
            received_at=received_at,
        )

    @staticmethod
    def _import_row(
        connection: EmailConnection,
        meta: _MessageMeta,
        *,
        status: str,
        attachment_name: str = "",
        attachment_sha256: str = "",
        **extra: Any,
    ) -> EmailImport:
        return EmailImport(
            user_id=connection.user_id,
            connection_id=connection.id,
            message_id=meta.msg_id,
            thread_id=meta.thread_id,
            sender=meta.sender,
            subject=meta.subject,
            received_at=meta.received_at,
            attachment_name=attachment_name,
            attachment_sha256=attachment_sha256,
            status=status,
            **extra,
        )

    @classmethod
    async def _ingest_pdf_parts(
        cls,
        db: AsyncSession,
        client: httpx.AsyncClient,
        connection: EmailConnection,
        stmt_service: StatementService,
        meta: _MessageMeta,
        pdf_parts: list[dict[str, Any]],
        counters: _SyncCounters,
    ) -> None:
        for part in pdf_parts:
            filename = part["filename"]
            # Boilerplate T&C PDFs are not statements. Skip them without recording a row:
            # an "ignored" row would mark the whole message as handled and hide the real statement.
            if TERMS_ATTACHMENT_RE.search(filename):
                continue
            att_url = (
                f"{GMAIL_API_BASE}/messages/{meta.msg_id}/attachments/"
                f"{part['body']['attachmentId']}"
            )
            att_resp = await client.get(att_url)
            if att_resp.status_code != 200:
                counters.errors.append(f"Could not download {filename}")
                continue

            file_bytes = base64.urlsafe_b64decode(att_resp.json().get("data", "").encode("utf-8"))
            file_sha256 = hashlib.sha256(file_bytes).hexdigest()
            counters.attachments_downloaded += 1
            common = {"attachment_name": filename[:255], "attachment_sha256": file_sha256}

            if NON_STATEMENT_RE.search(filename) or ACCOUNT_STATEMENT_RE.search(
                f"{meta.sender} {filename}"
            ):
                db.add(
                    cls._import_row(
                        connection,
                        meta,
                        status="ignored",
                        error_message="Not a credit card statement",
                        **common,
                    )
                )
                await db.commit()
                continue

            if SBI_CARD_RE.search(f"{meta.sender} {filename}"):
                db.add(
                    cls._import_row(
                        connection,
                        meta,
                        status="ignored",
                        error_message="SBI Cards statements are deferred and not imported",
                        **common,
                    )
                )
                await db.commit()
                continue

            # Try "no password" first, then the passwords the user saved in the app.
            parsed: ParsedStatementData | None = None
            unlock_pwd: str | None = None
            issuer = issuer_key(meta.sender, filename)
            issuer_label = ISSUER_LABELS.get(issuer or "", "this statement")
            saved = await candidate_passwords(db, connection.user_id, meta.sender, filename)
            passwords: list[str | None] = [None, *saved]
            for pwd in passwords:
                try:
                    parsed, _parser_name = detect_and_parse(file_bytes, password=pwd)
                    unlock_pwd = pwd
                    break
                except EncryptedPDFError:
                    continue
                except Exception as exc:
                    # Not a password problem: let ingest_pdf report the real parse error.
                    logger.warning("Pre-parse failed for %s: %s", filename, exc)
                    break
            else:
                counters.errors.append(f"Password required for {filename}")
                db.add(
                    cls._import_row(
                        connection,
                        meta,
                        status="password_required",
                        error_message=(
                            f"Enter the {issuer_label} statement password to import this file"
                            if issuer
                            else "Statement password needed to import this file"
                        ),
                        **common,
                    )
                )
                await db.commit()
                continue

            if parsed is not None and not parsed.transactions and (
                not parsed.card_last_four or not parsed.total_amount_due
            ):
                db.add(
                    cls._import_row(
                        connection,
                        meta,
                        status="ignored",
                        error_message="No transactions or amount due - not a statement",
                        **common,
                    )
                )
                await db.commit()
                continue

            try:
                review = await stmt_service.ingest_pdf(
                    user_id=connection.user_id,
                    file_bytes=file_bytes,
                    file_name=filename,
                    pdf_password=unlock_pwd,
                )
                counters.statements_created += 1
                db.add(
                    cls._import_row(
                        connection,
                        meta,
                        status="ingested",
                        statement_id=review.id,
                        card_id=review.card_id,
                        **common,
                    )
                )
            except DuplicateStatementError:
                counters.duplicates_skipped += 1
                db.add(
                    cls._import_row(
                        connection,
                        meta,
                        status="skipped_duplicate",
                        error_message="Duplicate PDF statement already exists.",
                        **common,
                    )
                )
            except PasswordProtectedPDFError as exc:
                counters.errors.append(f"Password required for {filename}: {exc}")
                db.add(
                    cls._import_row(
                        connection,
                        meta,
                        status="password_required",
                        error_message=str(exc),
                        **common,
                    )
                )
            except Exception as exc:
                # The session may be unusable after a failed flush; undo it before recording.
                await db.rollback()
                counters.errors.append(f"Failed to ingest {filename}: {exc}")
                db.add(
                    cls._import_row(
                        connection, meta, status="failed", error_message=str(exc), **common
                    )
                )
            await db.commit()

    @classmethod
    async def _process_alert(
        cls,
        db: AsyncSession,
        connection: EmailConnection,
        meta: _MessageMeta,
        body_text: str,
        counters: _SyncCounters,
    ) -> None:
        alert = parse_card_alert(meta.subject, meta.sender, body_text)
        if alert is None:
            return

        body_sha = hashlib.sha256(body_text.encode("utf-8")).hexdigest()
        label = "Payment" if alert.kind == "payment" else "Credit"
        which = f"card {alert.card_last_four}" if alert.card_last_four else (alert.issuer or "card")
        alert_name = f"{label} ₹{alert.amount:,.2f} • {which}"
        common = {"attachment_name": alert_name, "attachment_sha256": body_sha}

        status, card, error = await cls._record_alert(db, connection, meta, alert)
        if status == "payment_recorded":
            counters.payments_recorded += 1
        elif status == "credit_recorded":
            counters.credits_recorded += 1
        elif status == "skipped_duplicate":
            counters.duplicates_skipped += 1
        elif status == "failed" and error:
            counters.errors.append(error)

        db.add(
            cls._import_row(
                connection,
                meta,
                status=status,
                card_id=card.id if card else None,
                error_message=error,
                **common,
            )
        )
        await db.commit()

    @classmethod
    async def _match_card(
        cls, db: AsyncSession, user_id: uuid.UUID, alert: CardAlert, pay_date: date | None = None
    ) -> CreditCard | None:
        if alert.card_last_four is None:
            return await cls._match_card_by_bill(db, user_id, alert, pay_date)
        cards = list(
            (
                await db.execute(
                    select(CreditCard)
                    .where(
                        CreditCard.user_id == user_id,
                        CreditCard.status == "active",
                        CreditCard.last_four_digits == alert.card_last_four,
                    )
                    .order_by(CreditCard.current_balance.desc(), CreditCard.created_at.desc())
                )
            ).scalars()
        )
        if alert.issuer:
            issuer_key = alert.issuer.split()[0].lower()
            same_issuer = [c for c in cards if c.issuer.lower().startswith(issuer_key)]
            cards = same_issuer or cards
        return cards[0] if cards else None

    @classmethod
    async def _match_card_by_bill(
        cls,
        db: AsyncSession,
        user_id: uuid.UUID,
        alert: CardAlert,
        pay_date: date | None,
    ) -> CreditCard | None:
        """Pick the card an alert without a card number belongs to (Scapia).

        Preference: a card whose open bill equals the amount paid, otherwise the card whose
        bill is due closest to the payment date (within 30 days).
        """
        issuer_key = (alert.issuer or "").lower()
        conditions = [CreditCard.user_id == user_id, CreditCard.status == "active"]
        if issuer_key:
            conditions.append(CreditCard.issuer.ilike(f"%{issuer_key}%"))
        cards = list((await db.execute(select(CreditCard).where(*conditions))).scalars())
        if not cards:
            return None
        bills = {
            b.card_id: b
            for b in await PaymentService(db).get_cards_bill_status(user_id, today=pay_date)
        }
        for card in cards:
            bill = bills.get(card.id)
            if bill and bill.remaining_balance == alert.amount:
                return card
        best: tuple[int, CreditCard] | None = None
        for card in cards:
            bill = bills.get(card.id)
            if not bill or pay_date is None:
                continue
            gap = abs((bill.due_date - pay_date).days)
            if gap <= 30 and (best is None or gap < best[0]):
                best = (gap, card)
        return best[1] if best else None

    @classmethod
    async def _record_alert(
        cls,
        db: AsyncSession,
        connection: EmailConnection,
        meta: _MessageMeta,
        alert: CardAlert,
    ) -> tuple[str, CreditCard | None, str | None]:
        """Record an alert as a payment. Returns (import_status, card, error_message)."""
        pay_date: date = alert.txn_date or meta.received_at.date()
        card = await cls._match_card(db, connection.user_id, alert, pay_date)
        if not card:
            which = f"ending {alert.card_last_four}" if alert.card_last_four else f"for {alert.issuer or 'this issuer'}"
            return "failed", None, f"No active card {which} matches this alert."
        reference = f"gmail:{meta.msg_id}"[:100]

        latest_stmt = (
            await db.execute(
                select(Statement)
                .where(Statement.card_id == card.id, Statement.status == "imported")
                .order_by(Statement.statement_date.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if latest_stmt and pay_date <= latest_stmt.statement_date:
            return (
                "covered_by_statement",
                card,
                f"Already included in the {latest_stmt.statement_date:%d %b %Y} statement.",
            )

        window = timedelta(days=ALERT_DUPLICATE_WINDOW_DAYS)
        duplicate = (
            await db.execute(
                select(Payment.id).where(
                    Payment.card_id == card.id,
                    Payment.status == "completed",
                    (Payment.reference_number == reference)
                    | (
                        (Payment.amount == alert.amount)
                        & (Payment.payment_date >= pay_date - window)
                        & (Payment.payment_date <= pay_date + window)
                    ),
                )
            )
        ).first()
        if duplicate:
            return "skipped_duplicate", card, "Matching payment already recorded."

        await PaymentService(db).create_payment(
            connection.user_id,
            PaymentCreate(
                card_id=card.id,
                statement_id=latest_stmt.id if latest_stmt else None,
                payment_date=pay_date,
                amount=alert.amount,
                payment_method="other" if alert.kind == "payment" else "card_credit",
                reference_number=reference,
                notes=f"Auto-recorded from Gmail: {meta.subject}"[:500],
            ),
        )
        status = "payment_recorded" if alert.kind == "payment" else "credit_recorded"
        return status, card, None

    @classmethod
    async def _simulate_statement_sync(
        cls,
        db: AsyncSession,
        connection: EmailConnection,
    ) -> GmailSyncResponse:
        """Simulates finding and processing statement emails in sandbox environment."""
        # Find active user cards to match
        card_stmt = select(CreditCard).where(
            CreditCard.user_id == connection.user_id,
            CreditCard.status == "active",
        )
        cards = list((await db.execute(card_stmt)).scalars().all())

        if not cards:
            return GmailSyncResponse(
                connection_id=connection.id,
                email_address=connection.email_address,
                messages_found=0,
                attachments_downloaded=0,
                statements_created=0,
                duplicates_skipped=0,
                errors=["No active credit cards registered to match statements."],
            )

        card = cards[0]
        now = datetime.now(UTC).replace(tzinfo=None)
        sim_msg_id = f"sim_msg_{now.strftime('%Y%m%d%H%M')}_{uuid.uuid4().hex[:6]}"
        issuer_clean = card.issuer.replace(" ", "_")
        stmt_month = now.strftime("%b%Y")
        sim_filename = f"{issuer_clean}_{card.last_four_digits}_Statement_{stmt_month}.pdf"

        # Check if already simulated recently
        dup_check = (
            await db.execute(
                select(EmailImport).where(
                    EmailImport.connection_id == connection.id,
                    EmailImport.attachment_name == sim_filename,
                )
            )
        ).scalar_one_or_none()

        if dup_check:
            return GmailSyncResponse(
                connection_id=connection.id,
                email_address=connection.email_address,
                messages_found=1,
                attachments_downloaded=1,
                statements_created=0,
                duplicates_skipped=1,
                errors=[],
            )

        # Record simulated import audit entry
        sim_sha = hashlib.sha256(sim_filename.encode("utf-8")).hexdigest()
        imp = EmailImport(
            user_id=connection.user_id,
            connection_id=connection.id,
            card_id=card.id,
            message_id=sim_msg_id,
            sender=f"statements@{card.issuer.lower().replace(' ', '')}.com",
            subject=f"Your Credit Card E-Statement for Ending {card.last_four_digits}",
            received_at=now - timedelta(days=2),
            attachment_name=sim_filename,
            attachment_sha256=sim_sha,
            status="ingested",
        )
        db.add(imp)
        await db.commit()

        return GmailSyncResponse(
            connection_id=connection.id,
            email_address=connection.email_address,
            messages_found=1,
            attachments_downloaded=1,
            statements_created=1,
            duplicates_skipped=0,
            errors=[],
        )
