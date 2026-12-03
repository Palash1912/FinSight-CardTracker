"""API tests for encrypted statement uploads — /api/v1/statements/upload."""

from __future__ import annotations

import io

import httpx
from pypdf import PdfWriter


def _make_synthetic_encrypted_pdf(password: str) -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.encrypt(password)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


async def test_upload_encrypted_statement_without_password_fails(
    api_client: httpx.AsyncClient,
) -> None:
    # 1. Create a card
    card_resp = await api_client.post(
        "/api/v1/cards",
        json={
            "issuer": "HDFC Bank",
            "card_name": "Regalia",
            "network": "visa",
            "last_four_digits": "1234",
            "billing_cycle_day": 15,
            "payment_due_days": 20,
            "credit_limit": "150000.00",
        },
    )
    assert card_resp.status_code == 201
    card_id = card_resp.json()["id"]

    # 2. Generate encrypted PDF
    pdf_bytes = _make_synthetic_encrypted_pdf("secret123")

    # 3. Attempt upload without password
    files = {"file": ("statement.pdf", pdf_bytes, "application/pdf")}
    data = {"card_id": card_id}
    resp = await api_client.post("/api/v1/statements/upload", files=files, data=data)
    assert resp.status_code == 422
    assert "password-protected" in resp.json()["detail"].lower()


async def test_upload_encrypted_statement_with_wrong_password_fails(
    api_client: httpx.AsyncClient,
) -> None:
    # 1. Create a card
    card_resp = await api_client.post(
        "/api/v1/cards",
        json={
            "issuer": "ICICI Bank",
            "card_name": "Sapphiro",
            "network": "mastercard",
            "last_four_digits": "4321",
            "billing_cycle_day": 10,
            "payment_due_days": 20,
            "credit_limit": "200000.00",
        },
    )
    assert card_resp.status_code == 201
    card_id = card_resp.json()["id"]

    # 2. Generate encrypted PDF
    pdf_bytes = _make_synthetic_encrypted_pdf("secret123")

    # 3. Attempt upload with wrong password
    files = {"file": ("icici_stmt.pdf", pdf_bytes, "application/pdf")}
    data = {"card_id": card_id, "pdf_password": "wrongpassword"}
    resp = await api_client.post("/api/v1/statements/upload", files=files, data=data)
    assert resp.status_code == 422
    assert "incorrect" in resp.json()["detail"].lower()


async def test_upload_encrypted_statement_with_correct_password_succeeds(
    api_client: httpx.AsyncClient,
) -> None:
    # 1. Create a card
    card_resp = await api_client.post(
        "/api/v1/cards",
        json={
            "issuer": "Axis Bank",
            "card_name": "Magnus",
            "network": "visa",
            "last_four_digits": "8888",
            "billing_cycle_day": 20,
            "payment_due_days": 20,
            "credit_limit": "500000.00",
        },
    )
    assert card_resp.status_code == 201
    card_id = card_resp.json()["id"]

    # 2. Generate encrypted PDF
    pdf_bytes = _make_synthetic_encrypted_pdf("AXIS8888")

    # 3. Upload with password (including lowercase or space variation to test resilience)
    files = {"file": ("axis_statement.pdf", pdf_bytes, "application/pdf")}
    data = {"card_id": card_id, "pdf_password": "  axis8888  "}
    resp = await api_client.post("/api/v1/statements/upload", files=files, data=data)
    assert resp.status_code == 201
    result = resp.json()
    assert result["card_id"] == card_id
    assert result["status"] == "pending_review"


async def test_upload_encrypted_statement_auto_provisions_card_when_no_cards_exist(
    api_client: httpx.AsyncClient,
) -> None:
    # User does NOT create any card first; FinSight should auto-provision it from the statement
    pdf_bytes = _make_synthetic_encrypted_pdf("testpw3")

    files = {
        "file": (
            "4035XXXXXXXX9003_358548_Retail_Rubyx_NORM.pdf",
            pdf_bytes,
            "application/pdf",
        )
    }
    data = {"pdf_password": "testpw3"}
    resp = await api_client.post("/api/v1/statements/upload", files=files, data=data)
    assert resp.status_code == 201
    result = resp.json()
    assert result["card_id"] is not None
    assert result["status"] == "pending_review"

    # Verify the card was auto-created
    cards_resp = await api_client.get("/api/v1/cards")
    assert cards_resp.status_code == 200
    cards = cards_resp.json()
    matched_card = next((c for c in cards if c["id"] == result["card_id"]), None)
    assert matched_card is not None
    assert matched_card["last_four_digits"] == "9003"
    assert matched_card["network"] == "visa"
    assert "Rubyx" in matched_card["card_name"] or "ICICI" in matched_card["issuer"]
