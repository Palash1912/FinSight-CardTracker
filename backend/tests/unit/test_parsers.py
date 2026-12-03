"""Unit tests for statement parser adapters and transaction normalizer."""

from __future__ import annotations

import io
import uuid
from datetime import date
from decimal import Decimal

import pytest
from pypdf import PdfWriter

from app.parsers.axis import AxisStatementParser
from app.parsers.detector import (
    EncryptedPDFError,
    detect_and_parse,
    extract_text_from_pdf,
)
from app.parsers.generic import GenericStatementParser
from app.parsers.hdfc import HDFCStatementParser
from app.parsers.hsbc import HSBCStatementParser
from app.parsers.icici import ICICIStatementParser
from app.parsers.normalizer import (
    clean_description,
    extract_merchant_and_category,
    generate_fingerprint,
)

SYNTHETIC_ICICI_TEXT = """
ICICI Bank Credit Card Statement
Card Number: 4315 XXXX XXXX 4589
Statement Date: 18/10/2026
Payment Due Date: 05/11/2026
Total Amount Due: Rs. 14,500.00
Minimum Amount Due: Rs. 1,500.00

DATE        TRANSACTION DETAILS               AMOUNT (INR)
15/10/2026  AMAZON PAY INDIA                  4,500.00
16/10/2026  SWIGGY BANGALORE                  850.00
17/10/2026  PAYMENT RECEIVED VIA UPI          10,000.00 CR
"""

SYNTHETIC_HDFC_TEXT = """
HDFC BANK Credit Card Statement
Account No: 5422 XXXX XXXX 9912
Statement Date: 20/09/2026
Payment Due Date: 10/10/2026
Total Dues: 18,250.50
Min. Amount Due: 1,825.00

Date        Transaction Description           Amount
12/09/2026  FLIPKART INTERNET PVT LTD         12,499.00
14/09/2026  UBER TRIP HELP.UBER.COM           450.50
18/09/2026  NETBANKING TRANSFER PAYMENT       5,000.00 Cr
"""

SYNTHETIC_HSBC_TEXT = """
HSBC Card Statement
Card Number: 4123 XXXX XXXX 7733
Statement Date: 25/08/2026
Payment Due Date: 15/09/2026
Total Payment Due: Rs. 6,800.00
Minimum Payment Due: Rs. 700.00

Date        Details                           Amount
20/08/2026  NETFLIX.COM                       649.00
22/08/2026  ZOMATO RESTAURANT                 1,250.00
24/08/2026  PAYMENT RECEIVED                  2,000.00 CR
"""


def test_icici_parser_metadata_and_transactions() -> None:
    parser = ICICIStatementParser()
    assert parser.can_parse(SYNTHETIC_ICICI_TEXT) is True

    parsed = parser.parse(SYNTHETIC_ICICI_TEXT)
    assert parsed.issuer == "ICICI Bank"
    assert parsed.statement_date == date(2026, 10, 18)
    assert parsed.due_date == date(2026, 11, 5)
    assert parsed.card_last_four == "4589"
    assert parsed.total_amount_due == Decimal("14500.00")
    assert parsed.minimum_amount_due == Decimal("1500.00")

    assert len(parsed.transactions) == 3
    # Check debits
    t1 = parsed.transactions[0]
    assert t1.date == date(2026, 10, 15)
    assert "AMAZON PAY" in t1.description
    assert t1.amount == Decimal("4500.00")
    assert t1.txn_type == "debit"

    # Check credit
    t3 = parsed.transactions[2]
    assert t3.amount == Decimal("10000.00")
    assert t3.txn_type == "credit"


