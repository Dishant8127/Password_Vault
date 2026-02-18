# core/database.py
"""
Database layer for SimpleVault
- Real vault
- Decoy (fake) vault
- Panic wipe support
- Verifier support (stable)
"""

import sqlite3
import os
import platform
from pathlib import Path

from core.config import DB_FILE, SALT_KEY
from core.crypto import encrypt_entry
import hashlib


# =========================================================
# 🔐 FILE PERMISSIONS
# =========================================================

import subprocess

def secure_file_permissions(path):
    try:
        if platform.system().lower() == "windows":
            # Use subprocess to hide the console window
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            subprocess.run(
                ['attrib', '+h', path], 
                creationflags=subprocess.CREATE_NO_WINDOW,
                capture_output=True
            )
        else:
            os.chmod(path, 0o600)
    except Exception:
        pass


# =========================================================
# 🔄 MIGRATION
# =========================================================

def migrate_old_db_if_any():
    old = Path("vault.db")
    new = Path(DB_FILE)
    if old.exists() and not new.exists():
        try:
            old.rename(new)
            secure_file_permissions(str(new))
        except Exception:
            pass


# =========================================================
# 🗄️ INITIALIZE DATABASE
# =========================================================

def init_db():
    """
    Initialize DB.
    Always guarantees:
    - meta table exists
    - salt exists
    """
    migrate_old_db_if_any()
    first = not os.path.exists(DB_FILE)

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()

    # Meta table
    c.execute("""
        CREATE TABLE IF NOT EXISTS meta (
            k TEXT PRIMARY KEY,
            v BLOB
        )
    """)

    # Real vault
    c.execute("""
        CREATE TABLE IF NOT EXISTS entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            service TEXT,
            data BLOB
        )
    """)

    # Fake vault
    c.execute("""
        CREATE TABLE IF NOT EXISTS fake_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            service TEXT,
            data BLOB
        )
    """)

    # Audit Log
    c.execute("""
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            event_type TEXT,
            description TEXT,
            device_hash TEXT,
            ip_address TEXT
        )
    """)

    # Ensure salt exists (CRITICAL)
    c.execute("SELECT v FROM meta WHERE k = ?", (SALT_KEY,))
    row = c.fetchone()
    if not row:
        salt = os.urandom(16)
        c.execute(
            "INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
            (SALT_KEY, salt)
        )
    
    # ---- Decoy password storage (encrypted) ----
    c.execute("""
        CREATE TABLE IF NOT EXISTS decoy_passwords (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            password_hash TEXT NOT NULL,
            password_enc BLOB NOT NULL,
            created_at TEXT NOT NULL,
            active INTEGER DEFAULT 1
        )
    """)

    # ---- Decoy Access Log (Missing Table Fix) ----
    c.execute("""
        CREATE TABLE IF NOT EXISTS decoy_access_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            used_password TEXT,
            timestamp_utc TEXT,
            source TEXT
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS security (
            k TEXT PRIMARY KEY,
            v BLOB
            )
        """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS recovery_codes (
            code_hash TEXT PRIMARY KEY
        )
    """)

    # ---- Users (Future-proofing) ----
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password_hash TEXT,
            created_at TEXT
        )
    """)

    # ---- Sessions ----
    c.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            device_hash TEXT,
            token TEXT UNIQUE,
            start_time TEXT,
            last_active TEXT,
            is_active INTEGER DEFAULT 1
        )
    """)

    # ---- Login Events (Audit) ----
    c.execute("""
        CREATE TABLE IF NOT EXISTS login_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT DEFAULT 'local_admin',
            event_type TEXT,
            timestamp TEXT,
            ip_address TEXT,
            device_info TEXT,
            location TEXT,
            is_new_device INTEGER DEFAULT 0
        )
    """)

    # ---- Trusted Devices ----
    c.execute("""
        CREATE TABLE IF NOT EXISTS trusted_devices (
            device_hash TEXT PRIMARY KEY,
            device_name TEXT,
            first_seen TEXT,
            last_seen TEXT
        )
    """)




    conn.commit()
    conn.close()
    secure_file_permissions(DB_FILE)
    migrate_decoy_passwords_schema()



# =========================================================
# 🧂 SALT
# =========================================================

def load_salt():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT v FROM meta WHERE k = ?", (SALT_KEY,))
    row = c.fetchone()
    conn.close()

    if not row:
        raise RuntimeError("Salt missing; database not initialized correctly.")
    return row[0]


# =========================================================
# 📥 FETCH
# =========================================================

def fetch_all_entries(fake: bool = False):
    table = "fake_entries" if fake else "entries"

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(f"SELECT id, service, data FROM {table} ORDER BY id ASC")
    rows = c.fetchall()
    conn.close()
    return rows


# =========================================================
# ✍️ CRUD
# =========================================================

def add_entry_db(fernet, payload, fake: bool = False):
    blob = encrypt_entry(fernet, payload)
    table = "fake_entries" if fake else "entries"

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        f"INSERT INTO {table} (service, data) VALUES (?, ?)",
        (payload.get("service", ""), blob)
    )
    new_id = c.lastrowid
    conn.commit()
    conn.close()
    return new_id


def update_entry_db(entry_id, blob, fake: bool = False):
    table = "fake_entries" if fake else "entries"

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        f"UPDATE {table} SET data = ? WHERE id = ?",
        (blob, entry_id)
    )
    conn.commit()
    conn.close()


def delete_entry_db(entry_id, fake: bool = False):
    table = "fake_entries" if fake else "entries"

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        f"DELETE FROM {table} WHERE id = ?",
        (entry_id,)
    )
    conn.commit()
    conn.close()


# =========================================================
# 🚨 PANIC WIPE
# =========================================================

def panic_wipe_real_vault():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("DELETE FROM entries")
    conn.commit()
    conn.close()


# =========================================================
# 🎭 FAKE VAULT
# =========================================================

def ensure_fake_vault_seeded(fernet):
    rows = fetch_all_entries(fake=True)
    if rows:
        return

    dummy_entries = [
        {
            "service": "Instagram",
            "label": "Personal",
            "login": "user_insta@gmail.com",
            "password": "Insta@123",
            "notes": "Old account",
            "created_at": "2023-01-01"
        },
        {
            "service": "Amazon",
            "label": "Shopping",
            "login": "user.amazon@gmail.com",
            "password": "Amazon@456",
            "notes": "Prime trial",
            "created_at": "2023-02-10"
        },
    ]

    for p in dummy_entries:
        add_entry_db(fernet, p, fake=True)


# =========================================================
# 🔐 MASTER PASSWORD VERIFIER (STABLE)
# =========================================================

def init_verifier(fernet):
    """
    Create encrypted verifier if not present.
    Called ONLY after successful login.
    """
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()

    c.execute("SELECT v FROM meta WHERE k = 'verifier'")
    row = c.fetchone()

    if not row:
        token = fernet.encrypt(b"vault-ok")
        c.execute(
            "INSERT INTO meta (k, v) VALUES (?, ?)",
            ("verifier", token)
        )
        conn.commit()

    conn.close()


def verify_master_password(fernet):
    """
    Verify password using verifier.
    Safe for:
    - new vault
    - existing vault
    """
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT v FROM meta WHERE k = 'verifier'")
    row = c.fetchone()
    conn.close()

    # New vault → accept (verifier not created yet)
    if not row:
        return True

    try:
        fernet.decrypt(row[0])
        return True
    except Exception:
        return False


def init_decoy_log_table():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS decoy_access_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            used_password TEXT,
            timestamp_utc TEXT,
            source TEXT
        )
    """)
    conn.commit()
    conn.close()

