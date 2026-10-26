"""
Secret Key  -  a random 128-bit value that is mixed into the vault key.

Why: the master password is the only secret a human has to remember, so a weak or
reused password is the weakest link when ``vault.db`` or a backup file is stolen
(cloud account breach, lost USB stick, stolen laptop image ...). The Secret Key is
NOT stored in the database and NOT stored in any backup, so an attacker who only
has those files faces a 128-bit unknown on top of the password and cannot even
start a password-guessing attack.

    vault_key = HKDF(salt = secret_key, ikm = Argon2id(master_password, salt))

The secret lives (a) in the user's Emergency Kit (printed / offline) and (b) in a
small local file protected with Windows DPAPI (bound to the Windows user account),
so day-to-day unlocking only needs the master password. On a new PC or after a
Windows reinstall the app asks for the Emergency Kit key once.

Losing BOTH the Emergency Kit and every device that still holds the local file
makes the vault unrecoverable. That is the point of the feature.
"""
import base64
import hashlib
import json
import os
import secrets
import tempfile

SECRET_BYTES = 16                         # 128 bits
_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # 32 symbols, no 0/O/1/I
_DIGITS = 26                              # 26 * 5 = 130 bits >= 128
_PREFIX = "PV1"
_FILE_NAME = "secret.key"
_STAGED_NAME = "secret.key.new"


class SecretKeyError(ValueError):
    """Malformed / mistyped Secret Key."""


# --------------------------------------------------------------------------- format
def generate_secret() -> bytes:
    return secrets.token_bytes(SECRET_BYTES)


def _checksum_digits(secret: bytes) -> str:
    h = hashlib.sha256(b"PasswordVault/secret-key/check/v1" + secret).digest()
    v = int.from_bytes(h[:2], "big") & 0x3FF          # 10 bits -> 2 base-32 digits
    return _ALPHABET[v >> 5] + _ALPHABET[v & 31]


def format_secret(secret: bytes) -> str:
    """PV1-XXXX-XXXX-XXXX-XXXX-XXXX-XXXX-XXXX (26 key chars + 2 check chars)."""
    if len(secret) != SECRET_BYTES:
        raise SecretKeyError("Secret Key must be 16 bytes")
    n = int.from_bytes(secret, "big")
    body = "".join(_ALPHABET[(n >> (5 * (_DIGITS - 1 - i))) & 31] for i in range(_DIGITS))
    body += _checksum_digits(secret)
    groups = [body[i:i + 4] for i in range(0, len(body), 4)]
    return _PREFIX + "-" + "-".join(groups)


def parse_secret(text) -> bytes:
    """Accepts upper/lower case, spaces and dashes; verifies length and checksum."""
    cleaned = "".join(ch for ch in str(text or "").upper() if ch.isalnum())
    if cleaned.startswith(_PREFIX):
        cleaned = cleaned[len(_PREFIX):]
    if len(cleaned) != _DIGITS + 2:
        raise SecretKeyError("Secret Key has the wrong length")
    n = 0
    for ch in cleaned[:_DIGITS]:
        idx = _ALPHABET.find(ch)
        if idx < 0:
            raise SecretKeyError("Secret Key contains an invalid character")
        n = (n << 5) | idx
    if n >= 1 << (SECRET_BYTES * 8):
        raise SecretKeyError("Secret Key is invalid")
    secret = n.to_bytes(SECRET_BYTES, "big")
    if cleaned[_DIGITS:] != _checksum_digits(secret):
        raise SecretKeyError("Secret Key checksum failed - check for a typing mistake")
    return secret


# --------------------------------------------------------------------------- protection
def _dpapi_protect(data: bytes) -> bytes:           # pragma: no cover - Windows only
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    blob_in = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_out = BLOB()
    if not ctypes.windll.crypt32.CryptProtectData(
            ctypes.byref(blob_in), "PasswordVault", None, None, None, 0, ctypes.byref(blob_out)):
        raise OSError("CryptProtectData failed")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)


def _dpapi_unprotect(data: bytes) -> bytes:         # pragma: no cover - Windows only
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    blob_in = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_out = BLOB()
    if not ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)):
        raise OSError("CryptUnprotectData failed")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)


def _protect(secret: bytes):
    """-> (mode, blob). DPAPI on Windows, verified by a read-back; plain file otherwise."""
    if os.name == "nt":
        try:
            blob = _dpapi_protect(secret)
            if _dpapi_unprotect(blob) == secret:          # never store what we cannot read back
                return "dpapi", blob
        except Exception:
            pass
    return "plain", secret


def _unprotect(mode: str, blob: bytes) -> bytes:
    if mode == "dpapi":
        return _dpapi_unprotect(blob)
    if mode == "plain":
        return blob
    raise ValueError("unknown protection mode")


# --------------------------------------------------------------------------- storage
def _dir():
    from core import database          # honour test/app overrides of APP_DIR
    return database.APP_DIR


def secret_path():
    return os.path.join(_dir(), _FILE_NAME)


def _staged_path():
    return os.path.join(_dir(), _STAGED_NAME)


def _write_file(path: str, secret: bytes):
    mode, blob = _protect(secret)
    doc = json.dumps({"v": 1, "mode": mode, "blob": base64.b64encode(blob).decode("ascii"),
                      "check": _checksum_digits(secret)})
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".sk_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(doc)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    try:
        from core import database
        database.secure_file_permissions(path)
    except Exception:
        pass
    if _read_file(path) != secret:                      # read-back verification
        raise OSError("Could not store the Secret Key safely")


def _read_file(path: str):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            doc = json.load(fh)
        secret = _unprotect(doc["mode"], base64.b64decode(doc["blob"]))
        if len(secret) != SECRET_BYTES or doc.get("check") != _checksum_digits(secret):
            return None
        return secret
    except Exception:
        return None


def load_local_secret():
    """The locally stored Secret Key, or None (missing / other Windows account / corrupt)."""
    return _read_file(secret_path())


def save_local_secret(secret: bytes):
    _write_file(secret_path(), secret)


def delete_local_secret():
    for p in (secret_path(), _staged_path()):
        try:
            os.remove(p)
        except FileNotFoundError:
            pass


def stage_local_secret(secret: bytes):
    """Write the new key next to the old one; it only replaces it after the DB commit succeeded."""
    _write_file(_staged_path(), secret)


def commit_staged_secret():
    os.replace(_staged_path(), secret_path())


def discard_staged_secret():
    try:
        os.remove(_staged_path())
    except FileNotFoundError:
        pass