def test_icici_rubyx_multiline_statement_with_verbal_dates() -> None:
    rubyx_text = """
    ICICI Bank Credit Cards - Rubyx
    CREDIT CARD STATEMENT
    MR PALASH PALASH
    Hadapsar Pune

    STATEMENT DATE
    November 15, 2026
    PAYMENT DUE DATE
    December 3, 2026

    STATEMENT SUMMARY
    Total Amount due
    `2,183.01
    Minimum Amount due
    110.00

    CREDIT SUMMARY
    Credit Limit (including cash) Available Credit (including cash) Cash Limit Available Cash
    `5,60,000.00 `5,57,816.99 `56,000.00 `56,000.00

    4035XXXXXXXX9003
    01/11/2026  14481600896  BBPS Payment received  0  6,168.99 CR

    6528XXXXXXXX5009
    16/10/2026  14372708770  UPI-665528314824-RT TOWER 11 IN  1  60.00
    17/10/2026  14384188484  UPI-665601607362-Pakwan 1 IN  2  100.00
    20/10/2026  14401001312  UPI-665907962404-PLAYO IN  6  342.26
    20/10/2026  14403132426  UPI-665912049894-DEEPAK D ASHARAT
    KUMBH IN  1  50.00
    20/10/2026  14403688232  UPI-665927079895-Janvi fr uit and vegit IN  0  35.00
    20/10/2026  14403720297  UPI-665914082509-RAMESH V ITTHAL
    NARWAD IN  0  20.00
    21/10/2026  14411291365  UPI-666015247709-BAKERS B ROWN IN  3  150.00
    21/10/2026  14411302336  UPI-666003227366-SHREE CH INTAMANI
    MED IN  0  35.00
    02/11/2026  14488042291  UPI-667225182384-Kamlesh IN  0  40.00
    08/11/2026  14528669920  UPI-667827278586-Dilip Ku mar IN  4  200.00
    08/11/2026  14528680712  UPI-667824274562-Babita IN  3  150.00
    11/11/2026  14544207523  UPI-668113625631-Harender yadav IN  2  100.00
    14/11/2026  14568656833  UPI-668411101935-AMIT KUM AR GUPTA IN  0  40.00
    14/11/2026  14568817547  UPI-668415118440-Shiv Dut t Sharma IN  2  110.00
    14/11/2026  14570467783  UPI-668401159611-Dominos Pizza IN  15  750.75
    """
    parser = ICICIStatementParser()
    assert parser.can_parse(rubyx_text) is True
    parsed = parser.parse(rubyx_text)

    assert parsed.card_last_four == "9003"
    assert parsed.statement_date == date(2026, 11, 15)
    assert parsed.due_date == date(2026, 12, 3)
    assert parsed.total_amount_due == Decimal("2183.01")
    assert parsed.minimum_amount_due == Decimal("110.00")
    assert parsed.credit_limit == Decimal("560000.00")
    assert parsed.available_credit == Decimal("557816.99")

    # 1 credit + 14 debits = 15 total transactions
    assert len(parsed.transactions) == 16  # 1 credit + 15 debits
    assert parsed.total_debits == Decimal("2183.01")
    assert parsed.total_credits == Decimal("6168.99")

    # Ensure the 3 previously missing transactions with wrapped lines are captured:
    deepak = next((t for t in parsed.transactions if "DEEPAK" in t.description), None)
    assert deepak is not None
    assert deepak.amount == Decimal("50.00")
    assert "KUMBH IN" in deepak.description

    ramesh = next((t for t in parsed.transactions if "RAMESH" in t.description), None)
    assert ramesh is not None
    assert ramesh.amount == Decimal("20.00")

    shree = next((t for t in parsed.transactions if "SHREE" in t.description), None)
    assert shree is not None
    assert shree.amount == Decimal("35.00")

    # Ensure AMIT KUMAR GUPTA and DOMINOS PIZZA are captured
    amit = next((t for t in parsed.transactions if "AMIT" in t.description), None)
    assert amit is not None
    assert amit.amount == Decimal("40.00")

    dominos = next((t for t in parsed.transactions if "Dominos Pizza" in t.description), None)
    assert dominos is not None
    assert dominos.amount == Decimal("750.75")


