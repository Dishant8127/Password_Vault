"""
Backup & Restore layer for Password_Vault
- Encrypted backups (OneDrive friendly)
- Auto backup + manual backup
- Rotation support
- Safe restore after DB loss
"""

import os
import json
import base64
import hashlib
import sqlite3
import time
from datetime import datetime
from cryptography.fernet import Fernet

from core.database import (
    fetch_all_entries,
    fetch_entries_for_backup,
    load_salt,
    secure_file_permissions,
    get_full_security_export,
    restore_security_import
)

from core.crypto import derive_key, decrypt_entry
from core.config import BACKUP_DIR, SALT_KEY, BACKUP_KEEP, DB_FILE

class Requires2FAError(Exception):
    pass
class Invalid2FAError(Exception):
    pass

# =========================================================
# 🔄 AUTO BACKUP (ROLLING + SAFE WRITE)
# =========================================================

def auto_export_backup(fernet, out_dir=BACKUP_DIR):
    """
    Create encrypted rolling backup (Password_vault.vault).
    OneDrive-safe atomic write.
    """
    os.makedirs(out_dir, exist_ok=True)

    rows = fetch_entries_for_backup(fake=False)
    export_list = []

    for id_, service, blob, is_deleted, updated_at in rows:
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
            "exported_at": datetime.utcnow().isoformat() + "Z",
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
        "token_b64": base64.b64encode(token).decode("ascii")
    }

    out_bytes = json.dumps(
        wrapper,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":")
    ).encode("utf-8")

    final_path = os.path.join(out_dir, "Password_vault.vault")
    temp_path = final_path + ".tmp"

    for _ in range(5):
        try:
            with open(temp_path, "wb") as fh:
                fh.write(out_bytes)
            os.replace(temp_path, final_path)
            break
        except PermissionError:
            time.sleep(0.4)
    else:
        raise PermissionError("Backup file locked by sync client")

    sha = hashlib.sha256(out_bytes).hexdigest()
    with open(final_path + ".sha256", "w") as fh:
        fh.write(sha)

    secure_file_permissions(final_path)
    return final_path


# =========================================================
# 🔁 BACKUP ROTATION
# =========================================================

def rotate_backups(out_dir=BACKUP_DIR, keep=BACKUP_KEEP):
    """
    Keep only N newest backups (vault_latest excluded).
    """
    try:
        files = sorted(
            f for f in os.listdir(out_dir)
            if f.endswith(".vault") and f != "Password_vault.vault"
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
    rows = fetch_entries_for_backup(fake=False)
    export_list = []

    for id_, service, blob, is_deleted, updated_at in rows:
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
            "exported_at": datetime.utcnow().isoformat() + "Z",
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

    secure_file_permissions(out_file)
    return out_file

def export_encrypted_selected_entries(fernet, entry_ids, out_file, fake=False):
    """
    Export ONLY the selected encrypted entries to a user-selected file.
    """
    if not entry_ids: return
    table = "fake_entries" if fake else "entries"
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    placeholders = ",".join("?" for _ in entry_ids)
    c.execute(f"SELECT id, service, data, is_deleted, updated_at FROM {table} WHERE id IN ({placeholders})", entry_ids)
    rows = c.fetchall()
    conn.close()

    export_list = []
    for id_, service, blob, is_deleted, updated_at in rows:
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
            "exported_at": datetime.utcnow().isoformat() + "Z",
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

    secure_file_permissions(out_file)
    return out_file


# =========================================================
# 📥 MANUAL IMPORT (SAFE)
# =========================================================

def import_encrypted_file(fernet, in_file, otp_code=None):
    """
    Import encrypted backup into existing DB.
    """
    with open(in_file, "rb") as fh:
        data = fh.read()

    wrapper = json.loads(data.decode("utf-8"))
    token = base64.b64decode(wrapper["token_b64"])

    raw = fernet.decrypt(token)
    payload = json.loads(raw.decode("utf-8"))
    
    security_export = payload.get("security_export", {})
    sec_table = security_export.get('security_table', {})
    otp_secret = sec_table.get('otp_secret')
    
    if otp_secret:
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
             is_valid_totp = verify_otp(real_secret, otp_code)
             
        if not is_valid_totp:
             input_hash = hashlib.sha256(otp_code.encode()).hexdigest()
             backup_recovery_hashes = security_export.get('recovery_codes', [])
             
             if input_hash not in backup_recovery_hashes:
                 if not decrypted_ok:
                      raise Invalid2FAError("Backup 2FA Data Corrupt & Invalid Recovery Code")
                 raise Invalid2FAError("Invalid 2FA Code or Recovery Code for this backup.")

    entries = payload.get("entries", [])

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()

    for item in entries:
        name = item.get("service")
        blob = base64.b64decode(item.get("data_b64"))
        
        # To populate performance columns, we decrypt once during import
        updated_at = ""
        category = "All"
        is_favorite = 0
        try:
            p = decrypt_entry(fernet, blob)
            # Use current time as fallback if missing to avoid 'Never' status
            updated_at = p.get("updated_at") or datetime.utcnow().isoformat() + "Z"
            category = p.get("category", "All")
            is_favorite = 1 if p.get("favorite", False) else 0
        except:
            updated_at = datetime.utcnow().isoformat() + "Z"

        c.execute(
            "INSERT INTO entries (service, data, updated_at, category, is_favorite) VALUES (?, ?, ?, ?, ?)",
            (name, blob, updated_at, category, is_favorite)
        )



    conn.commit()
    conn.close()
    
    return len(entries)


# =========================================================
# ♻️ FULL RESTORE (DB DELETED / NEW SYSTEM)
# =========================================================

def restore_from_vault(master_password, vault_path, clear_existing=False, otp_code=None):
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

    key = derive_key(master_password, salt)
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
             is_valid_totp = verify_otp(real_secret, otp_code)
             
        if not is_valid_totp:
             input_hash = hashlib.sha256(otp_code.encode()).hexdigest()
             

             
             if input_hash in backup_recovery_hashes:

                 used_recovery_hash = input_hash
             else:

                 if not decrypted_ok:
                      raise Invalid2FAError("2FA Data Corrupt & Invalid Recovery Code")
                 raise Invalid2FAError("Invalid 2FA Code or Recovery Code")

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()

    c.execute(
        "INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
        (SALT_KEY, salt)
    )

    if clear_existing:
        c.execute("DELETE FROM entries")
        c.execute("DELETE FROM security") 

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
            updated_at = item_updated_at or p.get("updated_at") or datetime.utcnow().isoformat() + "Z"
            category = p.get("category", "All")
            is_favorite = 1 if p.get("favorite", False) else 0
        except:
            updated_at = item_updated_at or datetime.utcnow().isoformat() + "Z"

        c.execute(
            "INSERT INTO entries (service, data, updated_at, category, is_favorite, is_deleted) VALUES (?, ?, ?, ?, ?, ?)",
            (name, blob, updated_at, category, is_favorite, is_deleted)
        )



    conn.commit()
    conn.close()
    
    if security_export:
        restore_security_import(security_export)
        
    if used_recovery_hash:
        try:
            conn = sqlite3.connect(DB_FILE)
            c = conn.cursor()
            c.execute("DELETE FROM recovery_codes WHERE code_hash = ?", (used_recovery_hash,))
            conn.commit()
            conn.close()

        except Exception as e:
            print(f"WARNING: Failed to consume recovery code: {e}")

    return len(entries)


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
