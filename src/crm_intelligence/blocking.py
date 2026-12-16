"""Deterministic string normalization and inverted index blocking."""

from __future__ import annotations

import re
import urllib.parse
import jellyfish
from src.crm_intelligence.schemas import NormalizedAccount

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.2.1"
__last_modified__: str = "2026-12-16"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261216-H4-REV1"
# ─────────────────────────────────────────────────────────────

_LEGAL_SUFFIXES_PATTERN: re.Pattern[str] = re.compile(
    r"\b(inc|incorporated|llc|corp|corporation|ltd|limited|gmbh|co|company|sa|pty\s*ltd)\b|\bs\.p\.a\.?",
    re.IGNORECASE,
)
_NON_ALPHANUMERIC_PATTERN: re.Pattern[str] = re.compile(r"[^\w\s]", re.UNICODE)
_WHITESPACE_PATTERN: re.Pattern[str] = re.compile(r"\s+")
_NON_DIGIT_PATTERN: re.Pattern[str] = re.compile(r"\D")
_EXTENSION_SPLIT_PATTERN: re.Pattern[str] = re.compile(r"\b(?:x|ext|extension)\b|x\d+$", re.IGNORECASE)


def normalize_company_name(name: str | None) -> str:
    """Strip legal suffixes, non-alphanumeric noise, and excess whitespace.

    Args:
        name: Raw company name string or None.

    Returns:
        Cleaned, lowercased string without legal entity suffixes.
    """
    if not name or not isinstance(name, str):
        return ""
    lowered = name.lower().strip()
    without_suffixes = _LEGAL_SUFFIXES_PATTERN.sub("", lowered)
    cleaned = _NON_ALPHANUMERIC_PATTERN.sub(" ", without_suffixes)
    normalized = _WHITESPACE_PATTERN.sub(" ", cleaned).strip()
    return normalized


def normalize_domain(domain: str | None) -> str | None:
    """Strip protocols, www., and URL paths to isolate core FQDN.

    Args:
        domain: Raw domain or URL string or None.

    Returns:
        Cleaned lowercased root domain or None if invalid/empty.
    """
    if not domain or not isinstance(domain, str):
        return None
    raw = domain.strip().lower()
    if not raw:
        return None
    if "://" not in raw:
        raw = f"http://{raw}"
    try:
        parsed = urllib.parse.urlparse(raw)
        netloc = parsed.netloc or parsed.path.split("/")[0]
        netloc = netloc.split(":")[0]  # Strip port if present
        if netloc.startswith("www."):
            netloc = netloc[4:]
        netloc = netloc.strip(".")
        return netloc if "." in netloc and len(netloc) >= 3 else None
    except Exception:
        return None


def extract_phone_digits(phone: str | None) -> str | None:
    """Extract trailing 7 numeric digits for regional-agnostic matching, ignoring extensions.

    Args:
        phone: Raw phone number string or None.

    Returns:
        String containing trailing 7 digits, or None if fewer than 7 digits present.
    """
    if not phone or not isinstance(phone, str):
        return None
    # Strip extension tokens and trailing extension digits before extraction
    base_phone = _EXTENSION_SPLIT_PATTERN.split(phone.strip())[0]
    digits = _NON_DIGIT_PATTERN.sub("", base_phone)
    return digits[-7:] if len(digits) >= 7 else None


def generate_phonetic_key(normalized_name: str | None) -> str:
    """Compute Metaphone primary code on first token of company name.

    Normalizes initial silent 'p' before 'f' (e.g., 'pfizer' -> 'fizer') so that
    homophonic stems match into identical blocking bins.

    Args:
        normalized_name: Normalized company name string.

    Returns:
        Phonetic key string, or 'UNKNOWN' if input is empty or invalid.
    """
    if not normalized_name or not isinstance(normalized_name, str):
        return "UNKNOWN"
    tokens = normalized_name.strip().split()
    if not tokens:
        return "UNKNOWN"
    first_token = tokens[0].lower()
    if not first_token.isalpha():
        return "UNKNOWN"

    # Normalize leading silent 'p' before 'f' for metaphone compatibility
    if first_token.startswith("pf"):
        first_token = "f" + first_token[2:]

    try:
        key = jellyfish.metaphone(first_token)
        return key if key else "UNKNOWN"
    except Exception:
        return "UNKNOWN"


def build_blocking_index(accounts: list[NormalizedAccount]) -> dict[str, set[str]]:
    """Construct multi-key inverted index mapping blocking keys to account IDs.

    Args:
        accounts: List of NormalizedAccount envelopes.

    Returns:
        Dictionary mapping block keys ('domain:<key>', 'phone:<key>', 'phonetic:<key>')
        to sets of account_id strings.
    """
    index: dict[str, set[str]] = {}
    if not accounts:
        return index

    for acc in accounts:
        if acc.clean_domain:
            d_key = f"domain:{acc.clean_domain}"
            index.setdefault(d_key, set()).add(acc.account_id)

        if acc.phone_digits:
            p_key = f"phone:{acc.phone_digits}"
            index.setdefault(p_key, set()).add(acc.account_id)

        if acc.phonetic_key and acc.phonetic_key != "UNKNOWN":
            ph_key = f"phonetic:{acc.phonetic_key}"
            index.setdefault(ph_key, set()).add(acc.account_id)

    return index