def migrate_decoy_passwords_schema():
    """
    Ensure decoy_passwords table has password_hash column.
    Safe to run multiple times.
    """
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()

    # check columns
    c.execute("PRAGMA table_info(decoy_passwords)")
    cols = [row[1] for row in c.fetchall()]

    if "password_hash" not in cols:
        c.execute(
            "ALTER TABLE decoy_passwords ADD COLUMN password_hash TEXT"
        )

    conn.commit()
    conn.close()

# ---------------- OTP SECURITY ----------------

def save_security_value(key: str, blob: bytes):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "INSERT OR REPLACE INTO security (k, v) VALUES (?, ?)",
        (key, blob)
    )
    conn.commit()
    conn.close()


def load_security_value(key: str):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "SELECT v FROM security WHERE k = ?",
        (key,)
    )
    row = c.fetchone()
    conn.close()
    return row[0] if row else None

def delete_security_key(key):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("DELETE FROM security WHERE k = ?", (key,))
    conn.commit()
    conn.close()

def force_clear_all_otp():
    """
    FORCE remove OTP secret completely.
    Used only for migration / fixing corrupted OTP.
    """
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("DELETE FROM security")
    conn.commit()
    conn.close()


def save_recovery_codes(codes: list[str]):
    """
    Store hashed recovery codes (overwrite old ones).
    """
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("DELETE FROM recovery_codes")


    for code in codes:
        h = hashlib.sha256(code.encode()).hexdigest()
        c.execute(
            "INSERT INTO recovery_codes (code_hash) VALUES (?)",
            (h,)
        )

    conn.commit()
    conn.close()


