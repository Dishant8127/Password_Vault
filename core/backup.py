"""
Backup & Restore layer for Password_Vault
- Encrypted backups (OneDrive friendly)
- Auto backup + manual backup
- Rotation support
- Safe restore after DB loss
"""

from core.timeutil import utc_now_iso
import os
import json
import base64
import hashlib
import sqlite3
import time
from datetime import datetime, timezone, timedelta
from cryptography.fernet import Fernet

from core.database import (
    fetch_entries_for_backup,
    load_salt,
    secure_file_permissions,
    get_full_security_export,
    restore_security_import,
    restore_security_preferences,
    find_matching_recovery_hash,
    get_otp_lockout_remaining,
    increment_failed_otp_attempts,
    clear_failed_otp_attempts,
)

from core.crypto import derive_key, decrypt_entry, encrypt_entry
from core.database import get_kdf_params
from core.crypto import normalize_kdf_params, dump_kdf_params, SecretKeyRequired
from core import secretkey
from core.config import BACKUP_DIR, SALT_KEY, BACKUP_KEEP, DB_FILE

def _refuse_decoy_session(fernet):
    """
    A decoy session must never touch real backups. Writing a backup with the
    (public-salt-derived) decoy key would overwrite the real rolling backup with
    a file that the real master password can no longer open.
    """
    if getattr(fernet, "_pv_decoy", False):
        raise PermissionError("Backups are not available in this session")


class Requires2FAError(Exception):
    pass
class Invalid2FAError(Exception):
    pass


def _wrapper_kdf_iterations(wrapper):
    # Bounds prevent a tampered backup header from requesting an impractical
    # amount of work while preserving all supported legacy/new values.
    try:
        iterations = int(wrapper.get("kdf_iterations", 200_000))
    except (TypeError, ValueError):
        raise ValueError("Invalid backup KDF parameters")
    if not 100_000 <= iterations <= 2_000_000:
        raise ValueError("Unsupported backup KDF parameters")
    return iterations

def _wrapper_kdf_params(wrapper):
    """KDF parameters of a backup header (legacy headers carry only an iteration count)."""
    if "kdf" in wrapper:
        return normalize_kdf_params(wrapper["kdf"])
    return {"kdf": "pbkdf2", "i": _wrapper_kdf_iterations(wrapper)}


def _wrapper_kdf_fields():
    """Header fields describing the CURRENT vault KDF (legacy layout stays unchanged for PBKDF2)."""
    params = get_kdf_params()
    if params["kdf"] == "pbkdf2" and not params.get("sk"):
        return {"kdf_iterations": params["i"]}
    return {"kdf": params}


def _atomic_write(path, out_bytes):
    """
    Write via temp file + rename so a sync client (OneDrive) never sees a
    half-written backup. Retries briefly if the file is locked.
    """
    temp_path = path + ".tmp"
    for _ in range(5):
        try:
            with open(temp_path, "wb") as fh:
                fh.write(out_bytes)
            os.replace(temp_path, path)
            return
        except PermissionError:
            time.sleep(0.4)
    raise PermissionError("Backup file locked by sync client")


def _write_sha(path, out_bytes):
    with open(path + ".sha256", "w") as fh:
        fh.write(hashlib.sha256(out_bytes).hexdigest())


# =========================================================
# 🔄 AUTO BACKUP (ROLLING + SAFE WRITE)
# =========================================================

def auto_export_backup(fernet, out_dir=BACKUP_DIR):
    """
    Create encrypted rolling backup (Password_vault.vault).
    OneDrive-safe atomic write.
    """
    _refuse_decoy_session(fernet)
    from core import config as _cfg
    if (_cfg.REQUIRE_SECRET_KEY_FOR_CLOUD_BACKUP and _cfg.is_cloud_synced_path(out_dir)
            and not get_kdf_params().get("sk")):
        return None          # policy: no password-only backups in a cloud-synced folder
    os.makedirs(out_dir, exist_ok=True)

    rows = fetch_entries_for_backup(fake=False)
    export_list = []

    for id_, service, blob, is_deleted, updated_at in rows:
        try:
            service = decrypt_entry(fernet, blob).get("service", "")
        except Exception:
            service = ""
        export_list.append({
            "id": id_,
            "service": service,
            "data_b64": base64.b64encode(blob).decode("ascii"),
            "is_deleted": is_deleted,
            "updated_at": updated_at
        })

    security_blob = get_full_security_export()

    payload = json.dumps(
        {
            "exported_at": utc_now_iso(),
            "entries": export_list,
            "security_export": security_blob
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":")
    ).encode("utf-8")

    token = fernet.encrypt(payload)

    salt = load_salt()
    wrapper = {
        "salt_b64": base64.b64encode(salt).decode("ascii"),
        **_wrapper_kdf_fields(),
        "token_b64": base64.b64encode(token).decode("ascii")
    }

    out_bytes = json.dumps(
        wrapper,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":")
    ).encode("utf-8")

    final_path = os.path.join(out_dir, "Password_vault.vault")
    _atomic_write(final_path, out_bytes)
    _write_sha(final_path, out_bytes)
    if not secure_file_permissions(final_path, hide=False):
        raise PermissionError("Could not restrict access to the encrypted backup")

    return final_path


