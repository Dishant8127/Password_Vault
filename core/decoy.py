# core/decoy.py
"""
Decoy / Fake Vault Security Module

Responsibilities:
- Decoy password detection
- Panic password handling
- Decoy Fernet generation
- Auto-heal fake vault when password changes
"""

import sqlite3
from datetime import datetime

from core.config import (
    PANIC_PASSWORD,
    DB_FILE,
)

from core.database import (
    ensure_fake_vault_seeded,
    panic_wipe_real_vault,
)

from core.crypto import (
    derive_key,
    build_fernet,
    decrypt_entry,
)


def is_panic_password(pw: str) -> bool:
    """
    Return True if password matches panic password.
    """
    return pw == PANIC_PASSWORD


# =========================================================
# 🔐 DECOY FERNET
# =========================================================
def build_decoy_fernet(label: str, salt: bytes):
    """
    Stable fake vault Fernet.
    Independent of decoy passwords.
    """
    key_material = f"DECOY_VAULT::{label}"
    key = derive_key(key_material, salt)
    return build_fernet(key)




# =========================================================
# 🔥 AUTO-HEAL FAKE VAULT
# =========================================================

def reset_fake_vault(fernet):
    """
    Delete all fake vault data and reseed it.
    Used when decoy password changes.
    """
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("DELETE FROM fake_entries")
    conn.commit()
    conn.close()

    ensure_fake_vault_seeded(fernet)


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


# =========================================================
# 🚨 PANIC HANDLER
# =========================================================

def handle_panic_password():
    """
    Execute panic response:
    - Wipe real vault
    """
    panic_wipe_real_vault()


def log_decoy_access(password: str, source="login"):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "INSERT INTO decoy_access_log (used_password, timestamp_utc, source) VALUES (?, ?, ?)",
        (password, datetime.utcnow().isoformat() + "Z", source)
    )
    conn.commit()
    conn.close()