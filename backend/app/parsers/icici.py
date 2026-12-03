"""ICICI Bank Credit Card statement parser adapter."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from typing import ClassVar

from app.parsers.base import BaseStatementParser, ParsedStatementData, RawTransaction


class ICICIStatementParser(BaseStatementParser):
    """Parser adapter for ICICI Bank credit card statements."""

    name: str = "icici"

    # Keywords to detect ICICI statements
    SIGNATURES: ClassVar[list[str]] = [
        "ICICI Bank",
        "icicibank.com",
        "Total Amount Due",
    ]

    # Date regex: DD/MM/YYYY or DD-MM-YYYY
    DATE_RE: ClassVar[re.Pattern[str]] = re.compile(r"(\d{2}[/-]\d{2}[/-]\d{4})")

    def can_parse(self, text: str) -> bool:
        lower = text.lower()
        return "icici bank" in lower or ("icici" in lower and "credit card" in lower)

    def _parse_date(self, date_str: str) -> date | None:
        clean = date_str.strip().replace("-", "/")
        formats = [
            "%d/%m/%Y",
            "%d/%b/%Y",
            "%Y/%m/%d",
            "%d/%m/%y",
            "%B %d, %Y",
            "%b %d, %Y",
            "%B %d %Y",
            "%b %d %Y",
            "%d %B %Y",
            "%d %b %Y",
        ]
        for fmt in formats:
            try:
                return datetime.strptime(clean, fmt).date()
            except ValueError:
                continue
        return None

    def _parse_amount(self, amt_str: str) -> Decimal:
        clean = re.sub(r"[^\d.]", "", amt_str.replace(",", "").strip())
        try:
            return Decimal(clean)
        except Exception:
            return Decimal("0")

    def parse(self, text: str, pages: list[str] | None = None) -> ParsedStatementData:
        data = ParsedStatementData(issuer="ICICI Bank")

        # 1. Extract Statement Date & Due Date (supports DD/MM/YYYY and verbal "November 15, 2026")
        date_pattern = (
            r"(?:[A-Za-z]+\s+\d{1,2},?\s+\d{4}"
            r"|\d{2}[/-]\d{2}[/-]\d{4}"
            r"|\d{1,2}\s+[A-Za-z]+,?\s+\d{4})"
        )

        # Restrict primary date extraction to page 1 / header (first 3500 chars) to avoid
        # matching illustrative dates in terms/conditions disclosures (e.g. MITC Late Payment table)
        first_page = pages[0] if (pages and len(pages) > 0) else text[:3500]

        # First: Check SPENDS OVERVIEW on page 1 (Statement Date followed immediately by Due Date)
        spends_dates = re.search(
            rf"SPENDS\s*OVERVIEW\s*[\n\s]+({date_pattern})\s*[\n\s]+({date_pattern})",
            first_page,
            re.IGNORECASE,
        )
        if spends_dates:
            data.statement_date = self._parse_date(spends_dates.group(1))
            data.due_date = self._parse_date(spends_dates.group(2))

        # Second: Statement Period if present (e.g. October 16, 2026 to November 15, 2026)
        period_match = re.search(
            rf"Statement\s*period\s*:\s*({date_pattern})\s*to\s*({date_pattern})",
            first_page,
            re.IGNORECASE,
        )
        if period_match:
            data.period_start = self._parse_date(period_match.group(1))
            data.period_end = self._parse_date(period_match.group(2))
            if not data.statement_date:
                data.statement_date = data.period_end

        # Third: Direct Statement Date & Payment Due Date matches within first page
        if not data.statement_date:
            stmt_date_match = re.search(
                rf"Statement\s*Date\s*[:\s\n]{{1,30}}({date_pattern})",
                first_page,
                re.IGNORECASE,
            )
            if stmt_date_match:
                data.statement_date = self._parse_date(stmt_date_match.group(1))

        if not data.due_date:
            due_date_match = re.search(
                rf"Payment\s*Due\s*Date\s*[:\s\n]{{1,30}}({date_pattern})",
                first_page,
                re.IGNORECASE,
            )
            if due_date_match:
                data.due_date = self._parse_date(due_date_match.group(1))

        # Fallback for full text if first_page didn't yield dates, filtering out MITC/terms
        if not data.statement_date:
            stmt_date_match = re.search(
                rf"Statement\s*Date\s*[:\s\n]{{1,30}}({date_pattern})",
                text,
                re.IGNORECASE,
            )
            if stmt_date_match:
                data.statement_date = self._parse_date(stmt_date_match.group(1))

        if not data.due_date:
            for match in re.finditer(
                rf"Payment\s*Due\s*Date\s*[:\s\n]{{1,30}}({date_pattern})",
                text,
                re.IGNORECASE,
            ):
                surrounding = text[
                    max(0, match.start() - 100) : min(len(text), match.end() + 100)
                ].lower()
                if (
                    "illustration" in surrounding
                    or "example" in surrounding
                    or "mitc" in surrounding
                ):
                    continue
                d = self._parse_date(match.group(1))
                if d:
                    data.due_date = d
                    break

        # 2. Extract Card Number & Last 4 Digits
        # Masked card numbers in statement (e.g. 4035XXXXXXXX9003, 6528XXXXXXXX5009)
        masked_cards = re.findall(r"\b([456]\d{3}[xX*]{4,12}(\d{4}))\b", text)
        if masked_cards:
            primary = masked_cards[0]
            for raw_num, last4 in masked_cards:
                if raw_num.startswith(("4", "5")):
                    primary = (raw_num, last4)
                    break
            data.card_last_four = primary[1]
            data.raw_metadata["card_number_raw"] = primary[0]
        else:
            card_match = re.search(r"\b(?:\d{4}[-\s]?)?[xX*]{4,12}[-\s]?(\d{4})\b", text)
            if card_match:
                data.card_last_four = card_match.group(1)

        # Detect card product name (e.g. Rubyx, Sapphiro, Coral)
        icici_products = (
            "Rubyx", "Sapphiro", "Emeralde", "Coral",
            "Amazon Pay", "Platinum", "Expressions",
        )
        for known in icici_products:
            if re.search(rf"\b{known}\b", text, re.IGNORECASE):
                data.raw_metadata["card_product"] = f"ICICI Bank {known} Card"
                break

        # 3. Extract Total Amount Due & Minimum Amount Due & Statement Summary Balances
        summary_row = re.search(
            r"Previous\s*Balance\s+Purchases\s*/\s*Charges[\s\S]*?"
            r"[`₹]?\s*([\d,]+\.\d{2})\s+[`₹]?\s*([\d,]+\.\d{2})\s+[`₹]?\s*([\d,]+\.\d{2})\s+[`₹]?\s*([\d,]+\.\d{2})",
            text,
            re.IGNORECASE,
        )
        if summary_row:
            data.opening_balance = self._parse_amount(summary_row.group(1))
            summary_charges = self._parse_amount(summary_row.group(2))
            data.closing_balance = summary_charges

        # Variant 1: Each amount directly follows its header on the next line
        # Total Amount due \n `2,183.01
        # Minimum Amount due \n 110.00
        direct_total = re.search(
            r"Total\s*Amount\s*due[^\d`₹\n]*\n\s*[`₹]?\s*([\d,]+\.\d{2})",
            text,
            re.IGNORECASE,
        )
        direct_min = re.search(
            r"Minimum\s*Amount\s*due[^\d`₹\n]*\n\s*[`₹]?\s*([\d,]+\.\d{2})",
            text,
            re.IGNORECASE,
        )
        if direct_total and direct_min:
            data.total_amount_due = self._parse_amount(direct_total.group(1))
            data.minimum_amount_due = self._parse_amount(direct_min.group(1))
        else:
            # Variant 2: Headers are together, followed by chart / other text,
            # then two consecutive numbers
            # (e.g. Total Amount due \n Minimum Amount due \n ... \n `110.00 \n `2,183.01)
            total_min_pair = re.search(
                r"Total\s*Amount\s*due[\s\S]{1,300}?`?\s*([\d,]+\.\d{2})[\s\n]+`?\s*([\d,]+\.\d{2})",
                text,
                re.IGNORECASE,
            )
            if total_min_pair:
                amt_a = self._parse_amount(total_min_pair.group(1))
                amt_b = self._parse_amount(total_min_pair.group(2))
                data.minimum_amount_due = min(amt_a, amt_b)
                data.total_amount_due = max(amt_a, amt_b)

        # Fallback if not found:
        if not data.total_amount_due:
            alt_due = re.search(
                r"(?:Total\s*Amount\s*Due|Purchases\s*/\s*Charges)\s*[:\s\n]+(?:INR|Rs\.?|₹|`)?\s*([\d,]+\.?\d*)",
                text,
                re.IGNORECASE,
            )
            if alt_due:
                data.total_amount_due = self._parse_amount(alt_due.group(1))

        if not data.minimum_amount_due:
            alt_min = re.search(
                r"Minimum\s*Amount\s*Due\s*[:\s\n]+(?:INR|Rs\.?|₹|`)?\s*([\d,]+\.?\d*)",
                text,
                re.IGNORECASE,
            )
            if alt_min:
                data.minimum_amount_due = self._parse_amount(alt_min.group(1))

        if not data.total_amount_due and summary_row:
            data.total_amount_due = self._parse_amount(summary_row.group(2))

        # 3b. Extract Credit Limit & Available Credit from CREDIT SUMMARY
        credit_summary_m = re.search(
            r"CREDIT\s*SUMMARY[\s\S]*?Credit\s*Limit[^\n]*\n\s*[`₹]?\s*([\d,]+\.\d{2})\s+[`₹]?\s*([\d,]+\.\d{2})",
            text,
            re.IGNORECASE,
        )
        if credit_summary_m:
            data.credit_limit = self._parse_amount(credit_summary_m.group(1))
            data.available_credit = self._parse_amount(credit_summary_m.group(2))
        else:
            limit_m = re.search(
                r"Credit\s*Limit[^\n\d]*[`₹]?\s*([\d,]+\.?\d*)",
                text,
                re.IGNORECASE,
            )
            if limit_m:
                data.credit_limit = self._parse_amount(limit_m.group(1))
            avail_m = re.search(
                r"Available\s*Credit[^\n\d]*[`₹]?\s*([\d,]+\.?\d*)",
                text,
                re.IGNORECASE,
            )
            if avail_m:
                data.available_credit = self._parse_amount(avail_m.group(1))

        # 4. Extract Transactions (with multiline row accumulation for wrapped descriptions)
        raw_lines = text.splitlines()
        # Each block is (text, card last four). The statement groups its rows under a masked
        # card-number header (e.g. "5241XXXXXXXX4001"), which names the card used for those rows.
        blocks: list[tuple[str, str | None]] = []
        curr_block: list[str] = []
        curr_block_card: str | None = None
        card: str | None = None
        date_start_re = re.compile(r"^(\d{2}[/-]\d{2}[/-]\d{4})\b")

        end_markers = (
            "CREDIT LIMIT",
            "AVAILABLE CREDIT",
            "STATEMENT SUMMARY",
            "CREDIT SUMMARY",
            "PAGE ",
            "INTERNATIONAL SPENDS",
            "TOTAL AMOUNT DUE",
            "GST NUMBER",
            "STATEMENT PERIOD",
            "CIN NO",
            "DOWNLOAD THE IMOBILE",
            "ACE YOUR DIGITAL BANKING",
        )

        for line in raw_lines:
            s = line.strip()
            if not s:
                continue

            s_upper = s.upper()
            card_header = re.match(r"^\d{4}[xX*]{4,}(\d{4})$", s)
            if card_header:
                card = card_header.group(1)
            if any(marker in s_upper for marker in end_markers) or bool(
                re.match(r"^\d{4}[xX*]{4,}", s)
            ):
                if curr_block:
                    blocks.append((" ".join(curr_block), curr_block_card))
                    curr_block = []
                continue

            if date_start_re.match(s):
                if curr_block:
                    blocks.append((" ".join(curr_block), curr_block_card))
                curr_block = [s]
                curr_block_card = card
            elif curr_block:
                curr_block.append(s)

        if curr_block:
            blocks.append((" ".join(curr_block), curr_block_card))

        row_num = 0
        total_debits = Decimal("0")
        total_credits = Decimal("0")

        # Flexible transaction matching:
        # Date [SerialNo/Ref] Description [RewardPts] [IntlAmt] Amount (CR/DR)
        txn_re = re.compile(
            r"^(\d{2}[/-]\d{2}[/-]\d{4})\s+(?:(\d{10,12})\s+)?(.+?)\s+(?:(\d+)\s+)?"
            r"(?:[\d,]+\.\d{2}\s+[A-Za-z]{3}\s+)?([\d,]+\.\d{2})\s*(CR|DR)?$",
            re.IGNORECASE,
        )

        for b, b_card in blocks:
            match = txn_re.match(b)
            if match:
                dt_str, _ser, desc, _pts, amt_str, indicator = match.groups()
            else:
                m_dt = date_start_re.match(b)
                m_amt = re.search(r"([\d,]+\.\d{2})\s*(CR|DR)?$", b, re.IGNORECASE)
                if m_dt and m_amt:
                    dt_str = m_dt.group(1)
                    amt_str = m_amt.group(1)
                    indicator = m_amt.group(2)
                    desc = b[m_dt.end() : m_amt.start()].strip()
                    desc = re.sub(r"^\d{10,12}\s+", "", desc)
                    desc = re.sub(r"\s+\d+$", "", desc)
                    desc = re.sub(r"\s+[\d,]+\.\d{2}\s+[A-Za-z]{3}$", "", desc)
                else:
                    continue

            txn_date = self._parse_date(dt_str)
            if not txn_date:
                continue

            # EMI schedule rows repeat dates inside the description
            # (e.g. "18/05/2026 3 12,180.95 ...").
            if re.search(r"\d{2}/\d{2}/\d{4}", desc):
                continue

            amount = self._parse_amount(amt_str)
            is_credit = False
            # The CR marker decides credits (ICICI counts these as payments). A refund without
            # CR is a debit on the statement's own totals, so "REFUND" is not a credit keyword.
            if indicator and indicator.upper() == "CR":
                is_credit = True
            elif "PAYMENT RECEIVED" in desc.upper():
                is_credit = True

            txn_type = "credit" if is_credit else "debit"
            if txn_type == "debit":
                total_debits += amount
            else:
                total_credits += amount

            row_num += 1
            data.transactions.append(
                RawTransaction(
                    date=txn_date,
                    description=desc.strip(),
                    amount=amount,
                    txn_type=txn_type,
                    source_row=row_num,
                    raw_text=b,
                    card_last_four=b_card,
                )
            )

        data.total_debits = total_debits
        data.total_credits = total_credits
        return data
