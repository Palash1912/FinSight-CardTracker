"""HSBC Credit Card statement parser adapter.

Supports the HSBC India e-statement layout, where the header values are printed
without labels and transaction rows carry only day + month (e.g. ``22OCT``), as
well as a simpler labelled layout (``Statement Date: dd/mm/yyyy``).
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from decimal import Decimal

from app.parsers.base import BaseStatementParser, ParsedStatementData, RawTransaction

_AMT = r"([\d,]+\.\d{2})"
_LONG_DATE = r"(\d{2}\s+[A-Z]{3}\s+\d{4})"

# "23 OCT 2026  To 22 NOV 2026 7,636.24"
_PERIOD_RE = re.compile(rf"{_LONG_DATE}\s+To\s+{_LONG_DATE}\s+{_AMT}", re.IGNORECASE)
# "07 DEC 2026 100.00" (payment due date + minimum due)
_DUE_RE = re.compile(rf"^\s*{_LONG_DATE}\s+{_AMT}\s*$", re.IGNORECASE | re.MULTILINE)
# "439,000.00 87,800.00" (credit limit + cash limit)
_LIMITS_RE = re.compile(rf"^\s*{_AMT}\s+{_AMT}\s*$", re.MULTILINE)
# "5,989.34 8,036.24 6,389.34 7,636.24" (opening, debits, credits, closing)
_SUMMARY_RE = re.compile(rf"^\s*{_AMT}\s+{_AMT}\s+{_AMT}\s+{_AMT}\s*$", re.MULTILINE)
# "35xx xxxx xxxx 7069"
_MASKED_CARD_RE = re.compile(r"\b(\d{2,6}[xX*]{2}[xX*\s]{8,16}?(\d{4}))\b")
_AVAILABLE_RE = re.compile(rf"Available Credit Limit\s+{_AMT}", re.IGNORECASE)
_PRODUCT_RE = re.compile(r"^\s*(HSBC\s+[A-Z+ ]*?CARD)\s*$", re.MULTILINE)

# "22OCT UPI 666121367229 VINAYAK 313.00" / "02NOV BBPS PMT ... 5,989.34 CR"
_SHORT_TXN_RE = re.compile(
    rf"^(\d{{2}})([A-Z]{{3}})\s+(.+?)\s+{_AMT}(?:\s+(CR))?\s*$", re.IGNORECASE
)
# "20/08/2026  NETFLIX.COM  649.00 CR"
_LONG_TXN_RE = re.compile(
    rf"^(\d{{2}}[/-]\d{{2}}[/-]\d{{4}})\s+(.+?)\s+{_AMT}\s*(CR|DR)?$", re.IGNORECASE
)
_NON_TXN_DESC = ("NET OUTSTANDING BALANCE", "OPENING BALANCE")

_PRODUCT_WORDS = {"HSBC": "HSBC", "RUPAY": "RuPay", "VISA": "Visa", "LIVE+": "Live+"}


class HSBCStatementParser(BaseStatementParser):
    """Parser adapter for HSBC credit card statements."""

    name: str = "hsbc"

    def can_parse(self, text: str) -> bool:
        lower = text.lower()
        return "hsbc" in lower and ("card" in lower or "statement" in lower)

    def _parse_date(self, date_str: str) -> date | None:
        clean = re.sub(r"\s+", " ", date_str.replace("-", "/")).strip()
        for fmt in ("%d/%m/%Y", "%d %b %Y"):
            try:
                return datetime.strptime(clean.title(), fmt).date()
            except ValueError:
                continue
        return None

    def _parse_amount(self, amt_str: str) -> Decimal:
        clean = amt_str.replace(",", "").strip()
        try:
            return Decimal(clean)
        except Exception:
            return Decimal("0")

    def _infer_date(self, day: str, month: str, period_end: date | None) -> date | None:
        """Resolve a year-less ``DDMON`` date against the statement period end."""
        ref = period_end or date.today()
        try:
            candidate = datetime.strptime(f"{day} {month.title()} {ref.year}", "%d %b %Y").date()
        except ValueError:
            return None
        if candidate > ref + timedelta(days=31):
            candidate = candidate.replace(year=candidate.year - 1)
        return candidate

    def _parse_header(self, text: str, data: ParsedStatementData) -> None:
        period_m = _PERIOD_RE.search(text)
        if period_m:
            data.period_start = self._parse_date(period_m.group(1))
            data.period_end = self._parse_date(period_m.group(2))
            data.statement_date = data.period_end
            data.total_amount_due = self._parse_amount(period_m.group(3))

        due_m = _DUE_RE.search(text)
        if due_m:
            data.due_date = self._parse_date(due_m.group(1))
            data.minimum_amount_due = self._parse_amount(due_m.group(2))

        limits_m = _LIMITS_RE.search(text)
        if limits_m:
            data.credit_limit = self._parse_amount(limits_m.group(1))
            data.raw_metadata["cash_limit"] = str(self._parse_amount(limits_m.group(2)))

        summary_m = _SUMMARY_RE.search(text)
        if summary_m:
            data.opening_balance = self._parse_amount(summary_m.group(1))
            data.closing_balance = self._parse_amount(summary_m.group(4))
            data.raw_metadata["summary_debits"] = str(self._parse_amount(summary_m.group(2)))
            data.raw_metadata["summary_credits"] = str(self._parse_amount(summary_m.group(3)))

        available_m = _AVAILABLE_RE.search(text)
        if available_m:
            data.available_credit = self._parse_amount(available_m.group(1))

        product_m = _PRODUCT_RE.search(text)
        if product_m:
            words = product_m.group(1).split()
            data.raw_metadata["card_product"] = " ".join(
                _PRODUCT_WORDS.get(w.upper(), w.title()) for w in words
            )
            if "RUPAY" in product_m.group(1).upper():
                data.raw_metadata["network"] = "rupay"

    def _parse_labelled_header(self, text: str, data: ParsedStatementData) -> None:
        if not data.statement_date:
            m = re.search(r"Statement Date\s*[:\s]+(\d{2}[/-]\d{2}[/-]\d{4})", text, re.I)
            if m:
                data.statement_date = self._parse_date(m.group(1))
        if not data.due_date:
            m = re.search(r"Payment Due Date\s*[:\s]+(\d{2}[/-]\d{2}[/-]\d{4})", text, re.I)
            if m:
                data.due_date = self._parse_date(m.group(1))
        if data.total_amount_due is None:
            m = re.search(
                rf"(?:Total Payment Due|Closing Balance)\s*[:\s]+(?:INR|Rs\.?|₹)?\s*{_AMT}",
                text,
                re.I,
            )
            if m:
                data.total_amount_due = self._parse_amount(m.group(1))
        if data.minimum_amount_due is None:
            m = re.search(
                rf"Minimum Payment Due\s*[:\s]+(?:INR|Rs\.?|₹)?\s*{_AMT}", text, re.I
            )
            if m:
                data.minimum_amount_due = self._parse_amount(m.group(1))

    def _parse_card_number(self, text: str, data: ParsedStatementData) -> None:
        masked_m = _MASKED_CARD_RE.search(text)
        if masked_m:
            data.card_last_four = masked_m.group(2)
            data.raw_metadata["card_number_raw"] = re.sub(r"\s+", "", masked_m.group(1))
            return
        labelled_m = re.search(
            r"(?:Card\s*No|Card\s*Number|Primary\s*Card)[^\n]*?[xX*]{4}[^\n]*?(\d{4})\b",
            text,
            re.IGNORECASE,
        )
        if labelled_m:
            data.card_last_four = labelled_m.group(1)

    def parse(self, text: str, pages: list[str] | None = None) -> ParsedStatementData:
        data = ParsedStatementData(issuer="HSBC")

        self._parse_header(text, data)
        self._parse_labelled_header(text, data)
        self._parse_card_number(text, data)

        page_texts = pages or [text]
        row_num = 0
        total_debits = Decimal("0")
        total_credits = Decimal("0")

        for page_idx, page_text in enumerate(page_texts, start=1):
            for line in page_text.split("\n"):
                line_str = line.strip()
                if not line_str:
                    continue

                txn_date: date | None = None
                desc = ""
                amt_str = ""
                is_credit = False

                short_m = _SHORT_TXN_RE.match(line_str)
                long_m = None if short_m else _LONG_TXN_RE.match(line_str)
                if short_m:
                    day, month, desc, amt_str, cr = short_m.groups()
                    txn_date = self._infer_date(day, month, data.period_end)
                    is_credit = bool(cr)
                elif long_m:
                    dt_str, desc, amt_str, indicator = long_m.groups()
                    txn_date = self._parse_date(dt_str)
                    is_credit = bool(indicator and indicator.upper() == "CR")
                else:
                    continue

                desc = re.sub(r"\s+", " ", desc).strip()
                if not txn_date or desc.upper().startswith(_NON_TXN_DESC):
                    continue

                amount = self._parse_amount(amt_str)
                txn_type = "credit" if is_credit else "debit"
                if is_credit:
                    total_credits += amount
                else:
                    total_debits += amount

                row_num += 1
                data.transactions.append(
                    RawTransaction(
                        date=txn_date,
                        description=desc,
                        amount=amount,
                        txn_type=txn_type,
                        source_page=page_idx if pages else None,
                        source_row=row_num,
                        raw_text=line_str,
                    )
                )

        data.total_debits = total_debits
        data.total_credits = total_credits
        return data