# =========================================================
# 🔁 BACKUP ROTATION
# =========================================================

def list_stale_backups(out_dir=BACKUP_DIR):
    """
    Other .vault files next to the rolling backup. After the Secret Key is enabled
    they are still protected only by the old password-only key.
    """
    try:
        return sorted(
            os.path.join(out_dir, f) for f in os.listdir(out_dir)
            if f.endswith(".vault") and f != "Password_vault.vault"
        )
    except Exception:
        return []


def delete_backup_files(paths):
    removed = 0
    for p in paths:
        for target in (p, p + ".sha256"):
            try:
                os.remove(target)
                removed += target == p
            except FileNotFoundError:
                pass
            except Exception:
                pass
    return removed


def rotate_backups(out_dir=BACKUP_DIR, keep=BACKUP_KEEP):
    """
    Keep only the N newest app-generated timestamped backups.
    The rolling Password_vault.vault and files the user dropped into the
    folder themselves are never touched.
    """
    try:
        files = sorted(
            f for f in os.listdir(out_dir)
            if f.endswith(".vault")
            and f != "Password_vault.vault"
            and (f.startswith("Password_vault_") or f.startswith("backup_"))
        )

        while len(files) > keep:
            old = files.pop(0)
            try:
                os.remove(os.path.join(out_dir, old))
                sha_path = os.path.join(out_dir, old + ".sha256")
                if os.path.exists(sha_path):
                    os.remove(sha_path)
            except Exception:
                pass
    except Exception:
        pass


# =========================================================
# 📤 MANUAL EXPORT (USER CHOICE)
# =========================================================

def export_encrypted_file(fernet, out_file):
    """
    Export encrypted backup to user-selected file.
    """
    _refuse_decoy_session(fernet)
    rows = fetch_entries_for_backup(fake=False)
    export_list = []

    for id_, service, blob, is_deleted, updated_at in rows:
        try:
            service = decrypt_entry(fernet, blob).get("service", "")
        except Exception:
            service = ""
        export_list.append({
            "id": id_,
            "service": service,
            "data_b64": base64.b64encode(blob).decode("ascii"),
            "is_deleted": is_deleted,
            "updated_at": updated_at
        })

    security_blob = get_full_security_export()

    payload = json.dumps(
        {
            "exported_at": utc_now_iso(),
            "entries": export_list,
            "security_export": security_blob
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":")
    ).encode("utf-8")

    token = fernet.encrypt(payload)
    salt = load_salt()

    wrapper = {
        "salt_b64": base64.b64encode(salt).decode("ascii"),
        **_wrapper_kdf_fields(),
        "token_b64": base64.b64encode(token).decode("ascii")
    }

    with open(out_file, "wb") as fh:
        fh.write(
            json.dumps(
                wrapper,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":")
            ).encode("utf-8")
        )

    if not secure_file_permissions(out_file, hide=False):
        raise PermissionError("Could not restrict access to the encrypted backup")
    return out_file

