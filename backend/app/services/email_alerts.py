"""Parser for bank alert emails that report a payment or credit on a credit card.

Turns e-mails such as "We have received credits of ₹ 400.00 on your HSBC credit
card ending with 7069 on 24/11/2026" into a structured :class:`CardAlert`.
Spend alerts, OTPs and marketing mails return ``None``.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Literal

_CURRENCY = r"(?:₹|INR|Rs\.?)"
_AMOUNT = rf"{_CURRENCY}\s*([\d,]+(?:\.\d{{1,2}})?)"

_CREDIT_RE = re.compile(
    r"received\s+(?:a\s+)?credits?\b|cash\s*back|refund|reversal|reversed|credited\s+back",
    re.IGNORECASE,
)
_PAYMENT_RE = re.compile(
    r"payment\s+(?:of\s+)?(?:.{0,40}?)(?:has\s+been\s+|is\s+|was\s+)?(?:received|credited|successful)"
    r"|received\s+(?:your\s+|a\s+|the\s+)?payment"
    r"|payment\s+received"
    r"|thank\s+you\s+for\s+(?:your|the)\s+payment",
    re.IGNORECASE | re.DOTALL,
)
_SPEND_RE = re.compile(
    r"\bspent\b|has\s+been\s+used|debited\s+(?:from|on)\s+your|transaction\s+of\s+.{0,30}?\bat\b"
    r"|\bOTP\b|one\s+time\s+password",
    re.IGNORECASE | re.DOTALL,
)
_KEYED_AMOUNT_RE = re.compile(
    rf"(?:payment|credits?|amount|cashback|refund)\s+of\s+{_AMOUNT}"
    rf"|{_AMOUNT}\s+(?:has|have)\s+been\s+(?:received|credited)",
    re.IGNORECASE,
)
_ANY_AMOUNT_RE = re.compile(_AMOUNT, re.IGNORECASE)
_CARD_RE = re.compile(
    # Masked numbers appear as "XXXX 0457", "**** 0457", or "•••• 0457" (CRED mails use bullets).
    r"(?:ending\s+(?:with\s+|in\s+)?|[xX*•●\u2022\u25cf]{2,}[\s-]?)(\d{4})\b",
    re.IGNORECASE,
)
_DATE_PATTERNS: tuple[tuple[re.Pattern[str], tuple[str, ...]], ...] = (
    (re.compile(r"\b(\d{1,2}/\d{1,2}/\d{4})\b"), ("%d/%m/%Y",)),
    (re.compile(r"\b(\d{1,2}-\d{1,2}-\d{4})\b"), ("%d-%m-%Y",)),
    (re.compile(r"\b(\d{1,2}-[A-Za-z]{3}-\d{2,4})\b"), ("%d-%b-%Y", "%d-%b-%y")),
    (re.compile(r"\b(\d{1,2}\s+[A-Za-z]{3,9},?\s+\d{4})\b"), ("%d %b %Y", "%d %B %Y")),
)

_ISSUER_HINTS: tuple[tuple[str, str], ...] = (
    ("hsbc", "HSBC"),
    ("icici", "ICICI Bank"),
    ("hdfc", "HDFC Bank"),
    ("axis", "Axis Bank"),
    ("sbicard", "SBI Card"),
    ("scapia", "Scapia"),
)


@dataclass(frozen=True)
class CardAlert:
    kind: Literal["payment", "credit"]
    amount: Decimal
    card_last_four: str | None  # Scapia alerts carry no card number; matched by bill instead
    txn_date: date | None
    issuer: str | None


def html_to_text(raw_html: str) -> str:
    """Flatten an HTML e-mail body into whitespace-normalised plain text."""
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw_html)
    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"[ \t\r\f\v]+", " ", html.unescape(text)).strip()


def _parse_amount(raw: str) -> Decimal | None:
    try:
        value = Decimal(raw.replace(",", ""))
    except InvalidOperation:
        return None
    return value if value > 0 else None


def _parse_date(text: str) -> date | None:
    for pattern, formats in _DATE_PATTERNS:
        match = pattern.search(text)
        if not match:
            continue
        candidate = re.sub(r"\s+", " ", match.group(1).replace(",", ""))
        for fmt in formats:
            try:
                return datetime.strptime(candidate.title(), fmt).date()
            except ValueError:
                continue
    return None


def detect_issuer(sender: str, text: str) -> str | None:
    haystack = f"{sender} {text[:300]}".lower()
    for needle, issuer in _ISSUER_HINTS:
        if needle in haystack:
            return issuer
    return None


def parse_card_alert(subject: str, sender: str, body: str) -> CardAlert | None:
    """Extract a payment/credit event from a bank alert e-mail, if it is one."""
    text = re.sub(r"\s+", " ", f"{subject}. {body}")

    if _CREDIT_RE.search(text):
        kind: Literal["payment", "credit"] = "credit"
    elif _PAYMENT_RE.search(text):
        kind = "payment"
    else:
        return None
    if _SPEND_RE.search(text) and not re.search(r"received|credited", text, re.IGNORECASE):
        return None

    amount_match = _KEYED_AMOUNT_RE.search(text) or _ANY_AMOUNT_RE.search(text)
    card_match = _CARD_RE.search(text)
    issuer = detect_issuer(sender, text)
    # Scapia's repayment e-mails name the card only as "Scapia Federal Credit Card" (no number).
    if not card_match and issuer != "Scapia":
        return None
    if not amount_match:
        return None
    amount = _parse_amount(next(g for g in amount_match.groups() if g))
    if amount is None:
        return None

    return CardAlert(
        kind=kind,
        amount=amount,
        card_last_four=card_match.group(1) if card_match else None,
        txn_date=_parse_date(text),
        issuer=issuer,
    )
