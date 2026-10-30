"""
Decoy / Fake Vault Security Module

Responsibilities:
- Decoy password detection
- Decoy Fernet generation
- Auto-heal fake vault when password changes
"""

from core.timeutil import utc_now_iso
import sqlite3
from datetime import datetime

from core.config import DB_FILE

from core.database import (
    ensure_fake_vault_seeded,
)

from core.crypto import (
    derive_key,
    build_fernet,
    decrypt_entry,
)
from core.config import LEGACY_KDF_ITERATIONS


# =========================================================
# 🔐 DECOY FERNET
# =========================================================
def build_decoy_fernet(label: str, salt: bytes):
    """
    Stable fake vault Fernet.
    Independent of decoy passwords.
    """
    key_material = f"DECOY_VAULT::{label}"
    key = derive_key(key_material, salt, LEGACY_KDF_ITERATIONS)
    f = build_fernet(key)
    f._pv_decoy = True          # backup/export code refuses to run with this key
    return f




# =========================================================
# 🔥 AUTO-HEAL FAKE VAULT
# =========================================================

def reset_fake_vault(fernet):
    """
    Delete all fake vault data and reseed it.
    Used when decoy password changes.
    """
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("DELETE FROM entries_aux")
        conn.commit()
        conn.close()

        ensure_fake_vault_seeded(fernet)
    finally:
        conn.close()


def safe_decrypt_fake(fernet, blob):
    """
    Safely decrypt fake vault entry.
    If decrypt fails → auto-reset fake vault.
    """
    try:
        return decrypt_entry(fernet, blob)
    except Exception:
        reset_fake_vault(fernet)
        raise


def log_decoy_access(source="login"):
    """Record a decoy login without retaining the password used."""
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute(
            "INSERT INTO access_aux (used_password, timestamp_utc, source) VALUES (NULL, ?, ?)",
            (utc_now_iso(), source)
        )
        conn.commit()
        conn.close()
    finally:
        conn.close()