def test_icici_real_statement_layout_with_promotional_sms_and_page_footers() -> None:
    """Ensures 5676766 SMS promotion is not confused for card digits."""
    sample = """
    ICICI Bank Credit Cards
    CREDIT CARD STATEMENT
    STATEMENT DATE
    CREDIT SUMMARY
    + + -
    STATEMENT SUMMARY
    Invoice No: 1574151100358548
    Total Amount due
    Minimum Amount due
    Interest will be charged if your
    total amount due is not paid
    =
     Apparel/Grocery-21%
     Others-18%
     Dining-61%
    `110.00
    `2,183.01
    SPENDS OVERVIEW
    November 15, 2026
    December 3, 2026
    Date SerNo. Transaction Details Reward Points Intl.# amount Amount (in`)
    4035XXXXXXXX9003
    01/11/2026 14481600896 BBPS Payment received 0 6,168.99 CR
    6528XXXXXXXX5009
    16/10/2026 14372708770 UPI-665528314824-RT TOWER 11 IN 1 60.00
    14/11/2026 14568656833 UPI-668411101935-AMIT KUM AR GUPTA IN 0 40.00
    Credit Limit (Including cash) Available Credit (Including cash) Cash Limit Available Cash
    `5,60,000.00 `5,57,816.99 `56,000.00 `56,000.00
    Statement period : October 16, 2026 to November 15, 2026
    MR PALASH PALASH
    CREDIT CARD STATEMENT
    Page 1 of 10
    Previous Balance Purchases / Charges Cash Advances Payments / Credits
    `6,168.99 `2,183.01 `0.00 `6,168.99
    SMS iMobile to 5676766 to get the download link or give a missed call on 9222299998
    === PAGE 2 FULL TEXT ===
    Date SerNo. Transaction Details Reward Points Intl.# amount Amount (in`)
    14/11/2026 14568817547 UPI-668415118440-Shiv Dut t Sharma IN 2 110.00
    14/11/2026 14570467783 UPI-668401159611-Dominos Pizza IN 15 750.75
    # International Spends
    Page 2 of 10
    """
    parser = ICICIStatementParser()
    assert parser.can_parse(sample) is True
    res = parser.parse(sample)

    assert res.card_last_four == "9003"
    assert res.card_last_four != "6767"
    assert res.statement_date == date(2026, 11, 15)
    assert res.due_date == date(2026, 12, 3)
    assert res.total_amount_due == Decimal("2183.01")
    assert res.minimum_amount_due == Decimal("110.00")

    # Verify both end-of-page transactions were captured
    amit = next((t for t in res.transactions if "AMIT KUM" in t.description), None)
    assert amit is not None
    assert amit.amount == Decimal("40.00")

    dominos = next((t for t in res.transactions if "Dominos Pizza" in t.description), None)
    assert dominos is not None
    assert dominos.amount == Decimal("750.75")


