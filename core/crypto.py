"""
 Cryptographic utilities for Password Vault
- AES-256 (Fernet)
- PBKDF2 key derivation
- Best-effort memory hygiene
"""

import base64
import json
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes
from cryptography.fernet import Fernet

import json
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from core.config import (
    KDF_ITERATIONS, MIN_KDF_ITERATIONS, MAX_KDF_ITERATIONS,
    ARGON2_MEMORY_KIB, ARGON2_ITERATIONS, ARGON2_LANES,
    ARGON2_MIN_MEMORY_KIB, ARGON2_MAX_MEMORY_KIB, ARGON2_MAX_ITERATIONS, ARGON2_MAX_LANES,
)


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

class SecretKeyRequired(Exception):
    """The vault is protected by a Secret Key that is not available on this device."""


def _with_sk(out: dict, source: dict) -> dict:
    if source.get("sk") in (1, True):
        out["sk"] = 1
    return out


def default_kdf_params() -> dict:
    """KDF used for every new vault and for upgraded legacy vaults."""
    return {"kdf": "argon2id", "m": ARGON2_MEMORY_KIB, "t": ARGON2_ITERATIONS, "p": ARGON2_LANES}


def pbkdf2_params(iterations: int) -> dict:
    return {"kdf": "pbkdf2", "i": int(iterations)}


def normalize_kdf_params(params) -> dict:
    """Validate (and canonicalise) KDF parameters read from a DB / backup header."""
    if not isinstance(params, dict):
        raise ValueError("Invalid KDF parameters")
    name = params.get("kdf")
    try:
        if name == "pbkdf2":
            iterations = int(params["i"])
            if not MIN_KDF_ITERATIONS <= iterations <= MAX_KDF_ITERATIONS:
                raise ValueError
            return _with_sk({"kdf": "pbkdf2", "i": iterations}, params)
        if name == "argon2id":
            m, t, p = int(params["m"]), int(params["t"]), int(params["p"])
            if not (ARGON2_MIN_MEMORY_KIB <= m <= ARGON2_MAX_MEMORY_KIB
                    and 1 <= t <= ARGON2_MAX_ITERATIONS and 1 <= p <= ARGON2_MAX_LANES):
                raise ValueError
            return _with_sk({"kdf": "argon2id", "m": m, "t": t, "p": p}, params)
    except (KeyError, TypeError, ValueError):
        pass
    raise ValueError("Unsupported KDF parameters")


def dump_kdf_params(params: dict) -> str:
    return json.dumps(normalize_kdf_params(params), sort_keys=True, separators=(",", ":"))


def load_kdf_params(text) -> dict:
    try:
        return normalize_kdf_params(json.loads(text))
    except (TypeError, json.JSONDecodeError):
        raise ValueError("Invalid KDF parameters") from None


def kdf_is_current(params: dict) -> bool:
    """True when the vault already uses Argon2id at (at least) today's default cost."""
    try:
        p = normalize_kdf_params(params)
    except ValueError:
        return False
    d = default_kdf_params()
    return (p["kdf"] == "argon2id" and p["m"] >= d["m"] and p["t"] >= d["t"])


def derive_key(password: str, salt: bytes, iterations: int = None, params: dict = None, secret: bytes = None) -> bytes:
    """
    Derive the 32-byte vault key from the master password.
    Multi-laptop safe (NO hardware binding).

    * params=None  -> PBKDF2-HMAC-SHA256 with `iterations` (legacy vaults, decoy key).
    * params=dict  -> versioned parameters: {"kdf":"argon2id","m":KiB,"t":passes,"p":lanes}
                      or {"kdf":"pbkdf2","i":iterations}; add "sk":1 when a Secret Key
                      (the `secret` argument, 16 bytes) is part of the key.
    """
    needs_secret = False
    if params is not None:
        params = normalize_kdf_params(params)
        needs_secret = bool(params.get("sk"))
        if params["kdf"] == "pbkdf2":
            iterations, params = params["i"], None
    if needs_secret and not secret:
        raise SecretKeyRequired("This vault is protected by a Secret Key.")
    if secret and not needs_secret:
        raise ValueError("Secret Key supplied but not enabled in the KDF parameters")

    pwd_buf = bytearray(password.encode("utf-8"))
    try:
        if params is None:
            iterations = KDF_ITERATIONS if iterations is None else int(iterations)
            if not MIN_KDF_ITERATIONS <= iterations <= MAX_KDF_ITERATIONS:
                raise ValueError("Unsupported PBKDF2 iteration count")
            kdf = PBKDF2HMAC(
                algorithm=hashes.SHA256(),
                length=32,
                salt=salt,
                iterations=iterations,
            )
        else:
            try:
                from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
            except ImportError as exc:      # pragma: no cover - old cryptography build
                raise RuntimeError(
                    "This vault uses Argon2id; install cryptography>=46 (see requirements.txt)."
                ) from exc
            kdf = Argon2id(
                salt=salt, length=32,
                iterations=params["t"], lanes=params["p"], memory_cost=params["m"],
            )
        raw_key = kdf.derive(bytes(pwd_buf))
        if needs_secret:
            # Mix in the 128-bit Secret Key: without it the password cannot even be guessed.
            raw_key = HKDF(
                algorithm=hashes.SHA256(), length=32, salt=bytes(secret),
                info=b"PasswordVault/secret-key/v1",
            ).derive(raw_key)
        key = base64.urlsafe_b64encode(raw_key)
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


def decrypt_vault_entry(f: Fernet, blob: bytes, fake: bool = False) -> dict:
    """Decrypt an entry through the correct real or decoy vault path."""
    if fake:
        # Lazy import avoids a module cycle: decoy setup uses this crypto module.
        from core.decoy import safe_decrypt_fake
        return safe_decrypt_fake(f, blob)
    return decrypt_entry(f, blob)


# =========================================================
# 🔧 FERNET FACTORY
# =========================================================

def build_fernet(key: bytes) -> Fernet:
    """
    Create Fernet instance from derived key.
    """
    return Fernet(key)
