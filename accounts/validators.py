"""Phone number validation for Bangladeshi mobile numbers.

This module has no Django imports, so its unit tests run anywhere.

Accepted examples: ``01712345678``, ``+8801712345678``, ``8801712345678``,
``017-1234-5678`` (spaces, dashes and brackets are removed first).
"""
import re

_SEPARATORS = re.compile(r"[\s\-()]")
# Operator codes 013-019 followed by eight digits.
_BD_MOBILE = re.compile(r"^(?:\+?880|0)1[3-9]\d{8}$")


def normalize_phone(raw: str | None) -> str:
    """Remove spaces, dashes and brackets from a phone number."""
    return _SEPARATORS.sub("", raw or "")


def is_valid_bd_mobile(raw: str | None) -> bool:
    """Return True if ``raw`` is a valid Bangladeshi mobile number."""
    return bool(_BD_MOBILE.match(normalize_phone(raw)))
