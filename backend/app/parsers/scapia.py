"""Scapia (Federal Bank) credit card statement parser adapter.

Layout (text extracted after decryption):
- Header values are printed without labels, e.g. ``StatementDate`` then ``21 Sep 2026`` on the next line.
- Billing cycle is ``21Aug2026-20Sep2026`` (no spaces).
- Each transaction is ``dd-mm-yyyy·hh:mm <description>`` followed by an amount line ``₹1,270.49``.
  Long descriptions can wrap onto one extra line, and credits carry a ``+`` before the rupee sign.
- Page headers repeat the card numbers (``XXXXXXXXXXXX6651``) and the billing cycle between pages.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal

from app.parsers.base import BaseStatementParser, ParsedStatementData, RawTransaction

_AMT = r"([\d,]+\.\d{2})"

_BILLING_CYCLE_RE = re.compile(r"(\d{2}[A-Za-z]{3}\d{4})\s*-\s*(\d{2}[A-Za-z]{3}\d{4})")
_STATEMENT_DATE_RE = re.compile(r"StatementDate\s*\n?\s*(\d{2}\s+[A-Za-z]{3}\s+\d{4})")
_DUE_DATE_RE = re.compile(r"DueDate\s*\n?\s*(\d{2}\s+[A-Za-z]{3}\s+\d{4})")
_TOTAL_DUE_RE = re.compile(rf"TotalDue\s*\n?\s*₹\s*{_AMT}")
_MIN_DUE_RE = re.compile(rf"MinimumDue\s*\n?\s*₹\s*{_AMT}")
_TOTAL_LIMIT_RE = re.compile(rf"TotalLimit\s*\n?\s*₹\s*{_AMT}")
_AVAILABLE_RE = re.compile(rf"AvailableLimit\s*\n?\s*₹\s*{_AMT}")
_PREV_BAL_RE = re.compile(rf"Previousbalance\s*₹\s*{_AMT}")
_NEW_BAL_RE = re.compile(rf"Newbalance\s*₹\s*{_AMT}")
_CARD_RE = re.compile(r"XXXXXXXXXXXX(\d{4})")

# "19-08-2026·15:56 Myf*keetaDubaiAe"  (the separator is a middle dot, sometimes followed by a space)
_TXN_START_RE = re.compile(r"^(\d{2})-(\d{2})-(\d{4})\s*·\s*\d{1,2}:\d{2}\s+(.*?)\s*$")
# " ₹1,270.49" or " +₹4,138.12" on its own line
_AMT_ONLY_RE = re.compile(rf"^\s*(\+)?₹\s*{_AMT}\s*$")
# "06-09-2026·12:04 Billpayment Payment +₹4,138.12" (description and amount on one line; the August
# layout adds a trailing reward-points number, e.g. "20-07-2026·00:50 Raz*dominos ₹260.12 26")
_TXN_ONE_LINE_RE = re.compile(
    rf"^(\d{{2}})-(\d{{2}})-(\d{{4}})\s*·\s*\d{{1,2}}:\d{{2}}\s+(.*?)\s+(\+)?₹\s*{_AMT}(?:\s+\d+)?\s*$"
)
# Repeated page furniture to ignore while a transaction is open
_NOISE_RE = re.compile(
    r"^(Palash\w*|BillingCycle|Your Transactions|•|\s*•.*|\d{2}[A-Za-z]{3}\d{4}-\d{2}[A-Za-z]{3}\d{4})$"
)


def _parse_dmy(day: str, month: str, year: str) -> date | None:
    try:
        return date(int(year), int(month), int(day))
    except ValueError:
        return None


def _parse_amount(raw: str) -> Decimal:
    return Decimal(raw.replace(",", ""))


class ScapiaStatementParser(BaseStatementParser):
    """Parser adapter for Scapia (Federal Bank) credit card statements."""

    name: str = "scapia"

    def can_parse(self, text: str) -> bool:
        lower = text.lower()
        return "scapia" in lower and ("credit card" in lower or "billingcycle" in lower or "statement" in lower)

    def _parse_header(self, text: str, data: ParsedStatementData) -> None:
        cycle = _BILLING_CYCLE_RE.search(text)
        if cycle:
            data.period_start = datetime.strptime(cycle.group(1), "%d%b%Y").date()
            data.period_end = datetime.strptime(cycle.group(2), "%d%b%Y").date()

        stmt = _STATEMENT_DATE_RE.search(text)
        if stmt:
            data.statement_date = datetime.strptime(re.sub(r"\s+", " ", stmt.group(1)), "%d %b %Y").date()
        elif data.period_end:
            data.statement_date = data.period_end

        due = _DUE_DATE_RE.search(text)
        if due:
            data.due_date = datetime.strptime(re.sub(r"\s+", " ", due.group(1)), "%d %b %Y").date()

        for regex, attr in (
            (_TOTAL_DUE_RE, "total_amount_due"),
            (_MIN_DUE_RE, "minimum_amount_due"),
            (_TOTAL_LIMIT_RE, "credit_limit"),
            (_AVAILABLE_RE, "available_credit"),
            (_PREV_BAL_RE, "opening_balance"),
            (_NEW_BAL_RE, "closing_balance"),
        ):
            m = regex.search(text)
            if m:
                setattr(data, attr, _parse_amount(m.group(1)))

        card = _CARD_RE.search(text)
        if card:
            data.card_last_four = card.group(1)
            data.raw_metadata["card_number_raw"] = f"XXXXXXXXXXXX{card.group(1)}"

        data.raw_metadata["card_product"] = "Scapia Federal Credit Card"

        # Reward box: coins earned this statement ("Converted into 414 Scapia Coins"). The
        # statement prints no opening or closing balance, so only the earned figure is stored.
        earned_m = re.search(r"Converted\s*into\s*([\d,]+)\s*Scapia\s*Coins", text, re.IGNORECASE)
        if earned_m:
            data.raw_metadata["reward_box"] = {"earned_points": str(int(earned_m.group(1).replace(",", "")))}

    def parse(self, text: str, pages: list[str] | None = None) -> ParsedStatementData:
        data = ParsedStatementData(issuer="Scapia")
        self._parse_header(text, data)

        total_debits = Decimal("0")
        total_credits = Decimal("0")
        row_num = 0

        page_texts = pages or [text]
        for page_idx, page_text in enumerate(page_texts, start=1):
            pending: dict | None = None  # transaction whose amount line has not been seen yet

            def emit(txn_date: date, desc: str, amount: Decimal, is_credit: bool, raw: str) -> None:
                nonlocal total_debits, total_credits, row_num
                row_num += 1
                if is_credit:
                    total_credits += amount
                else:
                    total_debits += amount
                data.transactions.append(
                    RawTransaction(
                        date=txn_date,
                        description=re.sub(r"\s+", " ", desc).strip(),
                        amount=amount,
                        txn_type="credit" if is_credit else "debit",
                        source_page=page_idx if pages else None,
                        source_row=row_num,
                        raw_text=raw,
                    )
                )

            for raw_line in page_text.split("\n"):
                line = raw_line.strip()
                if not line:
                    continue

                one_line = _TXN_ONE_LINE_RE.match(line)
                if one_line and pending is None:
                    d, mo, y, desc, plus, amt = one_line.groups()
                    txn_date = _parse_dmy(d, mo, y)
                    if txn_date:
                        emit(txn_date, desc, _parse_amount(amt), bool(plus), line)
                    continue

                start = _TXN_START_RE.match(line)
                if start:
                    d, mo, y, desc = start.groups()
                    txn_date = _parse_dmy(d, mo, y)
                    pending = {"date": txn_date, "desc": desc, "raw": line} if txn_date else None
                    continue

                amt_only = _AMT_ONLY_RE.match(raw_line)
                if amt_only and pending is not None:
                    plus, amt = amt_only.groups()
                    emit(pending["date"], pending["desc"], _parse_amount(amt), bool(plus), pending["raw"])
                    pending = None
                    continue

                if pending is not None:
                    if _NOISE_RE.match(line):
                        continue
                    # Wrapped description continuation, e.g. "Ae" after "SeattleSupportServicAbudhabi"
                    if len(pending["desc"]) < 200:
                        pending["desc"] = f"{pending['desc']}{line}" if len(line) <= 4 else f"{pending['desc']} {line}"

        data.total_debits = total_debits
        data.total_credits = total_credits
        return data
