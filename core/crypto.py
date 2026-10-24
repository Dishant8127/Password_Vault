"""
Cryptographic utilities for SimpleVault
- AES-256 (Fernet)
- PBKDF2 key derivation
- Best-effort memory hygiene
"""

import base64
import json
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes
from cryptography.fernet import Fernet

from core.config import KDF_ITERATIONS, MIN_KDF_ITERATIONS, MAX_KDF_ITERATIONS


# =========================================================
# 🔐 MEMORY HYGIENE HELPERS (BEST-EFFORT)
# =========================================================

def _zero_bytes(b: bytearray) -> None:
    """
    Best-effort overwrite of sensitive byte data.
    Python does not guarantee memory erasure.
    """
    try:
        for i in range(len(b)):
            b[i] = 0
    except Exception:
        pass


# =========================================================
# 🔑 KEY DERIVATION
# =========================================================

def derive_key(password: str, salt: bytes, iterations: int = None) -> bytes:
    """
    Derive encryption key from master password.
    Multi-laptop safe (NO hardware binding).

    Uses PBKDF2-HMAC-SHA256.
    """
    iterations = KDF_ITERATIONS if iterations is None else int(iterations)
    if not MIN_KDF_ITERATIONS <= iterations <= MAX_KDF_ITERATIONS:
        raise ValueError("Unsupported PBKDF2 iteration count")

    pwd_buf = bytearray(password.encode("utf-8"))

    try:
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=iterations,
        )
        key = base64.urlsafe_b64encode(kdf.derive(bytes(pwd_buf)))
    finally:
        _zero_bytes(pwd_buf)
        del pwd_buf

    return key


# =========================================================
# 🔒 ENCRYPTION / DECRYPTION
# =========================================================

def encrypt_entry(f: Fernet, payload: dict) -> bytes:
    """
    Encrypt a single vault entry.
    """
    raw = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":")
    ).encode("utf-8")

    token = f.encrypt(raw)

    del raw

    return token


def decrypt_entry(f: Fernet, blob: bytes) -> dict:
    """
    Decrypt a single vault entry.
    """
    raw = f.decrypt(blob)
    data = json.loads(raw.decode("utf-8"))
    del raw
    return data


# =========================================================
# 🔧 FERNET FACTORY
# =========================================================

def build_fernet(key: bytes) -> Fernet:
    """
    Create Fernet instance from derived key.
    """
    return Fernet(key)
