"""
Vault re-keying (shared by "Change master password" and the automatic KDF upgrade).

rekey_vault() runs entirely inside the caller's SQLite transaction: it either
re-encrypts EVERYTHING that depends on the master key or raises, and the caller
rolls the connection back so the old vault stays intact.
"""
import os
import sqlite3

from core import secretkey
from core.crypto import (
    build_fernet, decrypt_entry, default_kdf_params, derive_key, dump_kdf_params,
    encrypt_entry, kdf_is_current,
)
from core.decoy import build_decoy_fernet


def rekey_vault(conn, old_f, new_f, old_salt, new_salt, new_params):
    """Re-encrypt every key-dependent record from old_f to new_f (no commit)."""
    c = conn.cursor()

    c.execute("SELECT id, data FROM entries")
    for id_, blob in c.fetchall():
        payload = decrypt_entry(old_f, blob)
        c.execute("UPDATE entries SET data = ? WHERE id = ?", (encrypt_entry(new_f, payload), id_))

    # Password history uses the master key too.
    c.execute("SELECT id, password_enc FROM password_history")
    for history_id, history_blob in c.fetchall():
        payload = decrypt_entry(old_f, history_blob)
        c.execute("UPDATE password_history SET password_enc = ? WHERE id = ?",
                  (encrypt_entry(new_f, payload), history_id))

    # Decoy entries use a key derived from the vault salt: re-key them with
    # their own old/new decoy Fernet so the decoy vault stays readable.
    old_fake_f = build_decoy_fernet("fake_vault", old_salt)
    new_fake_f = build_decoy_fernet("fake_vault", new_salt)
    c.execute("SELECT id, data FROM entries_aux")
    for fake_id, fake_blob in c.fetchall():
        try:
            fake_payload = decrypt_entry(old_fake_f, fake_blob)
        except Exception:
            # Older builds may have written these rows under the real key.
            fake_payload = decrypt_entry(old_f, fake_blob)
        c.execute("UPDATE entries_aux SET data = ? WHERE id = ?",
                  (encrypt_entry(new_fake_f, fake_payload), fake_id))

    c.execute("SELECT v FROM security WHERE k = 'otp_secret'")
    row = c.fetchone()
    if row:
        otp_data = decrypt_entry(old_f, row[0])
        c.execute("UPDATE security SET v = ? WHERE k = 'otp_secret'",
                  (encrypt_entry(new_f, otp_data),))

    c.execute("SELECT v FROM meta WHERE k = 'smtp_password'")
    row = c.fetchone()
    if row:
        enc_token = row[0]
        if isinstance(enc_token, str):
            enc_token = enc_token.encode()
        if enc_token.startswith(b"gAAAA"):
            plain = old_f.decrypt(enc_token).decode()
        else:                                    # older releases stored plaintext
            plain = enc_token.decode("utf-8")
        c.execute("UPDATE meta SET v = ? WHERE k = 'smtp_password'",
                  (new_f.encrypt(plain.encode()).decode(),))

    # metadata sealed with the vault key ("enc1:"): a value we cannot open is dropped, never blocks a re-key
    from core.database import ENC_PREFIX, ENCRYPTED_META_KEYS
    for meta_key in ENCRYPTED_META_KEYS:
        c.execute("SELECT v FROM meta WHERE k = ?", (meta_key,))
        row = c.fetchone()
        if not row or row[0] is None:
            continue
        raw = row[0].decode("utf-8", "replace") if isinstance(row[0], (bytes, bytearray)) else row[0]
        if not raw.startswith(ENC_PREFIX):
            continue
        try:
            plain = old_f.decrypt(raw[len(ENC_PREFIX):].encode("ascii"))
            c.execute("UPDATE meta SET v = ? WHERE k = ?",
                      (ENC_PREFIX + new_f.encrypt(plain).decode("ascii"), meta_key))
        except Exception:
            c.execute("DELETE FROM meta WHERE k = ?", (meta_key,))

    c.execute("SELECT id, password_enc FROM auth_aux")
    for d_id, d_blob in c.fetchall():
        d_payload = decrypt_entry(old_f, d_blob)
        c.execute("UPDATE auth_aux SET password_enc = ? WHERE id = ?",
                  (encrypt_entry(new_f, d_payload), d_id))

    c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", ("verifier", new_f.encrypt(b"vault-ok")))
    c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", ("kdf_salt", new_salt))
    if new_params["kdf"] == "pbkdf2" and not new_params.get("sk"):
        c.execute("DELETE FROM meta WHERE k = 'kdf_params'")
        c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('kdf_iterations', ?)", (str(new_params["i"]),))
    else:
        c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('kdf_params', ?)", (dump_kdf_params(new_params),))


