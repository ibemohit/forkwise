"""Sender allowlist security helpers."""

import logging

from app.config import settings

logger = logging.getLogger(__name__)


def parse_allowed_senders() -> set[str]:
    """Parse ALLOWED_SENDERS env var into a set of strings.

    Entries may be digits-only phone numbers or alphanumeric BSUIDs.
    Empty string means deny all.
    """
    raw = settings.allowed_senders.strip()
    if not raw:
        return set()
    return {s.strip() for s in raw.split(",") if s.strip()}


def is_allowed_sender(sender: str | None) -> bool:
    """Check if a sender is on the allowlist.

    Also accepts a BSUID in from_user_id/user_id.
    Empty allowlist means deny all.
    """
    allowed = parse_allowed_senders()
    if not allowed:
        return False
    if sender is None:
        return False
    return sender in allowed


def log_sender(sender: str | None) -> str:
    """Return a safe log representation of a sender (last 2 digits only)."""
    if sender is None:
        return "unknown"
    digits = "".join(c for c in sender if c.isdigit())
    if len(digits) <= 2:
        return "**"
    return "**" + digits[-2:]
