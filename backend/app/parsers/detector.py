"""Statement parser registry, PDF text extractor, and detector."""

from __future__ import annotations

import io
import logging
from typing import Final

from pypdf import PdfReader

from app.parsers.axis import AxisStatementParser
from app.parsers.base import BaseStatementParser, ParsedStatementData
from app.parsers.generic import GenericStatementParser
from app.parsers.hdfc import HDFCStatementParser
from app.parsers.hsbc import HSBCStatementParser
from app.parsers.scapia import ScapiaStatementParser
from app.parsers.icici import ICICIStatementParser

logger = logging.getLogger(__name__)

# Patch pypdf to tolerate banking PDFs with slightly oversized font /Widths
# (e.g. Axis Bank: 257 > 256)
try:
    import pypdf.generic._font as pfont

    orig_check_entry_count = getattr(pfont.Font, "_Font__check_entry_count", None)
    if orig_check_entry_count is not None:

        def _permissive_check_entry_count(count: int, limit: int = 100_000) -> None:
            # Axis Bank and certain other bank statement PDFs have slightly oversized
            # simple font /Widths tables (e.g. 257 > 256) due to generator 1-based indexing.
            # Allow up to 1024 without throwing LimitReachedError.
            effective_limit = max(limit, 1024)
            if count > effective_limit:
                raise pfont.LimitReachedError(
                    f"Too many character widths: {count} > {effective_limit}."
                )

        setattr(pfont.Font, "_Font__check_entry_count", staticmethod(_permissive_check_entry_count))
except Exception as patch_exc:
    logger.debug("pypdf font patch skipped: %s", patch_exc)

# Registered parsers in priority order
PARSERS: Final[list[BaseStatementParser]] = [
    AxisStatementParser(),
    ICICIStatementParser(),
    HDFCStatementParser(),
    HSBCStatementParser(),
    ScapiaStatementParser(),
    GenericStatementParser(),
]


class EncryptedPDFError(Exception):
    """PDF is password-protected and no (valid) password was supplied."""

    def __init__(self, message: str, *, is_wrong_password: bool = False) -> None:
        super().__init__(message)
        self.is_wrong_password = is_wrong_password


def extract_text_from_pdf(
    pdf_bytes: bytes,
    password: str | None = None,
) -> tuple[str, list[str]]:
    """Extract raw text from PDF bytes.

    Args:
        pdf_bytes: Raw file content.
        password: Optional password for encrypted / password-protected PDFs.

    Returns:
        tuple of (full_text, list_of_page_texts)

    Raises:
        EncryptedPDFError: When the PDF is encrypted and no valid password was given.
    """
    reader = PdfReader(io.BytesIO(pdf_bytes))

    if reader.is_encrypted:
        decrypted = False

        # 1. Test empty password (for PDFs with permissions restrictions but open user access)
        try:
            if reader.decrypt("") != 0:
                decrypted = True
        except Exception:
            pass

        if not decrypted:
            if not password:
                raise EncryptedPDFError(
                    "This PDF statement is password-protected. Please provide the PDF password.",
                    is_wrong_password=False,
                )

            # 2. Build candidate variations (exact, stripped, lowercase, uppercase)
            candidates: list[str] = []
            clean_pwd = password.strip()
            for cand in (
                password,
                clean_pwd,
                password.lower(),
                password.upper(),
                clean_pwd.lower(),
                clean_pwd.upper(),
            ):
                if cand and cand not in candidates:
                    candidates.append(cand)

            for cand in candidates:
                try:
                    if reader.decrypt(cand) != 0:
                        decrypted = True
                        break
                except Exception:
                    continue

            if not decrypted:
                raise EncryptedPDFError(
                    "Incorrect PDF password. Please check the password and try again.",
                    is_wrong_password=True,
                )

    page_texts: list[str] = []
    for page in reader.pages:
        try:
            page_text = page.extract_text() or ""
        except Exception as exc:
            logger.warning("Error extracting text from PDF page: %s", exc)
            page_text = ""
        page_texts.append(page_text)

    full_text = "\n".join(page_texts)
    return full_text, page_texts


def detect_and_parse(
    pdf_bytes: bytes,
    password: str | None = None,
) -> tuple[ParsedStatementData, str]:
    """Extract text and parse using the best matching statement parser adapter.

    Args:
        pdf_bytes: Raw PDF file content.
        password: Optional password for encrypted / password-protected PDFs.

    Returns:
        tuple of (ParsedStatementData, parser_name)
    """
    full_text, pages = extract_text_from_pdf(pdf_bytes, password=password)

    for parser in PARSERS:
        if parser.can_parse(full_text):
            result = parser.parse(full_text, pages)
            return result, parser.name

    # Fallback to generic
    generic = GenericStatementParser()
    return generic.parse(full_text, pages), generic.name