class SecretKeyNotCached(Exception):
    """
    The vault WAS re-keyed (committed) but this device could not activate the new key file.
    Carries the new Fernet so the caller can keep working with the CORRECT key.
    """
    def __init__(self, fernet, cause=None):
        super().__init__("The Secret Key could not be saved on this device")
        self.fernet = fernet
        self.cause = cause


def upgrade_kdf_if_needed(password, fernet, db_file, current_params, current_salt, log=None, secret=None):
    """
    Silently move a legacy (PBKDF2) vault to the memory-hard default right after a
    successful unlock, while the master password is available. Returns
    (fernet, upgraded). Any failure leaves the vault untouched and returns the old key.
    """
    if kdf_is_current(current_params):
        return fernet, False
    conn = None
    try:
        new_salt = os.urandom(16)
        new_params = default_kdf_params()
        if current_params.get("sk"):
            if not secret:
                return fernet, False           # cannot re-key without the Secret Key
            new_params["sk"] = 1
        new_f = build_fernet(derive_key(password, new_salt, params=new_params,
                                        secret=secret if new_params.get("sk") else None))
        conn = sqlite3.connect(db_file)
        rekey_vault(conn, fernet, new_f, current_salt, new_salt, new_params)
        conn.commit()
        return new_f, True
    except Exception as exc:                      # never block the login
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        if log:
            log(f"KDF upgrade skipped: {type(exc).__name__}")
        return fernet, False
    finally:
        if conn is not None:
            conn.close()


def enable_secret_key(password, fernet, db_file, current_params, current_salt, new_secret, log=None):
    """
    Turn on (or rotate) Secret Key protection: re-key EVERYTHING with
    Argon2id(password) mixed with `new_secret`, in one transaction.

    The caller must already have shown the Emergency Kit to the user. The new
    key is staged next to the old local key and only replaces it after the
    database commit, so a crash at any point leaves either the old state or a
    state the Emergency Kit can recover. Returns the new Fernet; raises on failure
    with the vault unchanged.
    """
    if len(new_secret) != secretkey.SECRET_BYTES:
        raise ValueError("Secret Key must be 16 bytes")
    new_params = default_kdf_params() if not kdf_is_current(current_params) else {
        k: v for k, v in current_params.items() if k != "sk"}
    new_params["sk"] = 1
    new_salt = os.urandom(16)
    new_f = build_fernet(derive_key(password, new_salt, params=new_params, secret=new_secret))
    secretkey.stage_local_secret(new_secret)               # verified read-back, not active yet
    try:
        conn = sqlite3.connect(db_file)
        try:
            rekey_vault(conn, fernet, new_f, current_salt, new_salt, new_params)
            conn.commit()
        except Exception:
            try:
                conn.rollback()
            finally:
                conn.close()
                secretkey.discard_staged_secret()
            raise
        conn.close()
        # The database is committed from here on: NEVER raise a plain error, because the caller would
        # then keep using the old key and everything it saves afterwards would be unreadable.
        try:
            secretkey.commit_staged_secret()
        except Exception as first:
            try:
                secretkey.stage_local_secret(new_secret)        # one more try; a staged copy survives a failed commit
                secretkey.commit_staged_secret()
            except Exception:
                raise SecretKeyNotCached(new_f, first) from first
        return new_f
    finally:
        conn.close()
