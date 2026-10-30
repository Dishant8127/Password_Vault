"""Timezone-correct timestamps (datetime.utcnow() is deprecated since Python 3.12)."""
from datetime import datetime, timezone


def utc_now_iso() -> str:
    """UTC 'now' in the exact format the vault has always written: 2026-10-30T12:34:56.789012Z"""
    return datetime.now(timezone.utc).replace(tzinfo=None).isoformat() + "Z"