def export_encrypted_selected_entries(fernet, entry_ids, out_file, fake=False):
    """
    Export ONLY the selected encrypted entries to a user-selected file.
    """
    _refuse_decoy_session(fernet)
    if not entry_ids: return
    table = "entries_aux" if fake else "entries"
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        placeholders = ",".join("?" for _ in entry_ids)
        c.execute(f"SELECT id, service, data, is_deleted, updated_at FROM {table} WHERE id IN ({placeholders})", entry_ids)
        rows = c.fetchall()
        conn.close()

        export_list = []
        for id_, service, blob, is_deleted, updated_at in rows:
            try:
                service = decrypt_entry(fernet, blob).get("service", "")
            except Exception:
                service = ""
            export_list.append({
                "id": id_,
                "service": service,
                "data_b64": base64.b64encode(blob).decode("ascii"),
                "is_deleted": is_deleted,
                "updated_at": updated_at
            })

        security_blob = get_full_security_export()

        payload = json.dumps(
            {
                "exported_at": utc_now_iso(),
                "entries": export_list,
                "security_export": security_blob
            },
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":")
        ).encode("utf-8")

        token = fernet.encrypt(payload)
        salt = load_salt()

        wrapper = {
            "salt_b64": base64.b64encode(salt).decode("ascii"),
            **_wrapper_kdf_fields(),
            "token_b64": base64.b64encode(token).decode("ascii")
        }

        with open(out_file, "wb") as fh:
            fh.write(
                json.dumps(
                    wrapper,
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":")
                ).encode("utf-8")
            )

        if not secure_file_permissions(out_file, hide=False):
            raise PermissionError("Could not restrict access to the encrypted backup")
        return out_file
    finally:
        conn.close()


# =========================================================
# 📥 MANUAL IMPORT (SAFE)
# =========================================================

def _rekey_security_export(security_export, src_fernet, dst_fernet, src_salt=None, dst_salt=None):
    """
    A backup taken on another machine (different KDF salt) encrypts its data
    with a different key. Re-encrypt everything key-dependent — OTP secret,
    SMTP password, password history, decoy logins (master key) and the decoy
    vault (salt-derived key) — with the CURRENT vault so it keeps working.
    A malformed encrypted value aborts the restore instead of being silently
    dropped or copied under a key that cannot decrypt it.
    """
    if not security_export:
        return security_export

    def rekey(b64):
        payload = decrypt_entry(src_fernet, base64.b64decode(b64, validate=True))
        return base64.b64encode(encrypt_entry(dst_fernet, payload)).decode('ascii')

    sec = security_export.get('security_table') or {}
    for k, v_b64 in list(sec.items()):
        if v_b64:
            sec[k] = rekey(v_b64)

    for h in (security_export.get('password_history') or []):
        if h.get('password_enc'):
            h['password_enc'] = rekey(h['password_enc'])

    for dp in (security_export.get('decoy_passwords') or []):
        if dp.get('password_enc'):
            dp['password_enc'] = rekey(dp['password_enc'])

    # The decoy vault uses a key derived from the salt alone
    if src_salt and dst_salt and src_salt != dst_salt:
        from core.decoy import build_decoy_fernet
        src_df = build_decoy_fernet("fake_vault", src_salt)
        dst_df = build_decoy_fernet("fake_vault", dst_salt)
        for fe in (security_export.get('fake_entries') or []):
            if not fe.get('data_b64'):
                continue
            payload = decrypt_entry(src_df, base64.b64decode(fe['data_b64'], validate=True))
            fe['data_b64'] = base64.b64encode(encrypt_entry(dst_df, payload)).decode('ascii')

    meta = security_export.get('meta_table') or {}
    for k, v_b64 in list(meta.items()):
        if not v_b64:
            continue
        try:
            val = base64.b64decode(v_b64, validate=True).decode('utf-8')
        except (UnicodeDecodeError, ValueError) as exc:
            if k == 'smtp_password':
                raise ValueError("Could not decode a protected backup setting") from exc
            continue
        if k == 'smtp_password':
            try:
                plain = src_fernet.decrypt(val.encode()).decode() if val.startswith('gAAAA') else val
                meta[k] = base64.b64encode(dst_fernet.encrypt(plain.encode())).decode('ascii')
            except Exception as exc:
                raise ValueError("Could not re-encrypt a protected backup setting") from exc

    return security_export


