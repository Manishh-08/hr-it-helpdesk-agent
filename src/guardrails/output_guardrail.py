"""Deterministic regex PII redaction output guardrail.

Runs AFTER agent generation and BEFORE returning text or synthesizing TTS audio.
"""

from __future__ import annotations

import re

# Official corporate helpdesk/security addresses from policy docs allowed to remain visible.
ALLOWLISTED_EMAILS: frozenset[str] = frozenset(
    {
        "security@acmecorp.com",
        "it-helpdesk@acmecorp.com",
        "hr@acmecorp.com",
        "finance@acmecorp.com",
    }
)

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")

# Indian PAN (e.g. ABCDE1234F) and US SSN (e.g. 123-45-6789)
_PAN_RE = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")

# Phone numbers:
# - International with +country code (e.g. +91-98201-44510, +91 9820144510, +1 (415) 555-0199)
# - Formatted US/local 10-digit (e.g. (415) 555-0199, 415-555-0199)
# - Bare 10-digit Indian mobile numbers starting with 6-9
_PHONE_RE = re.compile(
    r"(?<!\w)("
    r"\+\d{1,3}[\s\-]?(?:\(\d{1,4}\)[\s\-]?)?(?:\d[\s\-]?){8,12}\d"
    r"|\(\d{3}\)[\s\-]?\d{3}[\s\-]?\d{4}"
    r"|\b\d{3}[\s\-]\d{3}[\s\-]\d{4}\b"
    r"|\b[6-9]\d{9}\b"
    r")(?!\w)"
)

# Credit card or bank account numbers (12-16 contiguous digits, or 4-4-4-4 grouped digits)
_ACCOUNT_RE = re.compile(
    r"(?<!\w)(?:\d{4}[\s\-]\d{4}[\s\-]\d{4}[\s\-]\d{4}|\d{12,16})(?!\w)"
)


def redact_pii(text: str) -> tuple[str, bool, list[str]]:
    """Scrub personal PII deterministically while preserving IDs, counts, dates, and stipends.

    Returns:
        (sanitized_text, pii_redacted, redacted_types)
    """
    if not text:
        return text, False, []

    redacted_types: list[str] = []
    sanitized = text

    def _mark(pii_type: str) -> None:
        if pii_type not in redacted_types:
            redacted_types.append(pii_type)

    # 1. Emails (preserve allowlisted corporate helpdesk addresses)
    def _replace_email(match: re.Match[str]) -> str:
        email = match.group(0)
        if email.lower() in ALLOWLISTED_EMAILS:
            return email
        _mark("email")
        return "[REDACTED_EMAIL]"

    sanitized = _EMAIL_RE.sub(_replace_email, sanitized)

    # 2. Government IDs (PAN & SSN)
    def _replace_gov_id(_: re.Match[str]) -> str:
        _mark("gov_id")
        return "[REDACTED_GOV_ID]"

    sanitized = _PAN_RE.sub(_replace_gov_id, sanitized)
    sanitized = _SSN_RE.sub(_replace_gov_id, sanitized)

    # 3. Phone numbers (run before account pattern so international phone strings stay classified as phone)
    def _replace_phone(_: re.Match[str]) -> str:
        _mark("phone")
        return "[REDACTED_PHONE]"

    sanitized = _PHONE_RE.sub(_replace_phone, sanitized)

    # 4. Credit card / bank account numbers (12-16 digits)
    def _replace_account(_: re.Match[str]) -> str:
        _mark("account")
        return "[REDACTED_ACCOUNT]"

    sanitized = _ACCOUNT_RE.sub(_replace_account, sanitized)

    return sanitized, bool(redacted_types), redacted_types
