# core/decoy_manager.py
"""
Decoy password manager
- Store decoy passwords encrypted in DB
- Only accessible from REAL vault
"""

import sqlite3
from datetime import datetime

from core.database import DB_FILE
from core.crypto import encrypt_entry, decrypt_entry

import hashlib

def _hash_pw(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()



# =================================================
# 🔐 ADD DECOY PASSWORD
# =================================================

def add_decoy_password(fernet, password: str):
    created_at = datetime.utcnow().isoformat() + "Z"

    payload = {
        "password": password,
        "created_at": created_at
    }

    blob = encrypt_entry(fernet, payload)
    pw_hash = _hash_pw(password)

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        """
        INSERT INTO decoy_passwords
        (password_hash, password_enc, created_at, active)
        VALUES (?, ?, ?, 1)
        """,
        (pw_hash, blob, created_at)
    )
    conn.commit()
    conn.close()


# =================================================
# 🔐 LOAD ACTIVE DECOY PASSWORDS
# =================================================

def load_decoy_passwords(fernet) -> list[str]:
    """
    Return list of active decoy passwords (decrypted).
    REAL vault only.
    """
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "SELECT password_enc FROM decoy_passwords WHERE active = 1"
    )
    rows = c.fetchall()
    conn.close()

    passwords = []
    for (blob,) in rows:
        try:
            data = decrypt_entry(fernet, blob)
            passwords.append(data["password"])
        except Exception:
            continue

    return passwords


# =================================================
# ❌ DEACTIVATE DECOY PASSWORD
# =================================================

def deactivate_decoy_password(fernet, password: str):
    """
    Disable (not delete) a decoy password.
    """
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "SELECT id, password_enc FROM decoy_passwords WHERE active = 1"
    )
    rows = c.fetchall()

    for row_id, blob in rows:
        try:
            data = decrypt_entry(fernet, blob)
            if data["password"] == password:
                c.execute(
                    "UPDATE decoy_passwords SET active = 0 WHERE id = ?",
                    (row_id,)
                )
                break
        except Exception:
            pass
            
    conn.commit()
    conn.close()

def is_decoy_password_hash(password: str) -> bool:
    pw_hash = _hash_pw(password)

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "SELECT 1 FROM decoy_passwords WHERE password_hash = ? AND active = 1",
        (pw_hash,)
    )
    row = c.fetchone()
    conn.close()

    return row is not None


def backfill_decoy_password_hashes(fernet):
    """
    Populate password_hash for old decoy entries.
    Run once after migration.
    """
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()

    c.execute(
        "SELECT id, password_enc FROM decoy_passwords WHERE password_hash IS NULL"
    )
    rows = c.fetchall()

    for row_id, blob in rows:
        try:
            data = decrypt_entry(fernet, blob)
            pw_hash = _hash_pw(data["password"])
            c.execute(
                "UPDATE decoy_passwords SET password_hash = ? WHERE id = ?",
                (pw_hash, row_id)
            )
        except Exception:
            pass

    conn.commit()
    conn.close()


# =================================================
# 🕵️ CHECK DECOY PASSWORD (LOGIN)
# =================================================

def check_decoy_password(password: str) -> bool:
    """
    Check if password matches any active decoy password.
    Uses SHA256 hash lookup (no decryption needed).
    """
    pw_hash = _hash_pw(password)
    
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "SELECT COUNT(*) FROM decoy_passwords WHERE password_hash = ? AND active = 1",
        (pw_hash,)
    )
    count = c.fetchone()[0]
    conn.close()
    
    return count > 0
