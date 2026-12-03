"""HDFC Bank Credit Card statement parser adapter."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from typing import ClassVar

from app.parsers.base import BaseStatementParser, ParsedStatementData, RawTransaction


class HDFCStatementParser(BaseStatementParser):
    """Parser adapter for HDFC Bank credit card statements."""

    name: str = "hdfc"

    SIGNATURES: ClassVar[list[str]] = [
        "HDFC Bank",
        "hdfcbank.com",
        "Total Amount Due",
    ]

    def can_parse(self, text: str) -> bool:
        lower = text.lower()
        return "hdfc bank" in lower or ("hdfc" in lower and "credit card" in lower)

    def _parse_date(self, date_str: str) -> date | None:
        clean = re.sub(r"[,]", " ", date_str.strip()).replace("-", "/")
        clean = re.sub(r"\s+", " ", clean)
        formats = [
            "%d/%m/%Y",
            "%d/%b/%Y",
            "%d/%B/%Y",
            "%Y/%m/%d",
            "%d/%m/%y",
            "%d %b %Y",
            "%d %B %Y",
            "%B %d %Y",
            "%b %d %Y",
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
            value = Decimal(clean)
        except Exception:
            return Decimal("0")
        # HDFC prints a credit balance as "C-1,155.02"; keep the sign so the balance reconciles.
        return -value if "-" in amt_str else value

    def parse(self, text: str, pages: list[str] | None = None) -> ParsedStatementData:
        data = ParsedStatementData(issuer="HDFC Bank")

        date_verbal = r"(?:\d{1,2}\s+[A-Za-z]+,?\s+\d{4}|\d{2}[/-]\d{2}[/-]\d{4})"

        # 1. Statement Date & Billing Period
        period_match = re.search(
            rf"Billing\s*Period[^\n]*\n[\s\S]*?({date_verbal})\s*(?:-|to)\s*({date_verbal})",
            text,
            re.IGNORECASE,
        )
        if not period_match:
            period_match = re.search(
                rf"Billing\s*Period\s*[:\s]+({date_verbal})\s*(?:-|to)\s*({date_verbal})",
                text,
                re.IGNORECASE,
            )
        if period_match:
            data.period_start = self._parse_date(period_match.group(1))
            data.period_end = self._parse_date(period_match.group(2))
            data.statement_date = data.period_end

        if not data.statement_date:
            stmt_date_match = re.search(
                rf"Statement\s*Date\s*[:\s-]+({date_verbal})",
                text,
                re.IGNORECASE,
            )
            if not stmt_date_match:
                stmt_date_match = re.search(
                    rf"Statement\s*Date[^\n\d]*\n[\s\S]*?({date_verbal})",
                    text,
                    re.IGNORECASE,
                )
            if stmt_date_match:
                data.statement_date = self._parse_date(stmt_date_match.group(1))

        # 2. Payment Due Date
        due_date_match = re.search(
            rf"(?:Payment\s*Due\s*Date|Due\s*Date)\s*[:\s-]+({date_verbal})",
            text,
            re.IGNORECASE,
        )
        if not due_date_match:
            due_date_match = re.search(
                rf"(?:Payment\s*Due\s*Date|Due\s*Date)[^\n\d]*\n\s*({date_verbal})",
                text,
                re.IGNORECASE,
            )
        if not due_date_match:
            due_date_match = re.search(
                rf"(?:Payment\s*Due\s*Date|Due\s*Date)[\s\S]{{0,150}}?({date_verbal})",
                text,
                re.IGNORECASE,
            )
        if due_date_match:
            data.due_date = self._parse_date(due_date_match.group(1))

        # 3. Card Number & Last 4 Digits
        masked_cards = re.findall(r"\b([456]\d{3,5}[xX*]{4,12}(\d{4}))\b", text)
        if masked_cards:
            data.card_last_four = masked_cards[0][1]
            data.raw_metadata["card_number_raw"] = masked_cards[0][0]
        else:
            card_match = re.search(
                r"(?:Card\s*No|Account\s*No|Card\s*Number|Alternate\s*Account|Credit\s*Card)"
                r"[^\n]*?(?:[xX*]+|\d{4})[^\n]*?(\d{4})",
                text,
                re.IGNORECASE,
            ) or re.search(r"\b(?:\d{4}[-\s]?)?[xX*]{4,12}[-\s]?(\d{4})\b", text)
            if card_match:
                data.card_last_four = card_match.group(1)

        # Detect card product name (e.g. Regalia, Millennia, Infinia)
        hdfc_products = (
            "Infinia",
            "Regalia",
            "Millennia",
            "Tata Neu",
            "MoneyBack",
            "Freedom",
            "Diners Club Black",
        )
        for known in hdfc_products:
            if re.search(rf"\b{known}\b", text, re.IGNORECASE):
                data.raw_metadata["card_product"] = f"HDFC {known} Card"
                break

        # Reward box: the points balance for this statement (ints, stored as strings).
        reward_m = re.search(
            r"Opening Balance\s+Feature\s*\+\s*Bonus Reward\s+Points Earned\s+Disbursed\s+Adjusted/Lapsed\s+"
            r"([\d,]+)\s+([\d,]+)\s+([\d,]+)\s+([\d,]+)",
            text,
        )
        if reward_m:
            opening, earned, disbursed, adjusted = (int(g.replace(",", "")) for g in reward_m.groups())
            data.raw_metadata["reward_box"] = {
                "opening_points": str(opening),
                "earned_points": str(earned),
                "disbursed_points": str(disbursed),
                "adjusted_points": str(adjusted),
                "closing_points": str(opening + earned - disbursed - adjusted),
            }

        # 4. Total Amount Due / Total Dues & Minimum Due
        total_due_match = re.search(
            r"=\s*[C₹`Rs\s]*([\d,]+\.\d{2})",
            text,
            re.IGNORECASE,
        )
        if not total_due_match:
            total_due_match = re.search(
                r"TOTAL\s*AMOUNT\s*DUE[^\n\d]*\n\s*[C₹`Rs\s]*(-?[\d,]+\.\d{2})",
                text,
                re.IGNORECASE,
            )
        if not total_due_match:
            total_due_match = re.search(
                r"(?:Total\s*Dues|Total\s*Amount\s*Due)\s*[:\s]+[C₹`Rs\s]*([\d,]+\.?\d*)",
                text,
                re.IGNORECASE,
            )
        if total_due_match:
            data.total_amount_due = self._parse_amount(total_due_match.group(1))

        min_due_match = re.search(
            r"MINIMUM\s*DUE[^\n\d]*\n\s*[C₹`Rs\s]*([\d,]+\.\d{2})",
            text,
            re.IGNORECASE,
        )
        if not min_due_match:
            min_due_match = re.search(
                rf"MINIMUM\s*DUE[\s\S]*?\n[^\n]*?[C₹`Rs\s]+([\d,]+\.\d{{2}})\s+{date_verbal}",
                text,
                re.IGNORECASE,
            )
        if not min_due_match:
            min_due_match = re.search(
                r"(?:Min\.?\s*Amount\s*Due|Minimum\s*Due)\s*[:\s]+[C₹`Rs\s]*([\d,]+\.?\d*)",
                text,
                re.IGNORECASE,
            )
        if min_due_match:
            data.minimum_amount_due = self._parse_amount(min_due_match.group(1))

        # 5. Extract Credit Limit & Available Credit
        limit_match = re.search(
            r"TOTAL\s*CREDIT\s*LIMIT[\s\S]*?AVAILABLE\s*CREDIT\s*LIMIT[\s\S]*?\n\s*"
            r"[C₹`Rs\s]*([\d,]+(?:\.\d{2})?)\s+[C₹`Rs\s]*([\d,]+(?:\.\d{2})?)",
            text,
            re.IGNORECASE,
        )
        if limit_match:
            data.credit_limit = self._parse_amount(limit_match.group(1))
            data.available_credit = self._parse_amount(limit_match.group(2))
        else:
            limit_single = re.search(
                r"(?:Total\s*Credit\s*Limit|Credit\s*Limit)\s*[:\s]+[C₹`Rs\s]*([\d,]+(?:\.\d{2})?)",
                text,
                re.IGNORECASE,
            )
            if limit_single:
                data.credit_limit = self._parse_amount(limit_single.group(1))

        # 6. Previous Statement Dues / Balances
        summary_match = re.search(
            r"PREVIOUS\s*STATEMENT\s*DUES[\s\S]*?\n\s*[C₹`Rs\s]*(-?[\d,]+\.\d{2})\s*[-+]",
            text,
            re.IGNORECASE,
        )
        if not summary_match:
            summary_match = re.search(
                r"PREVIOUS\s*STATEMENT\s*DUES[^\n]*\n\s*[C₹`Rs\s]*(-?[\d,]+\.\d{2})",
                text,
                re.IGNORECASE,
            )
        if not summary_match:
            summary_match = re.search(
                r"(?:Previous\s*Balance|Previous\s*Dues)\s*[:\s]+[C₹`Rs\s]*([\d,]+\.\d{2})",
                text,
                re.IGNORECASE,
            )
        if summary_match:
            data.opening_balance = self._parse_amount(summary_match.group(1))

        # 7. Extract Transactions
        lines = text.split("\n")
        row_num = 0
        total_debits = Decimal("0")
        total_credits = Decimal("0")

        # Format A (Modern HDFC Statement):
        # 02/11/2026| 10:23 BPPY PYMT DP216306PBE8TKJFXFHK (Ref# 925126884339784) +  C 16,400.00 l
        # 05/11/2026| 15:19 PYU*FlipkartBengaluru + 20  C 1,142.00 l
        txn_re_modern = re.compile(
            r"^(\d{2}[/-]\d{2}[/-]\d{4})(?:\|\s*\d{2}:\d{2})?\s+(.*?)\s+"
            r"(?:([+-])\s*)?[C₹`Rs\s]*([\d,]+\.\d{2})\s*[l\s]*(Cr|Dr)?$",
            re.IGNORECASE,
        )

        # Format B (Legacy/Synthetic HDFC Statement):
        # 15/10/2026 AMAZON PAY INDIA 4,500.00
        # 20/10/2026 PAYMENT RECEIVED 10,000.00 Cr
        txn_re_legacy = re.compile(
            r"^(\d{2}[/-]\d{2}[/-]\d{4})\s+(.+?)\s+([C₹`Rs\s]*[\d,]+\.\d{2})\s*(Cr|Dr)?$",
            re.IGNORECASE,
        )

        for line in lines:
            line_str = line.strip()
            if not line_str:
                continue

            # Try modern format first
            match = txn_re_modern.match(line_str)
            dt_str: str | None = None
            desc: str | None = None
            amt_str: str | None = None
            indicator: str | None = None
            sign: str | None = None

            if match:
                dt_str, raw_desc, sign, amt_str, indicator = match.groups()
                # Clean reward points from description end if present (e.g. "+ 20" or "20")
                desc = re.sub(r"\s+[+-]?\s*\d+\s*$", "", raw_desc).strip()
            else:
                legacy_match = txn_re_legacy.match(line_str)
                if legacy_match:
                    dt_str, desc, amt_str, indicator = legacy_match.groups()

            if dt_str and desc and amt_str:
                txn_date = self._parse_date(dt_str)
                if not txn_date:
                    continue

                amount = self._parse_amount(amt_str)
                is_credit = False
                if indicator and indicator.upper() == "CR":
                    is_credit = True
                elif sign == "+":
                    is_credit = True
                elif any(
                    k in desc.upper()
                    # Not bare "PAYMENT": merchants like "Reliance Payment Solut" are purchases.
                    for k in (
                        "NETBANKING TRANSFER",
                        "PYMT",
                        "BPPY",
                        "CC PAYMENT",
                        "PAYMENT RECEIVED",
                        "CREDIT RECEIVED",
                    )
                ):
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
                        raw_text=line_str,
                    )
                )

        data.total_debits = total_debits
        data.total_credits = total_credits
        return data