def test_icici_amazon_pay_and_mitc_late_payment_table_exclusion() -> None:
    """Verifies ICICI parser ignores illustrative MITC dates and parses Amazon Pay correctly."""
    page1 = """
    ICICI Bank Credit Cards - Amazon Pay
    CREDIT CARD STATEMENT
    PAYMENT DUE DATE
    IMPORTANT MESSAGES
    STATEMENT DATE
    CREDIT SUMMARY
    Total Amount due
    Minimum Amount due
    `840.00
    `16,738.00
    SPENDS OVERVIEW
    November 12, 2026
    November 30, 2026
    Credit Limit (Including cash) Available Credit (Including cash) Cash Limit Available Cash
    `5,60,000.00 `5,43,262.00 `56,000.00 `56,000.00
    4315XXXXXXXX1008
    01/11/2026 14481600896 BBPS Payment received 0 2,500.00 CR
    10/11/2026 14568656833 Amazon Pay transaction 0 1,200.00
    """
    page6_mitc = """
    Most Important Terms and Conditions (MITC)
    Illustration of Late Payment Charges:
    1 Statement date: Sep 16, 2025
    2 Total amount due: Rs. 5000
    5 Payment due date: Oct 26, 2025
    """
    parser = ICICIStatementParser()
    assert parser.can_parse(page1) is True

    # Multi-page parse with pages list
    parsed = parser.parse(f"{page1}\n{page6_mitc}", pages=[page1, page6_mitc])
    assert parsed.card_last_four == "1008"
    assert parsed.statement_date == date(2026, 11, 12)
    assert parsed.due_date == date(2026, 11, 30)
    assert parsed.due_date != date(2025, 10, 26)
    assert parsed.credit_limit == Decimal("560000.00")
    assert parsed.available_credit == Decimal("543262.00")
    assert parsed.total_amount_due == Decimal("16738.00")
    assert parsed.minimum_amount_due == Decimal("840.00")

    # Single string parse (simulating raw un-split text)
    parsed_single = parser.parse(f"{page1}\n{page6_mitc}")
    assert parsed_single.statement_date == date(2026, 11, 12)
    assert parsed_single.due_date == date(2026, 11, 30)
    assert parsed_single.due_date != date(2025, 10, 26)
    assert parsed_single.credit_limit == Decimal("560000.00")
    assert parsed_single.available_credit == Decimal("543262.00")


def test_icici_international_transaction_multiline_refund() -> None:
    """Verifies ICICI parser handles multi-line foreign transactions and refunds correctly."""
    sample = """
    ICICI Bank Credit Cards - Rubyx
    CREDIT CARD STATEMENT
    STATEMENT DATE
    October 15, 2026
    PAYMENT DUE DATE
    November 3, 2026

    Previous Balance Purchases / Charges Cash Advances Payments / Credits
    `4,36,953.76 `6,168.99 `0.00 `4,36,953.76

    Total Amount due
    `6,168.99
    Minimum Amount due
    `310.00

    4035XXXXXXXX9003
    01/10/2026 14267627535 BBPS Payment received 0 3,69,998.07 CR
    5241XXXXXXXX4001
    12/09/2026 14191340825 STAYBRIDGE SUITES FINA DUBAI AE* 0 2529.82
    AED
    64,222.67 CR
    08/10/2026 14322630852 Flipkart Internet Pvt Bangalore IN 52 2,630.00
    6528XXXXXXXX5009
    18/09/2026 14190855439 UPI-662724408334-Parviom Technologies IN 0 30.00
    05/10/2026 14297698174 UPI-664408544409-SHREE CH INTAMANI
    MED IN
    0 35.00
    CREDIT SUMMARY
    Credit Limit (Including cash) Available Credit (Including cash) Cash Limit Available Cash
    `5,60,000.00 `5,53,831.01 `56,000.00 `56,000.00
    """
    parser = ICICIStatementParser()
    assert parser.can_parse(sample) is True
    parsed = parser.parse(sample)

    assert parsed.card_last_four == "9003"
    assert parsed.opening_balance == Decimal("436953.76")
    assert parsed.total_amount_due == Decimal("6168.99")

    # Verify transactions
    assert len(parsed.transactions) == 5

    # Check STAYBRIDGE SUITES is parsed as a credit of 64,222.67, not AED 2529.82 debit
    staybridge = next((t for t in parsed.transactions if "STAYBRIDGE" in t.description), None)
    assert staybridge is not None
    assert staybridge.amount == Decimal("64222.67")
    assert staybridge.txn_type == "credit"

    # Check SHREE CH INTAMANI MED multiline
    shree = next((t for t in parsed.transactions if "SHREE" in t.description), None)
    assert shree is not None
    assert shree.amount == Decimal("35.00")
    assert shree.txn_type == "debit"

    # Verify totals
    assert parsed.total_debits == Decimal("2695.00")  # 2630 + 30 + 35
    assert parsed.total_credits == Decimal("434220.74")  # 369998.07 + 64222.67