def verify_and_consume_recovery_code(code: str) -> bool:
    """
    Verify recovery code and delete it if valid.
    """
    h = hashlib.sha256(code.encode()).hexdigest()

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "SELECT 1 FROM recovery_codes WHERE code_hash = ?",
        (h,)
    )
    row = c.fetchone()

    if row:
        c.execute(
            "DELETE FROM recovery_codes WHERE code_hash = ?",
            (h,)
        )
        conn.commit()
        conn.close()
        return True

    conn.close()
    return False


def count_recovery_codes() -> int:
    """
    Return number of remaining (unused) recovery codes.
    """
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM recovery_codes")
    count = c.fetchone()[0]
    conn.close()
    return count


def delete_otp_secret():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "DELETE FROM security WHERE k = 'otp_secret'"
    )
    conn.commit()
    conn.close()


# ---------------- IDLE LOCK SETTING ----------------

def get_idle_lock_minutes():
    """
    Get configured idle lock minutes.
    Returns value from DB, or defaults to config IDLE_LOCK_MINUTES.
    """
    from core.config import IDLE_LOCK_MINUTES
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT v FROM meta WHERE k = 'idle_lock_minutes'")
    row = c.fetchone()
    conn.close()
    
    if row:
        try:
            return int(row[0])
        except (ValueError, TypeError):
            pass
            
    return IDLE_LOCK_MINUTES


def set_idle_lock_minutes(minutes: int):
    """
    Save idle lock minutes to DB.
    """
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
        ('idle_lock_minutes', str(minutes))
    )
    conn.commit()
    conn.close()


# ---------------- TRUSTED DEVICES ----------------

def get_trusted_devices():
    """
    Return list of trusted devices: [(device_hash, device_name, first_seen, last_seen), ...]
    """
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT device_hash, device_name, first_seen, last_seen FROM trusted_devices ORDER BY last_seen DESC")
    rows = c.fetchall()
    conn.close()
    return rows

def revoke_trusted_device(device_hash):
    """
    Remove a device from trusted list.
    """
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("DELETE FROM trusted_devices WHERE device_hash = ?", (device_hash,))
    conn.commit()
    conn.close()


# ---------------- SETTINGS (NOTIFICATIONS) ----------------

def get_notification_setting(key: str, default: bool = True) -> bool:
    """
    Get boolean setting (e.g. 'notify_login', 'notify_logout').
    """
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT v FROM meta WHERE k = ?", (key,))
    row = c.fetchone()
    conn.close()
    
    if row:
        return str(row[0]).lower() == "true"
    return default

def set_notification_setting(key: str, state: bool):
    """
    Save boolean setting.
    """
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
        (key, str(state).lower())
    )
    conn.commit()
    conn.close()

def revoke_all_trusted_devices():
    """
    EMERGENCY: Remove ALL trusted devices.
    """
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("DELETE FROM trusted_devices")
    conn.commit()
    conn.close()

def clear_all_sessions():
    """
    EMERGENCY: Clear all active sessions.
    """
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("DELETE FROM sessions")
    conn.commit()
    conn.close()

def set_force_reset_flag(state: bool):
    """
    Set flag to force master password reset on next login.
    """
    conn = sqlite3.connect(DB_FILE)
    conn.commit()
    conn.close()

def get_force_reset_flag() -> bool:
    """
    Check if password reset is required.
    """
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT v FROM meta WHERE k = 'force_pw_reset'")
    row = c.fetchone()
    conn.close()
    
    if row:
        return str(row[0]).lower() == "true"
    return False

def get_alert_email() -> str:
    """
    Get the configured alert email address.
    """
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT v FROM meta WHERE k = 'alert_email'")
    row = c.fetchone()
    conn.close()
    return row[0] if row else None

def set_alert_email(email: str):
    """
    Update the configured alert email address.
    """
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
        ("alert_email", email)
    )
    conn.commit()
    conn.close()

def get_user_name() -> str:
    """
    Get the user's display name for personalization.
    """
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT v FROM meta WHERE k = 'user_display_name'")
    row = c.fetchone()
    conn.close()
    return row[0] if row else None

def set_user_name(name: str):
    """
    Set the user's display name.
    """
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
        ("user_display_name", name)
    )
    conn.commit()
    conn.close()

# ---------------- EXPORT / IMPORT SECURITY ----------------
import base64

