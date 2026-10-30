"""
Decoy password manager
- Store decoy passwords encrypted in DB
- Only accessible from REAL vault
"""

from core.timeutil import utc_now_iso
import sqlite3
from datetime import datetime

from core.database import DB_FILE
from core.crypto import encrypt_entry, decrypt_entry

import hashlib
import hmac
import os
import base64
from core.config import KDF_ITERATIONS

def _hash_pw(pw: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), salt, KDF_ITERATIONS)
    return f"pbkdf2${KDF_ITERATIONS}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def _verify_hash(password, encoded):
    try:
        scheme, iterations, salt, expected = encoded.split("$", 3)
        if scheme != "pbkdf2":
            return False
        iterations = int(iterations)
        if not 100_000 <= iterations <= 2_000_000:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                     base64.b64decode(salt), iterations)
        return hmac.compare_digest(actual, base64.b64decode(expected))
    except (ValueError, TypeError):
        return False



# =================================================
# 🔐 ADD DECOY PASSWORD
# =================================================

def add_decoy_password(fernet, password: str):
    created_at = utc_now_iso()

    payload = {
        "password": password,
        "created_at": created_at
    }

    blob = encrypt_entry(fernet, payload)
    pw_hash = _hash_pw(password)

    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute(
            """
            INSERT INTO auth_aux
            (password_hash, password_enc, created_at, active)
            VALUES (?, ?, ?, 1)
            """,
            (pw_hash, blob, created_at)
        )
        conn.commit()
        conn.close()
    finally:
        conn.close()


# =================================================
# 🔐 LOAD ACTIVE DECOY PASSWORDS
# =================================================

def load_decoy_passwords(fernet) -> list[str]:
    """
    Return list of active decoy passwords (decrypted).
    REAL vault only.
    """
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute(
            "SELECT password_enc FROM auth_aux WHERE active = 1"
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
    finally:
        conn.close()


# =================================================
# ❌ DEACTIVATE DECOY PASSWORD
# =================================================

def deactivate_decoy_password(fernet, password: str):
    """
    Disable (not delete) a decoy password.
    """
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute(
            "SELECT id, password_enc FROM auth_aux WHERE active = 1"
        )
        rows = c.fetchall()

        for row_id, blob in rows:
            try:
                data = decrypt_entry(fernet, blob)
                if data["password"] == password:
                    c.execute(
                        "UPDATE auth_aux SET active = 0 WHERE id = ?",
                        (row_id,)
                    )
                    break
            except Exception:
                pass
            
        conn.commit()
        conn.close()
    finally:
        conn.close()

def is_decoy_password_hash(password: str) -> bool:
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT id, password_hash FROM auth_aux WHERE active = 1")
        rows = c.fetchall()
        conn.close()
        legacy = hashlib.sha256(password.encode()).hexdigest()
        return any((hmac.compare_digest(encoded, legacy) if encoded and len(encoded) == 64 else
                    _verify_hash(password, encoded or "")) for _, encoded in rows)
    finally:
        conn.close()


def backfill_decoy_password_hashes(fernet):
    """
    Populate password_hash for old decoy entries.
    Run once after migration.
    """
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("PRAGMA secure_delete = ON")

        c.execute(
            "SELECT id, password_enc FROM auth_aux WHERE password_hash IS NULL OR length(password_hash)=64"
        )
        rows = c.fetchall()

        for row_id, blob in rows:
            try:
                data = decrypt_entry(fernet, blob)
                pw_hash = _hash_pw(data["password"])
                c.execute(
                    "UPDATE auth_aux SET password_hash = ? WHERE id = ?",
                    (pw_hash, row_id)
                )
            except Exception:
                pass

        conn.commit()
        conn.close()
    finally:
        conn.close()


# =================================================
# 🕵️ CHECK DECOY PASSWORD (LOGIN)
# =================================================

def check_decoy_password(password: str) -> bool:
    """
    Check if password matches any active decoy password.
    Supports legacy SHA256 hashes during upgrade and verifies salted PBKDF2 hashes.
    """
    return is_decoy_password_hash(password)