def test_hdfc_parser() -> None:
    parser = HDFCStatementParser()
    assert parser.can_parse(SYNTHETIC_HDFC_TEXT) is True

    parsed = parser.parse(SYNTHETIC_HDFC_TEXT)
    assert parsed.issuer == "HDFC Bank"
    assert parsed.statement_date == date(2026, 9, 20)
    assert parsed.due_date == date(2026, 10, 10)
    assert parsed.card_last_four == "9912"
    assert parsed.total_amount_due == Decimal("18250.50")

    assert len(parsed.transactions) == 3
    assert parsed.transactions[0].txn_type == "debit"
    assert parsed.transactions[2].txn_type == "credit"


def test_hsbc_parser() -> None:
    parser = HSBCStatementParser()
    assert parser.can_parse(SYNTHETIC_HSBC_TEXT) is True

    parsed = parser.parse(SYNTHETIC_HSBC_TEXT)
    assert parsed.card_last_four == "7733"
    assert parsed.total_amount_due == Decimal("6800.00")
    assert len(parsed.transactions) == 3


SYNTHETIC_HSBC_INDIA_PAGES = [
    """MR CARDHOLDER
07 JAN 2027 100.00
23 NOV 2026  To 22 DEC 2026 1,563.00 
200,000.00 40,000.00 
35xx xxxx xxxx 4321 35xx xxxx xxxx 8765
1,000.00 1,063.00 500.00 1,563.00 
1 of 5
HSBC RUPAY CASHBACK CARD
 Available Credit Limit           198,437.00
OPENING BALANCE 1,000.00
02DEC BBPS PMT BBPSDP216306UA8DBG1SN52M 1,000.00 CR
35xx xxxx xxxx 4321 CARDHOLDER
22NOV UPI 666121367229 KIRANA STORE 313.00
""",
    """23DEC CASHBACK CREDIT 400.00 CR
24DEC UPI 182640644292 Swiggy Dineout 750.00
TOTAL PURCHASE OUTSTANDING 1,563.00
22DEC NET OUTSTANDING BALANCE 1,563.00
""",
]


def test_hsbc_india_unlabelled_layout() -> None:
    parser = HSBCStatementParser()
    full_text = "\n".join(SYNTHETIC_HSBC_INDIA_PAGES)
    assert parser.can_parse(full_text) is True

    parsed = parser.parse(full_text, SYNTHETIC_HSBC_INDIA_PAGES)
    assert parsed.card_last_four == "4321"
    assert parsed.period_start == date(2026, 11, 23)
    assert parsed.statement_date == date(2026, 12, 22)
    assert parsed.due_date == date(2027, 1, 7)
    assert parsed.total_amount_due == Decimal("1563.00")
    assert parsed.minimum_amount_due == Decimal("100.00")
    assert parsed.credit_limit == Decimal("200000.00")
    assert parsed.available_credit == Decimal("198437.00")
    assert parsed.opening_balance == Decimal("1000.00")
    assert parsed.raw_metadata["card_product"] == "HSBC RuPay Cashback Card"
    assert parsed.raw_metadata["network"] == "rupay"

    txns = parsed.transactions
    assert len(txns) == 4
    assert [t.txn_type for t in txns] == ["credit", "debit", "credit", "debit"]
    assert txns[1].date == date(2026, 11, 22)
    assert txns[3].date == date(2026, 12, 24)
    assert txns[3].source_page == 2
    assert parsed.total_debits == Decimal("1063.00")
    assert parsed.total_credits == Decimal("1400.00")


def test_generic_parser() -> None:
    sample = """
    Billing Statement
    Date: 01/01/2026
    Due Date: 20/01/2026
    Total Amount Due: 5,000.00
    Card: **** **** **** 1122

    02/01/2026 BLINKIT GROCERIES 1,200.00
    05/01/2026 PAYMENT REFUND 300.00 CR
    """
    parser = GenericStatementParser()
    assert parser.can_parse(sample) is True
    parsed = parser.parse(sample)

    assert parsed.statement_date == date(2026, 1, 1)
    assert parsed.due_date == date(2026, 1, 20)
    assert parsed.card_last_four == "1122"
    assert len(parsed.transactions) == 2
    assert parsed.transactions[0].txn_type == "debit"
    assert parsed.transactions[1].txn_type == "credit"


