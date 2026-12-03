"""Credit-limit pooling.

Several cards from the same issuer share one credit limit (e.g. all ICICI cards share one
₹5.60L limit, both Scapia cards share one ₹3.36L limit). Summing the limit per card overstates
the total available credit, so the overall limit counts each issuer group once.
"""

from collections.abc import Iterable
from decimal import Decimal


def limit_group_key(issuer: str) -> str:
    """Group key for an issuer: its first word, lowercased ("ICICI Bank" and "ICICI" -> "icici")."""
    parts = issuer.strip().lower().split()
    return parts[0] if parts else ""


def pooled_credit_limit(cards: Iterable[tuple[str, Decimal]]) -> Decimal:
    """Total limit across cards, counting each shared-limit group once at its largest limit.

    ``cards`` is an iterable of ``(issuer, credit_limit)`` pairs.
    """
    by_group: dict[str, Decimal] = {}
    for issuer, limit in cards:
        key = limit_group_key(issuer)
        by_group[key] = max(by_group.get(key, Decimal("0")), Decimal(str(limit)))
    return sum(by_group.values(), Decimal("0"))
