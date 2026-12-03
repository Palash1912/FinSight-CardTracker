"""Axis Bank Credit Card statement parser adapter."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from typing import ClassVar

from app.parsers.base import BaseStatementParser, ParsedStatementData, RawTransaction

AXIS_MARKERS = ("axis bank credit card", "axis bank ltd", "axis bank limited", "axisbank.com")
OTHER_ISSUER_MARKERS = ("icici bank", "hdfc bank", "hsbc")

class AxisStatementParser(BaseStatementParser):
    """Parser adapter for Axis Bank credit card statements (e.g. Flipkart, Magnus, Atlas)."""

    name: str = "axis"

    # Keywords to detect Axis Bank statements
    SIGNATURES: ClassVar[list[str]] = [
        "Axis Bank",
        "axisbank.com",
        "Total Payment Due",
        "Flipkart Axis Bank",
    ]

    def can_parse(self, text: str) -> bool:
        lower = text.lower()
        # ICICI/HDFC/HSBC statements mention "AXIS BANK" inside UPI descriptions, so require an
        # Axis-specific phrase and make sure no other issuer is named before it.
        strong_positions = [
            lower.find(marker) for marker in AXIS_MARKERS if marker in lower
        ]
        if not strong_positions:
            return False
        first_axis = min(strong_positions)
        other_positions = [lower.find(marker) for marker in OTHER_ISSUER_MARKERS if marker in lower]
        return not any(pos < first_axis for pos in other_positions)

    def _parse_date(self, date_str: str) -> date | None:
        clean = date_str.strip().replace("-", "/")
        formats = [
            "%d/%m/%Y",
            "%d/%b/%Y",
            "%Y/%m/%d",
            "%d/%m/%y",
            "%B %d, %Y",
            "%b %d, %Y",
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

    @staticmethod
    def _signed(amount: Decimal, indicator: str | None) -> Decimal:
        """Axis prints a credit balance as '... Cr'. Keep it negative so the balance reconciles."""
        if indicator and indicator.upper() == "CR":
            return -amount
        return amount

    def parse(self, text: str, pages: list[str] | None = None) -> ParsedStatementData:
        data = ParsedStatementData(issuer="Axis Bank")

        # 1. Extract Card Number & Last 4 Digits
        # Common Axis masked formats: 533467******0457 or 5334 67** **** 0457
        card_match = re.search(
            r"\b(\d{6}[*xX]{4,8}(\d{4}))\b", text
        ) or re.search(
            r"\b(\d{4}[*xX]{8,12}(\d{4}))\b", text
        ) or re.search(
            r"(?:Card\s*No|Credit\s*Card\s*Number|Account\s*No)[^\n]*?(?:[xX*]+|\d{4})[^\n]*?(\d{4})",
            text,
            re.IGNORECASE,
        )
        if card_match:
            data.card_last_four = (
                card_match.group(2)
                if len(card_match.groups()) >= 2
                else card_match.group(1)
            )
            data.raw_metadata["card_number_raw"] = card_match.group(1)

        # Detect card product name (e.g. Flipkart, Magnus, Atlas, Ace, Neo, Privilege)
        axis_products = (
            "Flipkart", "Magnus", "Atlas", "Ace", "Neo",
            "Privilege", "Select", "My Zone", "Aura",
            "Vistara", "IndianOil", "Rewards", "Titanium",
        )
        for known in axis_products:
            if re.search(rf"\b{known}\b", text, re.IGNORECASE):
                if known.lower() == "flipkart":
                    data.raw_metadata["card_product"] = "Flipkart Axis Bank Credit Card"
                else:
                    data.raw_metadata["card_product"] = f"Axis Bank {known} Card"
                break

        # 2. Extract Dates & Amounts from Horizontal PAYMENT SUMMARY table
        # Variant A (Dates first, glued/separated amounts):
        # e.g.: 15/10/2026 - 13/11/2026 03/12/2026 13/11/20263,559.71 Dr 100.00 Dr
        summary_m_dates_first = re.search(
            r"(\d{2}[/-]\d{2}[/-]\d{4})\s*-\s*(\d{2}[/-]\d{2}[/-]\d{4})\s+"
            r"(\d{2}[/-]\d{2}[/-]\d{4})\s+(\d{2}[/-]\d{2}[/-]\d{4})\s*"
            r"([\d,]+\.\d{2})\s*(Dr|Cr)?\s+([\d,]+\.\d{2})\s*(?:Dr|Cr)?",
            text,
        )

        # Variant B (Amounts first, then dates):
        # e.g.: 3,559.71 Dr 100.00 Dr 15/10/2026 - 13/11/2026 03/12/2026 13/11/2026
        summary_m_amounts_first = re.search(
            r"([\d,]+\.\d{2})\s*(?:Dr|Cr)?\s+([\d,]+\.\d{2})\s*(?:Dr|Cr)?\s+"
            r"(\d{2}[/-]\d{2}[/-]\d{4})\s*-\s*(\d{2}[/-]\d{2}[/-]\d{4})\s+"
            r"(\d{2}[/-]\d{2}[/-]\d{4})\s+(\d{2}[/-]\d{2}[/-]\d{4})",
            text,
        )

        if summary_m_dates_first:
            data.period_start = self._parse_date(summary_m_dates_first.group(1))
            data.period_end = self._parse_date(summary_m_dates_first.group(2))
            data.due_date = self._parse_date(summary_m_dates_first.group(3))
            data.statement_date = self._parse_date(summary_m_dates_first.group(4))
            data.total_amount_due = self._signed(
                self._parse_amount(summary_m_dates_first.group(5)),
                summary_m_dates_first.group(6),
            )
            data.minimum_amount_due = self._parse_amount(summary_m_dates_first.group(7))
        elif summary_m_amounts_first:
            data.total_amount_due = self._parse_amount(summary_m_amounts_first.group(1))
            data.minimum_amount_due = self._parse_amount(summary_m_amounts_first.group(2))
            data.period_start = self._parse_date(summary_m_amounts_first.group(3))
            data.period_end = self._parse_date(summary_m_amounts_first.group(4))
            data.due_date = self._parse_date(summary_m_amounts_first.group(5))
            data.statement_date = self._parse_date(summary_m_amounts_first.group(6))
        else:
            # Fallback for individual field patterns
            total_due_m = re.search(
                r"(?:^|[^=\n])\bTotal\s*Payment\s*Due\s*[:\s]+(?:INR|Rs\.?|₹|`)?\s*([\d,]+\.\d{2})",
                text,
                re.IGNORECASE,
            )
            if total_due_m:
                data.total_amount_due = self._parse_amount(total_due_m.group(1))

            min_due_m = re.search(
                r"(?:^|[^=\n])\bMinimum\s*Payment\s*Due\s*[:\s]+(?:INR|Rs\.?|₹|`)?\s*([\d,]+\.\d{2})",
                text,
                re.IGNORECASE,
            )
            if min_due_m:
                data.minimum_amount_due = self._parse_amount(min_due_m.group(1))

            period_m = re.search(
                r"Statement\s*Period\s*[:\s\n]+(\d{2}[/-]\d{2}[/-]\d{4})\s*-\s*(\d{2}[/-]\d{2}[/-]\d{4})",
                text,
                re.IGNORECASE,
            )
            if period_m:
                data.period_start = self._parse_date(period_m.group(1))
                data.period_end = self._parse_date(period_m.group(2))
                data.statement_date = data.period_end

            due_date_m = re.search(
                r"Payment\s*Due\s*Date\s*[:\s\n]+(\d{2}[/-]\d{2}[/-]\d{4})",
                text,
                re.IGNORECASE,
            )
            if due_date_m:
                data.due_date = self._parse_date(due_date_m.group(1))

            stmt_date_m = re.search(
                r"Statement\s*(?:Generation\s*)?Date\s*[:\s\n]+(\d{2}[/-]\d{2}[/-]\d{4})",
                text,
                re.IGNORECASE,
            )
            if stmt_date_m and not data.statement_date:
                data.statement_date = self._parse_date(stmt_date_m.group(1))

        # 3. Extract Balances from Account Summary Row
        # Prev Balance - Payments - Credits + Purchase + Advance + Debits = Total Due
        summary_row = re.search(
            r"Previous\s*Balance[\s\S]*?=\s*Total\s*Payment\s*Due[\s\n]+"
            r"([\d,]+\.\d{2})\s*(Dr|Cr)?\s+([\d,]+\.\d{2})\s+([\d,]+\.\d{2})\s+"
            r"([\d,]+\.\d{2})\s+([\d,]+\.\d{2})\s+([\d,]+\.\d{2})\s+([\d,]+\.\d{2})",
            text,
            re.IGNORECASE,
        )
        if summary_row:
            data.opening_balance = self._signed(
                self._parse_amount(summary_row.group(1)), summary_row.group(2)
            )
            data.closing_balance = self._parse_amount(summary_row.group(8))
            if not data.total_amount_due:
                data.total_amount_due = self._parse_amount(summary_row.group(8))

        # 3b. Extract Credit Limit & Available Credit Limit
        # Format in Axis statements:
        # Credit Card Number Credit Limit Available Credit Limit Available Cash Limit
        # 533467******0457 280,000.00 276,440.29 28,000.00
        axis_limit_m = re.search(
            r"[*xX]{4,8}\d{4}\s+([\d,]+\.\d{2})\s+([\d,]+\.\d{2})",
            text,
        )
        if axis_limit_m:
            data.credit_limit = self._parse_amount(axis_limit_m.group(1))
            data.available_credit = self._parse_amount(axis_limit_m.group(2))
        else:
            axis_limit_fallback = re.search(
                r"Credit\s*Limit[^\n\d]*[:\s]+(?:INR|Rs\.?|₹|`)?\s*([\d,]+\.?\d*)",
                text,
                re.IGNORECASE,
            )
            if axis_limit_fallback:
                data.credit_limit = self._parse_amount(axis_limit_fallback.group(1))
            axis_avail_fallback = re.search(
                r"Available\s*Credit(?:\s*Limit)?[^\n\d]*[:\s]+(?:INR|Rs\.?|₹|`)?\s*([\d,]+\.?\d*)",
                text,
                re.IGNORECASE,
            )
            if axis_avail_fallback:
                data.available_credit = self._parse_amount(axis_avail_fallback.group(1))

        # 4. Extract Transactions
        # Common line format in Axis statements:
        # DATE  TRANSACTION DETAILS  [MERCHANT CATEGORY]  AMOUNT (Rs.) (Dr/Cr)  [CASHBACK (Cr/Dr)]
        # e.g.: 21/10/2026 STAR BAZAAR,PUNE DEPT STORES 452.10 Dr 4.00 Cr
        txn_re = re.compile(
            r"^(\d{2}[/-]\d{2}[/-]\d{4})\s+(.+?)\s+([\d,]+\.\d{2})\s*(Dr|Cr)(?:\s+[\d,]+\.\d{2}\s*(?:Cr|Dr))?$",
            re.IGNORECASE,
        )

        end_markers = (
            "END OF STATEMENT",
            "CASHBACK DETAILS",
            "IMPORTANT MESSAGE",
            "CONTACT US",
            "INSTANT CASHBACK",
            "FOR HASSLE FREE PAYMENTS",
        )

        lines = text.splitlines()
        in_transactions = False
        row_num = 0
        total_debits = Decimal("0")
        total_credits = Decimal("0")

        for line in lines:
            s = line.strip()
            if not s:
                continue

            s_upper = s.upper()

            # Start transaction section detection
            if "DATE" in s_upper and "TRANSACTION DETAILS" in s_upper:
                in_transactions = True
                continue

            # End markers
            if in_transactions and any(marker in s_upper for marker in end_markers):
                in_transactions = False
                break

            if not in_transactions:
                continue

            # Skip header or card/name metadata lines
            if "CARD NO" in s_upper or "NAME" in s_upper:
                continue

            match = txn_re.match(s)
            if not match:
                continue

            dt_str, desc, amt_str, indicator = match.groups()
            txn_date = self._parse_date(dt_str)
            if not txn_date:
                continue

            amount = self._parse_amount(amt_str)
            desc_upper = desc.upper()
            is_credit = False
            credit_keywords = ("PAYMENT RECEIVED", "CASHBACK CREDIT", "REFUND")
            if indicator.upper() == "CR" or any(kw in desc_upper for kw in credit_keywords):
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
                    raw_text=s,
                )
            )

        data.total_debits = total_debits
        data.total_credits = total_credits
        return data