def test_normalizer_clean_description() -> None:
    raw = "POS / SWIGGY BANGALORE / 872364827364"
    cleaned = clean_description(raw)
    assert "SWIGGY BANGALORE" in cleaned
    assert "POS" not in cleaned


def test_normalizer_merchant_and_category() -> None:
    merchant, cat = extract_merchant_and_category("AMZN Mktp US")
    assert merchant == "Amazon"
    assert cat == "Shopping"

    merchant, cat = extract_merchant_and_category("UBER INDIA TECHNOLOGIES")
    assert merchant == "Uber"
    assert cat == "Travel"

    merchant, cat = extract_merchant_and_category("UNKNOWN LOCAL STORE")
    assert merchant is None
    assert cat == "Uncategorized"


def test_fingerprint_deterministic_and_unique() -> None:
    cid = uuid.uuid4()
    d = date(2026, 10, 15)
    amt = Decimal("4500.00")

    fp1 = generate_fingerprint(cid, d, amt, "debit", "Amazon")
    fp2 = generate_fingerprint(cid, d, amt, "debit", "Amazon")
    fp3 = generate_fingerprint(cid, d, amt, "credit", "Amazon")

    assert fp1 == fp2  # Deterministic
    assert fp1 != fp3  # Different for credit vs debit


def _make_synthetic_encrypted_pdf(password: str) -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.encrypt(password)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_encrypted_pdf_without_password_raises_error() -> None:
    pdf_bytes = _make_synthetic_encrypted_pdf("testpw1")
    with pytest.raises(EncryptedPDFError) as exc_info:
        extract_text_from_pdf(pdf_bytes)
    assert "password-protected" in str(exc_info.value).lower()
    assert exc_info.value.is_wrong_password is False


def test_encrypted_pdf_with_wrong_password_raises_error() -> None:
    pdf_bytes = _make_synthetic_encrypted_pdf("testpw1")
    with pytest.raises(EncryptedPDFError) as exc_info:
        extract_text_from_pdf(pdf_bytes, password="wrongpassword")
    assert "incorrect" in str(exc_info.value).lower()
    assert exc_info.value.is_wrong_password is True


def test_encrypted_pdf_with_correct_password_succeeds() -> None:
    pdf_bytes = _make_synthetic_encrypted_pdf("testpw1")
    full_text, pages = extract_text_from_pdf(pdf_bytes, password="testpw1")
    assert isinstance(pages, list)
    assert len(pages) == 1


def test_encrypted_pdf_with_whitespace_and_case_variants() -> None:
    pdf_bytes = _make_synthetic_encrypted_pdf("TESTPW1")
    # Lowercase variant
    _, pages1 = extract_text_from_pdf(pdf_bytes, password="testpw1")
    assert len(pages1) == 1

    # Extra whitespace
    _, pages2 = extract_text_from_pdf(pdf_bytes, password="  TESTPW1  ")
    assert len(pages2) == 1


def test_detect_and_parse_with_encrypted_pdf() -> None:
    pdf_bytes = _make_synthetic_encrypted_pdf("testpw2")
    with pytest.raises(EncryptedPDFError):
        detect_and_parse(pdf_bytes)

    # Calling with correct password succeeds fallback parsing
    parsed, parser_name = detect_and_parse(pdf_bytes, password="testpw2")
    assert parsed is not None
    assert parser_name == "generic"


