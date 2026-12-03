"""Transaction description cleaner, merchant extractor, and categorizer."""

from __future__ import annotations

import hashlib
import re
import uuid
from datetime import date
from decimal import Decimal

from app.parsers.merchants import UNCATEGORIZED, normalize_merchant


def clean_description(raw: str) -> str:
    """Strip card terminal codes, dates, transaction reference IDs and excess whitespace."""
    s = raw.strip()
    # Remove common bank prefixes
    s = re.sub(r"^(POS|ECOM|UPI|IMPS|NEFT|INB|VPS)[\s/:-]+", "", s, flags=re.IGNORECASE)
    # Remove reference code endings like /1234567890/TXN
    s = re.sub(r"[\s/]+[A-Z0-9]{10,}$", "", s)
    # Condense internal spaces
    s = re.sub(r"\s+", " ", s).strip()
    return s or raw.strip()


def extract_merchant_and_category(
    description: str, txn_type: str = "debit"
) -> tuple[str | None, str]:
    """Return (display name, category) for a description; (None, "Uncategorized") if unknown.

    Delegates to ``normalize_merchant`` - see ``app.parsers.merchants``.
    """
    info = normalize_merchant(description, txn_type)
    if info.category == UNCATEGORIZED:
        return None, UNCATEGORIZED
    return info.name, info.category


def generate_fingerprint(
    card_id: uuid.UUID,
    txn_date: date,
    amount: Decimal,
    txn_type: str,
    cleaned_desc: str,
) -> str:
    """Generate deterministic SHA-256 fingerprint for deduplication."""
    # Normalize amount to standard 4 decimal places
    amount_str = f"{amount:.4f}"
    content = f"{card_id}:{txn_date.isoformat()}:{amount_str}:{txn_type.lower()}:{cleaned_desc.lower()}"
    return hashlib.sha256(content.encode("utf-8")).hexdigest()
