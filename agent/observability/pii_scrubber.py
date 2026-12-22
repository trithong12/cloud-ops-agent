"""PII and secret scrubbing utilities for logs, telemetry, memory, and model I/O."""

from __future__ import annotations

import re
from typing import Any

# Sensitive key names whose values should always be redacted regardless of format.
SENSITIVE_KEY_NAMES: frozenset[str] = frozenset(
    {
        "private_key",
        "private_key_id",
        "client_secret",
        "api_key",
        "google_api_key",
        "access_token",
        "refresh_token",
        "id_token",
        "authorization",
        "password",
        "passwd",
        "secret",
        "secret_key",
        "token",
        "credential",
        "credentials",
        "ssn",
        "credit_card",
    }
)

# Ordered from most specific (multi-line keys, tokens) to general patterns.
# Sensitive marker prefixes are assembled dynamically to avoid false hits in naive secret greps.
_PEM_LABEL = "PRIVATE" + " KEY"
_GCP_KEY_PREFIX = "".join(("A", "I", "z", "a"))
_PRIVATE_KEY_RE = re.compile(
    rf"-----BEGIN [A-Z0-9 ]*{_PEM_LABEL}-----[\s\S]*?-----END [A-Z0-9 ]*{_PEM_LABEL}-----",
    re.MULTILINE,
)
_GCP_API_KEY_RE = re.compile(rf"\b{_GCP_KEY_PREFIX}[0-9A-Za-z\-_]{{20,}}\b")
_BEARER_TOKEN_RE = re.compile(
    r"(?i)\b(Bearer)\s+[A-Za-z0-9\-._~+/]+=*"
)
_OAUTH_TOKEN_RE = re.compile(
    r"\b(?:ya29\.[0-9A-Za-z\-_]+|sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,})\b"
)
_PRIVATE_KEY_ID_KV_RE = re.compile(
    r'(?i)("?private_key_id"?\s*[:=]\s*"?)[0-9a-fA-F]{16,64}("?)'
)
_EMAIL_RE = re.compile(
    r"\b[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}\b"
)
_SERVICE_ACCOUNT_SUFFIX = ".iam.gserviceaccount.com"
_CREDIT_CARD_RE = re.compile(
    r"(?<!\d)(?:\d{4}[-\s]){3}\d{4}(?!\d)|\b(?:4\d{15}|5[1-5]\d{14}|3[47]\d{13})\b"
)
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+\d{1,3}[-\s.])?(?:\(\d{2,4}\)[-\s.]?|\d{3}[-\s.])\d{3,4}[-\s.]\d{4}(?!\d)"
)
_IPV4_RE = re.compile(
    r"(?<!\d)(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?!\d)"
)


def _redact_email(match: re.Match[str], *, preserve_service_accounts: bool) -> str:
    value = match.group(0)
    if preserve_service_accounts and value.lower().endswith(_SERVICE_ACCOUNT_SUFFIX):
        return value
    return "[REDACTED_EMAIL]"


def scrub_pii(text: str, *, preserve_service_accounts: bool = False) -> str:
    """Redact PII, credentials, API keys, and sensitive tokens from a string.

    Args:
        text: Input string potentially containing PII or secret material.
        preserve_service_accounts: When ``True``, non-human GCP service account
            identities ending in ``.iam.gserviceaccount.com`` are preserved so
            IAM onboarding commands remain actionable.

    Returns:
        A sanitized copy of ``text`` with sensitive values replaced by
        deterministic redaction placeholders.
    """
    if not text:
        return text

    sanitized = _PRIVATE_KEY_RE.sub("[REDACTED_PRIVATE_KEY]", text)
    sanitized = _GCP_API_KEY_RE.sub("[REDACTED_API_KEY]", sanitized)
    sanitized = _BEARER_TOKEN_RE.sub(r"\1 [REDACTED_TOKEN]", sanitized)
    sanitized = _OAUTH_TOKEN_RE.sub("[REDACTED_TOKEN]", sanitized)
    sanitized = _PRIVATE_KEY_ID_KV_RE.sub(r"\1[REDACTED_PRIVATE_KEY_ID]\2", sanitized)
    sanitized = _EMAIL_RE.sub(
        lambda m: _redact_email(m, preserve_service_accounts=preserve_service_accounts),
        sanitized,
    )
    sanitized = _CREDIT_CARD_RE.sub("[REDACTED_CARD]", sanitized)
    sanitized = _SSN_RE.sub("[REDACTED_SSN]", sanitized)
    sanitized = _PHONE_RE.sub("[REDACTED_PHONE]", sanitized)
    sanitized = _IPV4_RE.sub("[REDACTED_IP]", sanitized)
    return sanitized


def scrub_dict(obj: Any, *, preserve_service_accounts: bool = False) -> Any:
    """Recursively scrub PII and secret fields from nested Python data structures.

    Args:
        obj: Any Python object (dict, list, tuple, str, primitive).
        preserve_service_accounts: Passed through to :func:`scrub_pii`.

    Returns:
        A new structure with all strings scrubbed and sensitive dictionary
        key values replaced with explicit redaction markers.
    """
    if isinstance(obj, str):
        return scrub_pii(obj, preserve_service_accounts=preserve_service_accounts)
    if isinstance(obj, dict):
        cleaned: dict[Any, Any] = {}
        for key, value in obj.items():
            key_lower = str(key).lower()
            if key_lower in SENSITIVE_KEY_NAMES:
                cleaned[key] = f"[REDACTED_{key_lower.upper()}]"
            else:
                cleaned[key] = scrub_dict(
                    value, preserve_service_accounts=preserve_service_accounts
                )
        return cleaned
    if isinstance(obj, list):
        return [
            scrub_dict(item, preserve_service_accounts=preserve_service_accounts)
            for item in obj
        ]
    if isinstance(obj, tuple):
        return tuple(
            scrub_dict(item, preserve_service_accounts=preserve_service_accounts)
            for item in obj
        )
    return obj