def _entry_fingerprint(payload):
    """Identity of a password entry: service + login + password."""
    ident = json.dumps(
        [payload.get("service", ""), payload.get("login", ""), payload.get("password", "")],
        ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(ident).hexdigest()


def _refresh_bin_timestamp(is_deleted, updated_at):
    """
    A Recycle Bin row restored with an already-expired deletion date would be
    purged by the 30-day rule on the very next launch. Give it a fresh window
    instead of silently losing it right after a restore.
    """
    if not is_deleted:
        return updated_at
    try:
        stamp = datetime.fromisoformat(str(updated_at).replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        if stamp < datetime.now(timezone.utc) - timedelta(days=29):
            return datetime.now(timezone.utc).isoformat()
    except Exception:
        pass
    return updated_at


def import_encrypted_file(fernet, in_file, otp_code=None, backup_password=None, restore_settings=False, secret_key=None):
    """
    Import encrypted backup into existing DB.

    A backup carries its own KDF salt, so a file written on another machine
    (factory reset, new laptop, ...) cannot be opened with the current vault
    key. Pass `backup_password` in that case: the file is opened with its own
    salt and every entry is re-encrypted with the current vault key so the
    imported data stays readable.

    With restore_settings=True the backup's settings (2FA, alert email, SMTP,
    auto-lock, categories, theme) are restored alongside its passwords.
    """
    _refuse_decoy_session(fernet)
    with open(in_file, "rb") as fh:
        data = fh.read()

    wrapper = json.loads(data.decode("utf-8"))
    token = base64.b64decode(wrapper["token_b64"])

    # Key of the vault we are importing INTO (entries are re-encrypted with it)
    target_fernet = fernet

    # ...and, when a password is supplied, the key that actually opens this file
    file_salt = None
    if wrapper.get("salt_b64"):
        file_salt = base64.b64decode(wrapper["salt_b64"])
        if backup_password:
            file_params = _wrapper_kdf_params(wrapper)
            file_secret = None
            if file_params.get("sk"):
                file_secret = secret_key or secretkey.load_local_secret()
                if not file_secret:
                    raise SecretKeyRequired("This file is protected by a Secret Key.")
            fernet = Fernet(derive_key(backup_password, file_salt, params=file_params, secret=file_secret))

    try:
        raw = fernet.decrypt(token)
    except Exception:
        if backup_password:
            raise ValueError("Invalid Password (Decryption Failed)")
        raise

    payload = json.loads(raw.decode("utf-8"))
    
    security_export = payload.get("security_export", {})
    sec_table = security_export.get('security_table', {})
    otp_secret = sec_table.get('otp_secret')
    
    if otp_secret:
        if get_otp_lockout_remaining():
            raise Requires2FAError("Two-factor verification is temporarily locked")
        if not otp_code:
            raise Requires2FAError("Backup file is protected by 2FA.")
            
        from core.otp import verify_otp
        import hashlib
        
        real_secret = None
        decrypted_ok = False
        
        try:
            if isinstance(otp_secret, str):
                encrypted_blob = base64.b64decode(otp_secret)
            else:
                encrypted_blob = otp_secret
                
            decrypted_data = decrypt_entry(fernet, encrypted_blob)
            real_secret = decrypted_data.get("otp_secret")
            if real_secret:
                decrypted_ok = True
        except Exception:
            pass

        is_valid_totp = False
        if decrypted_ok and real_secret:
            try:
                is_valid_totp = verify_otp(real_secret, otp_code)
            except Exception:
                # Malformed/legacy secret must not block the recovery-code path
                is_valid_totp = False
             
        if not is_valid_totp:
            backup_recovery_hashes = security_export.get('recovery_codes', [])
            if find_matching_recovery_hash(otp_code, backup_recovery_hashes) is None:
                increment_failed_otp_attempts()
                if not decrypted_ok:
                    raise Invalid2FAError("Backup 2FA Data Corrupt & Invalid Recovery Code")
                raise Invalid2FAError("Invalid 2FA Code or Recovery Code for this backup.")

        clear_failed_otp_attempts()

    entries = payload.get("entries", [])

    # Fingerprint what is already in this vault so re-running an import
    # (e.g. just to pull the settings back) never duplicates passwords.
    seen = set()
    # Recycle Bin rows count too: a deleted password must not be re-imported
    for _, _, existing_blob, _, _ in fetch_entries_for_backup(fake=False):
        try:
            seen.add(_entry_fingerprint(decrypt_entry(target_fernet, existing_blob)))
        except Exception:
            continue

    seen_fake = set()
    decoy_dst = None
    try:
        from core.decoy import build_decoy_fernet
        decoy_dst = build_decoy_fernet("fake_vault", load_salt())
        for _, _, existing_blob, _, _ in fetch_entries_for_backup(fake=True):
            try:
                seen_fake.add(_entry_fingerprint(decrypt_entry(decoy_dst, existing_blob)))
            except Exception:
                continue
    except Exception:
        pass

    if restore_settings and security_export:
        # Rekey and validate protected settings before opening the write
        # transaction; corrupt backup content must not yield a partial import.
        _rekey_security_export(security_export, fernet, target_fernet, file_salt, load_salt())
        kept = []
        for fe in (security_export.get('fake_entries') or []):
            if not fe.get('data_b64'):
                continue
            if decoy_dst is not None:
                fp = _entry_fingerprint(
                    decrypt_entry(decoy_dst, base64.b64decode(fe['data_b64'], validate=True))
                )
                if fp in seen_fake:
                    continue
                seen_fake.add(fp)
            kept.append(fe)
        security_export['fake_entries'] = kept

    entry_id_map = {}
    imported = 0
    conn = sqlite3.connect(DB_FILE)
    try:
        c = conn.cursor()
        for item in entries:
            if not isinstance(item, dict):
                raise ValueError("Invalid entry in backup")
            try:
                blob = base64.b64decode(item["data_b64"], validate=True)
                payload = decrypt_entry(fernet, blob)
            except Exception as exc:
                raise ValueError("A backup entry could not be validated") from exc

            item_updated_at = item.get("updated_at")
            is_deleted = item.get("is_deleted", 0) or 0
            updated_at = item_updated_at or payload.get("updated_at") or utc_now_iso()
            fp = _entry_fingerprint(payload)
            if fp in seen:
                continue
            seen.add(fp)
            blob = encrypt_entry(target_fernet, payload)
            updated_at = _refresh_bin_timestamp(is_deleted, updated_at)
            c.execute(
                "INSERT INTO entries (service, data, updated_at, category, is_favorite, is_deleted) VALUES (?, ?, ?, ?, ?, ?)",
                ("", blob, updated_at, "All", 0, is_deleted)
            )
            entry_id_map[item.get("id")] = c.lastrowid
            imported += 1

        if restore_settings and security_export:
            restore_security_import(
                security_export, entry_id_map, conn=conn, commit=False,
                strict=True, restore_files=False,
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    if restore_settings and security_export:
        restore_security_preferences(security_export)

    return imported, len(entries) - imported


# =========================================================
# ♻️ FULL RESTORE (DB DELETED / NEW SYSTEM)
# =========================================================

def restore_from_vault(master_password, vault_path, clear_existing=False, otp_code=None, secret_key=None):
    """
    Restore vault from encrypted backup.
    Safe for new system / fresh DB.
    
    Arguments:
        otp_code: 6-digit string. Required if backup has 2FA enabled.
                  If None and 2FA is required, raises Requires2FAError.
    """
    if not os.path.exists(vault_path):
        raise FileNotFoundError(vault_path)

    with open(vault_path, "rb") as fh:
        data = fh.read()

    wrapper = json.loads(data.decode("utf-8"))
    salt = base64.b64decode(wrapper["salt_b64"])
    token = base64.b64decode(wrapper["token_b64"])

    kdf_params = _wrapper_kdf_params(wrapper)
    secret = None
    if kdf_params.get("sk"):
        secret = secret_key or secretkey.load_local_secret()
        if not secret:
            raise SecretKeyRequired("This backup is protected by a Secret Key.")
    key = derive_key(master_password, salt, params=kdf_params, secret=secret)
    fernet = Fernet(key)

    try:
        raw = fernet.decrypt(token)
    except Exception:
        raise ValueError("Invalid Password (Decryption Failed)")

    payload = json.loads(raw.decode("utf-8"))
    entries = payload.get("entries", [])
    security_export = payload.get("security_export", {})
    
    if security_export:
        pass
    
    if not security_export:
        print("WARNING: this backup does not contain security settings (2FA/SMTP).")

    sec_table = security_export.get('security_table', {})
    otp_secret = sec_table.get('otp_secret') 
    
    if otp_secret:
        pass

    used_recovery_hash = None
    backup_recovery_hashes = security_export.get('recovery_codes', [])

    if otp_secret:
        if get_otp_lockout_remaining():
            raise Requires2FAError("Two-factor verification is temporarily locked")
        if not otp_code:
            raise Requires2FAError("2FA Required")
        
        from core.otp import verify_otp
        
        real_secret = None
        decrypted_ok = False
        
        try:
            if isinstance(otp_secret, str):
                encrypted_blob = base64.b64decode(otp_secret)
            else:
                encrypted_blob = otp_secret
                
            decrypted_data = decrypt_entry(fernet, encrypted_blob)
            real_secret = decrypted_data.get("otp_secret")
            if real_secret:
                decrypted_ok = True
        except Exception as e:
            pass

        is_valid_totp = False
        if decrypted_ok and real_secret:
            try:
                is_valid_totp = verify_otp(real_secret, otp_code)
            except Exception:
                # Malformed/legacy secret must not block the recovery-code path
                is_valid_totp = False
             
        if not is_valid_totp:
            matched_hash = find_matching_recovery_hash(otp_code, backup_recovery_hashes)
            if matched_hash is not None:
                used_recovery_hash = matched_hash
            else:
                increment_failed_otp_attempts()
                if not decrypted_ok:
                    raise Invalid2FAError("2FA Data Corrupt & Invalid Recovery Code")
                raise Invalid2FAError("Invalid 2FA Code or Recovery Code")

        clear_failed_otp_attempts()

    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()

        if clear_existing:
            # Full replace: wipe everything the backup is about to recreate, so no
            # leftover entries, settings, history or sessions of the CURRENT vault
            # survive the restore. Runs before the salt is written, and inside the
            # transaction that gets committed at the end (a failure = no change).
            c.execute("DELETE FROM entries")
            c.execute("DELETE FROM security")
            for optional in ("password_history", "sessions", "meta",
                             "entries_aux", "auth_aux", "recovery_codes",
                             "audit_log", "login_events"):
                try:
                    c.execute(f"DELETE FROM {optional}")
                except sqlite3.Error:
                    pass

        c.execute(
            "INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
            (SALT_KEY, salt)
        )
        if kdf_params["kdf"] == "pbkdf2" and not kdf_params.get("sk"):
            c.execute("DELETE FROM meta WHERE k = 'kdf_params'")
            c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('kdf_iterations', ?)",
                      (str(kdf_params["i"]),))
        else:
            c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('kdf_params', ?)",
                      (dump_kdf_params(kdf_params),))

        entry_id_map = {}

        for item in entries:
            name = item.get("service")
            blob = base64.b64decode(item.get("data_b64"))
            is_deleted = item.get("is_deleted", 0)
            # Use updated_at from item (DB column) if available, otherwise from payload
            item_updated_at = item.get("updated_at")
        
            # Populating optimized columns
            updated_at = ""
            category = "All"
            is_favorite = 0
            try:
                p = decrypt_entry(fernet, blob)
                # Use item_updated_at if it exists (captured deletion time), otherwise payload/now
                updated_at = item_updated_at or p.get("updated_at") or utc_now_iso()
                category = p.get("category", "All")
                is_favorite = 1 if p.get("favorite", False) else 0
            except Exception:
                updated_at = item_updated_at or utc_now_iso()

            updated_at = _refresh_bin_timestamp(is_deleted, updated_at)

            c.execute(
                "INSERT INTO entries (service, data, updated_at, category, is_favorite, is_deleted) VALUES (?, ?, ?, ?, ?, ?)",
                ("", blob, updated_at, "All", 0, is_deleted)
            )
            entry_id_map[item.get("id")] = c.lastrowid

        try:
            if security_export:
                restore_security_import(
                    security_export, entry_id_map, conn=conn, commit=False,
                    strict=True, restore_files=False,
                )
            if used_recovery_hash:
                c.execute("DELETE FROM recovery_codes WHERE code_hash = ?", (used_recovery_hash,))
            conn.commit()
        except Exception:
            conn.rollback()
            conn.close()
            raise
        conn.close()

        if secret:
            try:
                secretkey.save_local_secret(secret)   # this device can now unlock without the kit
            except OSError:
                pass                                  # cannot cache safely: login will ask for the Emergency Kit

        if security_export:
            restore_security_preferences(security_export)

        # The rolling cloud backup still holds the pre-restore vault — refresh it
        # so a reset right after this restore would bring back THIS state.
        try:
            auto_export_backup(fernet)
        except Exception as e:
            print(f"WARNING: Backup after restore failed: {e}")

        return len(entries)
    finally:
        conn.close()


# =========================================================
# 🔍 FIND LATEST BACKUP
# =========================================================

def find_latest_backup(dirpath=BACKUP_DIR):
    """
    Priority:
    1) Password_vault.vault (Latest rolling backup)
    2) newest backup_*.vault (Timestamped backups)
    """
    try:
        if not os.path.exists(dirpath):
            return None

        # 1. Main rolling backup
        latest = os.path.join(dirpath, "Password_vault.vault")
        if os.path.exists(latest):
            return latest

        # 2. Look for timestamped backups
        files = [
            os.path.join(dirpath, f) for f in os.listdir(dirpath)
            if f.endswith(".vault")
        ]

        if not files:
            return None

        # Sort by modification time (newest first)
        files.sort(key=os.path.getmtime, reverse=True)
        return files[0]
    except Exception:
        return None