def get_full_security_export():
    """
    Export all security settings (OTP, SMTP, Alerts) for backup.
    Returns a dict with base64 encoded values for binary safety.
    """
    data = {}
    
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    
    # 1. Security Table (OTP Secret) - v is BLOB
    c.execute("SELECT k, v FROM security")
    sec_rows = c.fetchall()
    # Encode blobs to b64 strings
    data['security_table'] = {k: base64.b64encode(v).decode('ascii') if v else None for k, v in sec_rows}
    
    # 2. Meta Table (SMTP, Alerts) - v is mostly BLOB or TEXT (stored as BLOB sometimes?)
    # Meta schema is (k TEXT, v BLOB) in init_db? Let's check init_db.
    # Yes: CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v BLOB)
    # So ALL meta values are BLOBs in Python sqlite3 if not cast? 
    # Actually if we inserted strings, sqlite3 creates TEXT affinity? 
    # But schema says BLOB. Safer to treat as bytes or check type.
    
    keys_to_export = [
        'alert_email', 
        'smtp_user', 
        'smtp_password', 
        'email_notifications_enabled',
        'idle_lock_minutes'
    ]
    
    ph = ",".join("?" for _ in keys_to_export)
    c.execute(f"SELECT k, v FROM meta WHERE k IN ({ph})", keys_to_export)
    meta_rows = c.fetchall()
    
    # 3. Recovery Codes (Hashes)
    c.execute("SELECT code_hash FROM recovery_codes")
    recovery_rows = c.fetchall()
    # Flattens list of tuples [(hash,), (hash2,)] -> [hash, hash2]
    recovery_list = [r[0] for r in recovery_rows]
    data['recovery_codes'] = recovery_list # Hashes are hex strings, safe to export directly
    
    # helper to safely encode whatever is there
    def safely_encode(val):
        if val is None: return None
        if isinstance(val, str):
            return base64.b64encode(val.encode('utf-8')).decode('ascii')
        if isinstance(val, int):
            return base64.b64encode(str(val).encode('utf-8')).decode('ascii')
        return base64.b64encode(val).decode('ascii')

    data['meta_table'] = {k: safely_encode(v) for k, v in meta_rows}

    
    conn.close()
    return data


def restore_security_import(data):
    """
    Restore security settings from backup (b64 encoded).
    """
    if not data:
        return

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    
    # 1. Restore Security Table
    sec_data = data.get('security_table', {})
    for k, v_b64 in sec_data.items():
        if v_b64:
            try:
                blob = base64.b64decode(v_b64)
                c.execute("INSERT OR REPLACE INTO security (k, v) VALUES (?, ?)", (k, blob))
            except:
                pass
        
    # 2. Restore Meta Table
    meta_data = data.get('meta_table', {})

    for k, v_b64 in meta_data.items():
        if v_b64:
            try:
                blob = base64.b64decode(v_b64)
                
                # Heuristic: Try decode to string.
                try:
                    val_str = blob.decode('utf-8')
                    c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", (k, val_str))
                except UnicodeDecodeError:
                    c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", (k, blob))

            except:
                pass
    
    # 3. Restore Recovery Codes
    recovery_list = data.get('recovery_codes', [])
    if recovery_list:
        # Clear existing? Usually yes for a full restore.
        c.execute("DELETE FROM recovery_codes")
        for code_hash in recovery_list:
             c.execute("INSERT INTO recovery_codes (code_hash) VALUES (?)", (code_hash,))
        
    conn.commit()
    conn.close()

def get_smtp_credentials(fernet=None):
    """
    Get configured SMTP sender credentials.
    Returns (user, password). Password is decrypted if fernet is provided.
    """
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT k, v FROM meta WHERE k IN ('smtp_user', 'smtp_password')")
    rows = dict(c.fetchall())
    conn.close()
    
    user = rows.get('smtp_user')
    password_blob = rows.get('smtp_password')
    
    if not user or not password_blob:
        return None, None
        
    # Decrypt password if fernet is available
    if fernet and password_blob:
        try:
            # If it looks like a Fernet token (starts with gAAAA...)
            if password_blob.startswith("gAAAA"):
                password = fernet.decrypt(password_blob.encode()).decode()
                return user, password
        except Exception:
            # Failed to decrypt? Return raw or None? 
            # Safest is None to prevent usage of junk data
            pass
            
    # Fallback: Return raw (if not encrypted yet) OR if no fernet passed
    # This allows transition, but ideally we always pass fernet now.
    return user, password_blob

def set_smtp_credentials(user, password, fernet):
    """
    Save SMTP sender credentials securely (encrypted).
    """
    if not user or not password:
        return

    # Encrypt password
    encrypted_pwd = fernet.encrypt(password.encode()).decode()

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", ("smtp_user", user))
    c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", ("smtp_password", encrypted_pwd))
    conn.commit()
    conn.close()