def test_axis_parser_flipkart_statement() -> None:
    # Exact extraction layout from pypdf on Axis Flipkart statement:
    sample_actual_pypdf = """
    Palash
    254 255, UPPER GROUND FLOOR POCKET,
    18, SECTOR 24, ROHINI, DELHI,
    DELHI 110085
    PAYMENT SUMMARY
    Total Payment Due Minimum Payment Due Statement Period
    Payment Due Date Statement Generation Date
    15/10/2026 - 13/11/2026 03/12/2026 13/11/20263,559.71   Dr 100.00   Dr
    Credit Card Number Credit Limit Available Credit Limit
    Available Cash Limit For hassle free payments register for
    Auto-Debit facility on 18605005555533467******0457 280,000.00 276,440.29 28,000.00
    Making only the minimum payment every
    month would result in the repayment stretching
    over years with consequent interest payment
    Previous Balance - Payments - Credits + Purchase + Charges =Total Payment Due
    35,335.79  Dr 35,335.79 1,766.00 5,325.71 0.00 0.00 3,559.71   Dr
    Account Summary
    DATE TRANSACTION DETAILS MERCHANT CATEGORY AMOUNT (Rs.) CASHBACK EARNED
       Card No: 533467******0457 Name Palash
    21/10/2026 STAR BAZAAR,PUNE                               DEPT STORES 452.10 Dr 4.00 Cr
    21/10/2026 KFC,,PUNE                                      RESTAURANTS 156.45 Dr 1.00 Cr
    22/10/2026 MC DONALDS,PUNE                                RESTAURANTS 129.16 Dr 1.00 Cr
    22/10/2026 MSW*INTERGLOBE AVIATIO,PUNE                    AIRLINES 3,200.00 Dr 32.00 Cr
    27/10/2026 FLIPKART PAYMENTS,GURGAON                      MISC STORE 578.00 Dr 28.00 Cr
    01/11/2026 BBPS PAYMENT RECEIVED - DP216305NZ47IQ11L2OR    35,335.79 Cr 0.00 Dr
    05/11/2026 FLIPKART PAYMENTS,GURGAON                      MISC STORE 386.00 Dr 19.00 Cr
    05/11/2026 FLIPKART PAYMENTS,GURGAON                      MISC STORE 424.00 Dr 21.00 Cr
    08/11/2026 CASHBACK CREDIT OCT26-FLIPKART:1751~POS:2~UBER_  1,766.00 Cr 0.00 Dr
    **** End of Statement ****
    Flipkart Axis Bank Credit Card Statement
    CASHBACK DETAILS
    Cashback Earned Cashback Credited
    106.00 1,766.00
    """
    parser = AxisStatementParser()
    assert parser.can_parse(sample_actual_pypdf) is True
    res = parser.parse(sample_actual_pypdf)

    assert res.issuer == "Axis Bank"
    assert res.card_last_four == "0457"
    assert res.raw_metadata.get("card_product") == "Flipkart Axis Bank Credit Card"
    assert res.raw_metadata.get("card_number_raw") == "533467******0457"
    assert res.total_amount_due == Decimal("3559.71")
    assert res.minimum_amount_due == Decimal("100.00")
    assert res.credit_limit == Decimal("280000.00")
    assert res.available_credit == Decimal("276440.29")
    assert res.statement_date == date(2026, 11, 13)
    assert res.due_date == date(2026, 12, 3)
    assert res.period_start == date(2026, 10, 15)
    assert res.period_end == date(2026, 11, 13)
    assert res.opening_balance == Decimal("35335.79")
    assert res.closing_balance == Decimal("3559.71")

    # Exactly 9 transactions: 7 debits (5,325.71) + 2 credits (35,335.79 + 1,766.00 = 37,101.79)
    # No fake transaction from the summary line
    assert len(res.transactions) == 9
    assert res.total_debits == Decimal("5325.71")
    assert res.total_credits == Decimal("37101.79")

    # Also test separated layout
    sample_separated = """
    AXIS BANK Credit Card
    PAYMENT SUMMARY
    Total Payment Due Minimum Payment Due Statement Period
    Payment Due Date Statement Generation Date
    3,559.71 Dr 100.00 Dr 15/10/2026 - 13/11/2026 03/12/2026 13/11/2026
    533467******0457 280,000.00 276,440.29 28,000.00
    DATE TRANSACTION DETAILS MERCHANT CATEGORY AMOUNT (Rs.) CASHBACK EARNED
    21/10/2026 STAR BAZAAR,PUNE DEPT STORES 452.10 Dr 4.00 Cr
    **** End of Statement ****
    """
    res2 = parser.parse(sample_separated)
    assert res2.total_amount_due == Decimal("3559.71")
    assert res2.minimum_amount_due == Decimal("100.00")
    assert res2.period_start == date(2026, 10, 15)
    assert res2.due_date == date(2026, 12, 3)
    assert len(res2.transactions) == 1


