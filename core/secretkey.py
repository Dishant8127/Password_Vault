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
_IS_WINDOWS = os.name == "nt"
_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # 32 symbols, no 0/O/1/I
_DIGITS = 26                              # 26 * 5 = 130 bits >= 128
_PREFIX = "PV1"
_FILE_NAME = "secret.key"
_STAGED_NAME = "secret.key.new"


class SecretKeyError(ValueError):
    """Malformed / mistyped Secret Key."""


class SecretKeyProtectionError(OSError):
    """The Secret Key could not be stored safely. The app fails closed instead of saving it unprotected."""


_PROTECTION_MESSAGE = (
    "Windows data protection (DPAPI) is not available for your account, so the Secret Key "
    "cannot be stored safely on this device. Nothing was changed."
)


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
    """
    -> (mode, blob).
    Windows: DPAPI, verified by a read-back. If DPAPI is unavailable we FAIL CLOSED: a
    plaintext copy next to vault.db would give no protection against a stolen app folder.
    Other platforms (development only): plain file protected by 0600 permissions.
    """
    if _IS_WINDOWS:
        try:
            blob = _dpapi_protect(secret)
            if _dpapi_unprotect(blob) == secret:          # never store what we cannot read back
                return "dpapi", blob
        except Exception as exc:
            raise SecretKeyProtectionError(_PROTECTION_MESSAGE) from exc
        raise SecretKeyProtectionError(_PROTECTION_MESSAGE)
    return "plain", secret


def storage_available():
    """(ok, message) - can a Secret Key be stored safely on this device right now?"""
    try:
        _protect(os.urandom(SECRET_BYTES))
        return True, ""
    except SecretKeyProtectionError as exc:
        return False, str(exc)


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
    """Atomically write a protected copy; on ANY problem remove it and raise (fail closed)."""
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
        # hide=False: a Hidden attribute can make a later replace of this file fail on Windows;
        # the access-control list is the real protection.
        restricted = bool(database.secure_file_permissions(path, hide=False))
    except Exception:
        restricted = False
    if not restricted or _read_file(path) != secret:
        try:
            os.remove(path)
        except OSError:
            pass
        raise SecretKeyProtectionError(
            "Could not restrict access to the Secret Key file. Nothing was changed.")


def _read_doc(path: str):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def _read_file(path: str):
    try:
        doc = _read_doc(path)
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
    """Stage + commit so a failure can never destroy an existing, working key file."""
    stage_local_secret(secret)
    try:
        commit_staged_secret()
    except Exception:
        discard_staged_secret()
        raise


def load_staged_secret():
    """A key that was staged but never activated (crash/lock between DB commit and file replace)."""
    return _read_file(_staged_path())


def local_secret_mode():
    """'dpapi', 'plain' or None."""
    doc = _read_doc(secret_path())
    return doc.get("mode") if doc else None


def upgrade_local_secret_protection():
    """Re-save an older unprotected ('plain') key file with DPAPI. True if it was upgraded."""
    if not _IS_WINDOWS or local_secret_mode() != "plain":
        return False
    secret = load_local_secret()
    if not secret:
        return False
    try:
        save_local_secret(secret)
        return True
    except SecretKeyProtectionError:
        return False


def delete_local_secret():
    for p in (secret_path(), _staged_path()):
        try:
            os.remove(p)
        except FileNotFoundError:
            pass


def stage_local_secret(secret: bytes):
    """Write the new key next to the old one; it only replaces it after the DB commit succeeded."""
    try:
        _write_file(_staged_path(), secret)
    except Exception:
        discard_staged_secret()
        raise


def commit_staged_secret():
    os.replace(_staged_path(), secret_path())


def discard_staged_secret():
    try:
        os.remove(_staged_path())
    except FileNotFoundError:
        pass
