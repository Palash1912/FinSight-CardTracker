"""Merchant normalization: turn raw statement descriptions into a stable grouping key.

Pure functions only (no DB). Grouping key = upper-case alphanumerics of the cleaned
description, so PDF word-splits (``TEA ESSE NCE`` -> ``TEAESSENCE``) collapse together.
Known brands are mapped to a canonical key/name/category through ``MERCHANT_ALIASES``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True)
class MerchantInfo:
    key: str  # grouping key, e.g. "BIGBASKET" or "TEAESSENCECAFE"
    name: str  # display name, e.g. "BigBasket" or "Tea Essence Cafe"
    category: str  # e.g. "Groceries" / "Uncategorized"


UNCATEGORIZED: Final = "Uncategorized"

# (key regex matched against the alnum key, canonical name, category). First match wins.
# Credit-only rows are listed in CREDIT_ALIASES and never apply to debits.
MERCHANT_ALIASES: Final[list[tuple[re.Pattern[str], str, str]]] = [
    (re.compile(r"AMAZONPAY"), "Amazon Pay", "Shopping"),
    (re.compile(r"AMAZON|AMZN"), "Amazon", "Shopping"),
    (re.compile(r"FLIPKART"), "Flipkart", "Shopping"),
    (re.compile(r"MYNTRA"), "Myntra", "Shopping"),
    (re.compile(r"BLINKIT|BLINKCOMMERCE"), "Blinkit", "Groceries"),
    (re.compile(r"ZEPTO"), "Zepto", "Groceries"),
    (re.compile(r"BBNOW|BIGBASKET|INNOVATIVERETAIL"), "BigBasket", "Groceries"),
    (re.compile(r"INSTAMART"), "Swiggy Instamart", "Groceries"),
    (re.compile(r"AVENUESUPERMARTS|DMART"), "DMart", "Groceries"),
    (re.compile(r"SWIGGY|BUNDL"), "Swiggy", "Dining"),
    (re.compile(r"ZOMATO"), "Zomato", "Dining"),
    (re.compile(r"DOMINOS"), "Dominos", "Dining"),
    (re.compile(r"STARBUCKS"), "Starbucks", "Dining"),
    (re.compile(r"UBER"), "Uber", "Travel"),
    (re.compile(r"OLA(CABS)?$|ANITECH"), "Ola", "Travel"),
    (re.compile(r"RAPIDO"), "Rapido", "Travel"),
    (re.compile(r"DELHIMETRO|DMRC"), "Delhi Metro", "Travel"),
    (re.compile(r"MAKEMYTRIP|MMT"), "MakeMyTrip", "Travel"),
    (re.compile(r"IRCTC"), "IRCTC", "Travel"),
    (re.compile(r"INDIGO|INTERGLOBE"), "IndiGo", "Travel"),
    (re.compile(r"AIRINDIA"), "Air India", "Travel"),
    (re.compile(r"AKASA"), "Akasa Air", "Travel"),
    (re.compile(r"STAYBRIDGE"), "Staybridge Suites", "Travel"),
    (re.compile(r"HOLIDAYINN"), "Holiday Inn", "Travel"),
    (re.compile(r"MARRIOTT"), "Marriott", "Travel"),
    (re.compile(r"HYATT"), "Hyatt", "Travel"),
    (re.compile(r"OYO"), "OYO", "Travel"),
    (re.compile(r"TAJ"), "Taj Hotels", "Travel"),
    (re.compile(r"NETFLIX"), "Netflix", "Entertainment"),
    (re.compile(r"SPOTIFY"), "Spotify", "Entertainment"),
    (re.compile(r"HOTSTAR"), "Disney+ Hotstar", "Entertainment"),
    (re.compile(r"BOOKMYSHOW"), "BookMyShow", "Entertainment"),
    (re.compile(r"PLAYO"), "Playo", "Entertainment"),
    (re.compile(r"PVR"), "PVR INOX", "Entertainment"),
    (re.compile(r"INOX"), "PVR INOX", "Entertainment"),
    (re.compile(r"AIRTEL"), "Airtel", "Utilities"),
    (re.compile(r"JIO"), "Jio", "Utilities"),
    (re.compile(r"VODAFONE|VIBILL"), "Vodafone Idea", "Utilities"),
    (re.compile(r"BESCOM"), "BESCOM", "Utilities"),
    (re.compile(r"TATAPOWER"), "Tata Power", "Utilities"),
    (re.compile(r"BSES"), "BSES", "Utilities"),
    (re.compile(r"HPCL|BPCL|IOCL|INDIANOIL|SHELL|FUEL|PETROL"), "Fuel Station", "Fuel"),
    (
        re.compile(r"ANNUALFEE|LATEFEE|FINANCECHARGE|INTEREST|IGST|CGST|SGST|GST"),
        "Bank Charges",
        "Fees & Charges",
    ),
    (re.compile(r"CASHBACK"), "Cashback", "Rewards"),
    (re.compile(r"STARBAZAAR"), "Star Bazaar", "Groceries"),
    (re.compile(r"RAMESHWARAM"), "Rameshwaram Cafe", "Dining"),
    (re.compile(r"MCDONALD"), "McDonald's", "Dining"),
    (re.compile(r"CINEPOLIS"), "Cinepolis", "Entertainment"),
    (re.compile(r"LENSKART"), "Lenskart", "Shopping"),
]

# Only applied to credits: card bill payments are never "spend".
CREDIT_ALIASES: Final[list[tuple[re.Pattern[str], str, str]]] = [
    (
        re.compile(r"BBPS|BPPY|PAYMENTRECEIVED|AUTOPAY|PAYMENTTHANKYOU|NEFTPAYMENT"),
        "Card Payment",
        "Payment",
    ),
]

_REF_GROUP_RE = re.compile(r"\(REF#?[^)]*\)")
_PREFIX_RE = re.compile(r"^(UPI|POS|ECOM|IMPS|NEFT)[\s/:-]*")
_LONG_NUMBER_RE = re.compile(r"\b\d{6,}[-/]?")
_FOREIGN_AMOUNT_RE = re.compile(r"\s+\d+(\.\d+)?\s*(AED|USD)\b.*$")
_COUNTRY_TAIL_RE = re.compile(r"\s+(IN|IND|AE\*?|AED|USD)\b.*$")
_NOISE_WORDS_RE = re.compile(
    r"\b("
    r"BENGALURU|BANGALORE|MUMBAI|NEW DELHI|DELHI|GURGAON|GURUGRAM|NOIDA|PUNE|HYDERABAD"
    r"|CHENNAI|KOLKATA|DUBAI"
    r"|PVT|PRIVATE|PRIVAT|PRIV|LTD|LIMITED|LLP|TECHNOLOGIES|TECHNOLOGY|SERVICES|INDIA|CO"
    r")\b"
)


def _strip_noise(description: str) -> str:
    """Remove refs, prefixes, long numbers, country/currency tails, cities and corp suffixes."""
    s = description.upper()
    s = _REF_GROUP_RE.sub(" ", s)
    s = _PREFIX_RE.sub("", s.strip())
    s = re.sub(r"\b(UPI|POS|ECOM)\b", " ", s)
    s = _LONG_NUMBER_RE.sub(" ", s)
    s = _FOREIGN_AMOUNT_RE.sub("", s)
    s = _COUNTRY_TAIL_RE.sub("", s)
    s = _NOISE_WORDS_RE.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip()


def normalize_merchant(description: str, txn_type: str) -> MerchantInfo:
    """Return the grouping key, display name and category for a statement description."""
    spaced = _strip_noise(description)
    key = re.sub(r"[^A-Z0-9]", "", spaced)[:120]
    if not key:
        fallback = re.sub(r"[^A-Z0-9]", "", description.upper())[:120] or "UNKNOWN"
        name = description.strip()[:255] or "Unknown"
        return MerchantInfo(key=fallback, name=name, category=UNCATEGORIZED)

    aliases: list[tuple[re.Pattern[str], str, str]] = list(MERCHANT_ALIASES)
    if txn_type == "credit":
        aliases = CREDIT_ALIASES + aliases
    for pattern, name, category in aliases:
        if pattern.search(key):
            if category == "Payment" and txn_type != "credit":
                continue
            canonical_key = re.sub(r"[^A-Z0-9]", "", name.upper())
            return MerchantInfo(key=canonical_key, name=name, category=category)

    return MerchantInfo(key=key, name=spaced.title()[:255], category=UNCATEGORIZED)