def test_pypdf_permissive_font_widths_patch() -> None:
    import pypdf.generic._font as pfont

    # Calling with 257 > 256 should not raise LimitReachedError
    pfont.Font._Font__check_entry_count(257, 256)


def test_hdfc_regalia_multiline_statement() -> None:
    hdfc_text = """
    HDFC Bank Regalia Credit Card
    PALASH VINOD KUMAR
    HOUSE NO. 254-255, ROHINI
    Credit Card No. 552260XXXXXX5325
    Alternate Account Number 0001012430001105322
    Statement Date 17 Nov, 2026
    Billing Period 18 Oct, 2026 - 17 Nov, 2026
    CKYC ID 20058217185765

    PREVIOUS STATEMENT DUES PAYMENTS/CREDITS RECEIVED PURCHASES/DEBIT
    FINANCE CHARGES TOTAL AMOUNT DUE
    C 16,399.98 - C 16,400.00 + C 1,142.00 + C 0.00 = C 1,142.00
    TOTAL CREDIT LIMIT AVAILABLE CREDIT LIMIT AVAILABLE CASH LIMIT MINIMUM DUE DUE DATE
    C 3,28,000 C 3,26,858 C 1,31,200 C 200.00 07 Dec, 2026

    Domestic Transactions
    DATE & TIME TRANSACTION DESCRIPTION REWARDS AMOUNT
    02/11/2026| 10:23 BPPY PYMT DP216306PBE8TKJFXFHK (Ref# 925126884339784) + C 16,400.00 l
    05/11/2026| 15:19 PYU*FlipkartBengaluru + 20 C 1,142.00 l
    """
    parser = HDFCStatementParser()
    assert parser.can_parse(hdfc_text) is True
    parsed = parser.parse(hdfc_text)

    assert parsed.issuer == "HDFC Bank"
    assert parsed.card_last_four == "5325"
    assert parsed.raw_metadata.get("card_product") == "HDFC Regalia Card"
    assert parsed.statement_date == date(2026, 11, 17)
    assert parsed.due_date == date(2026, 12, 7)
    assert parsed.period_start == date(2026, 10, 18)
    assert parsed.period_end == date(2026, 11, 17)
    assert parsed.total_amount_due == Decimal("1142.00")
    assert parsed.minimum_amount_due == Decimal("200.00")
    assert parsed.credit_limit == Decimal("328000")
    assert parsed.available_credit == Decimal("326858")
    assert parsed.opening_balance == Decimal("16399.98")

    assert len(parsed.transactions) == 2
    t1 = parsed.transactions[0]
    assert t1.date == date(2026, 11, 2)
    assert t1.txn_type == "credit"
    assert t1.amount == Decimal("16400.00")
    assert "BPPY PYMT" in t1.description

    t2 = parsed.transactions[1]
    assert t2.date == date(2026, 11, 5)
    assert t2.txn_type == "debit"
    assert t2.amount == Decimal("1142.00")
    assert "FlipkartBengaluru" in t2.description




def test_icici_statement_with_axis_bank_upi_text_is_not_axis() -> None:
    text = """
    ICICI Bank Credit Card Statement
    Total Amount Due 2,183.01
    15/11/2026 UPI/PAYEE/AXIS BANK/123456 500.00
    """
    assert not AxisStatementParser().can_parse(text)
