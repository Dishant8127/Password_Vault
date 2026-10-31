"""
 Database layer for Password Vault
- Real vault
- Decoy (fake) vault
- Verifier support (stable)
"""

import sqlite3
import os
import platform
import getpass
from pathlib import Path

from core.config import (DB_FILE, SALT_KEY, APP_DIR, LEGACY_KDF_ITERATIONS,
                         KDF_ITERATIONS, MIN_KDF_ITERATIONS, MAX_KDF_ITERATIONS,
                         MAX_WRONG_ATTEMPTS, LOGIN_LOCKOUT_SECONDS,
                         MAX_OTP_ATTEMPTS, OTP_LOCKOUT_SECONDS, MAX_LOGIN_LOCKOUT_SECONDS)
from core.crypto import (encrypt_entry, decrypt_entry, default_kdf_params, pbkdf2_params,
                         dump_kdf_params, load_kdf_params)
import hashlib
import hmac
import base64 as _b64


# =========================================================
# 🔐 FILE PERMISSIONS
# =========================================================

import subprocess

def _restrict_windows_acl(path, is_directory=False):
    """Limit a vault path to the current account and Windows SYSTEM."""
    username = os.environ.get("USERNAME") or getpass.getuser()
    domain = os.environ.get("USERDOMAIN")
    account = f"{domain}\\{username}" if domain else username
    rights = "(OI)(CI)F" if is_directory else "F"
    try:
        result = subprocess.run(
            [
                "icacls", path, "/inheritance:r", "/grant:r",
                f"{account}:{rights}", f"*S-1-5-18:{rights}",
            ],
            capture_output=True,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return result.returncode == 0
    except Exception:
        return False


def secure_app_directory_permissions():
    """Protect the dedicated app-data directory and inherited child files."""
    try:
        if platform.system().lower() == "windows":
            return _restrict_windows_acl(APP_DIR, is_directory=True)
        os.chmod(APP_DIR, 0o700)
        return True
    except Exception:
        return False

def secure_file_permissions(path, hide=True):
    """
    Restrict access to a sensitive file (0600 on POSIX).
    On Windows `hide=True` additionally sets the Hidden attribute — used for
    the live vault.db. Backup files pass hide=False so the user can actually
    see their backups in Explorer.
    """
    try:
        if platform.system().lower() == "windows":
            if not _restrict_windows_acl(path):
                return False
            if not hide:
                return True
            try:
                subprocess.run(
                    ['attrib', '+h', path],
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    capture_output=True
                )
            except OSError:
                pass
            # Hidden is only an Explorer display preference; the ACL above is
            # the confidentiality control, so an attrib failure is not a
            # permissions failure.
            return True
        else:
            os.chmod(path, 0o600)
            return (os.stat(path).st_mode & 0o077) == 0
    except Exception:
        return False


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

def migrate_vault_columns():
    """Adds missing columns for performance optimization if they don't exist"""
    conn = None
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        
        for table in ["entries", "entries_aux"]:
            # Check for existing columns
            c.execute(f"PRAGMA table_info({table})")
            columns = [col[1] for col in c.fetchall()]
            
            if "category" not in columns:
                c.execute(f"ALTER TABLE {table} ADD COLUMN category TEXT DEFAULT 'All'")
            if "is_favorite" not in columns:
                c.execute(f"ALTER TABLE {table} ADD COLUMN is_favorite INTEGER DEFAULT 0")
                
        conn.commit()
    except Exception:
        pass
    finally:
        if conn is not None:
            conn.close()

def backfill_vault_columns(fernet, fake: bool = False):
    """Remove service/category/favorite values left in plaintext by old releases."""
    conn = None
    try:
        table = "entries_aux" if fake else "entries"
        
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("PRAGMA secure_delete = ON")
        
        c.execute(f"UPDATE {table} SET service = '', category = 'All', is_favorite = 0")
                
        conn.commit()
        return True
    except Exception:
        return False
    finally:
        if conn is not None:
            conn.close()


# =========================================================
# 🗄️ INITIALIZE DATABASE
# =========================================================

def _migrate_decoy_table_names(conn):
    """Older databases used descriptive table names; give them neutral ones."""
    legacy = {"fake_entries": "entries_aux", "decoy_passwords": "auth_aux",
              "decoy_access_log": "access_aux"}
    existing = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for old, new in legacy.items():
        if old in existing and new not in existing:
            conn.execute(f"ALTER TABLE {old} RENAME TO {new}")


def init_db():
    """
    Initialize DB.
    Always guarantees:
    - meta table exists
    - salt exists
    """
    migrate_old_db_if_any()
    if not secure_app_directory_permissions():
        raise PermissionError("Could not restrict access to the vault data directory")
    first = not os.path.exists(DB_FILE)

    try:
        conn = sqlite3.connect(DB_FILE)
        _migrate_decoy_table_names(conn)
        c = conn.cursor()

        c.execute("""
            CREATE TABLE IF NOT EXISTS meta (
                k TEXT PRIMARY KEY,
                v BLOB
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                service TEXT,
                data BLOB,
                updated_at TEXT,
                is_deleted INTEGER DEFAULT 0,
                category TEXT DEFAULT 'All',
                is_favorite INTEGER DEFAULT 0
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS entries_aux (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                service TEXT,
                data BLOB,
                updated_at TEXT,
                is_deleted INTEGER DEFAULT 0,
                category TEXT DEFAULT 'All',
                is_favorite INTEGER DEFAULT 0
            )
        """)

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

        c.execute("SELECT v FROM meta WHERE k = ?", (SALT_KEY,))
        row = c.fetchone()
        if not row:
            salt = os.urandom(16)
            c.execute(
                "INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
                (SALT_KEY, salt)
            )

        c.execute("INSERT OR IGNORE INTO meta (k, v) VALUES ('kdf_iterations', ?)",
                  (str(LEGACY_KDF_ITERATIONS),))
    
        c.execute("""
            CREATE TABLE IF NOT EXISTS auth_aux (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                password_hash TEXT NOT NULL,
                password_enc BLOB NOT NULL,
                created_at TEXT NOT NULL,
                active INTEGER DEFAULT 1
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS access_aux (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                used_password TEXT,
                timestamp_utc TEXT,
                source TEXT
            )
        """)
        # Older versions stored the entered decoy password in this log. Clear
        # those values on startup while retaining the event metadata.
        c.execute("PRAGMA secure_delete = ON")
        c.execute("UPDATE access_aux SET used_password = NULL WHERE used_password IS NOT NULL")
        c.execute("UPDATE audit_log SET device_hash = NULL, ip_address = NULL WHERE device_hash IS NOT NULL OR ip_address IS NOT NULL")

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

        c.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE,
                password_hash TEXT,
                created_at TEXT
            )
        """)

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
        c.execute("UPDATE login_events SET ip_address = NULL, device_info = NULL, location = NULL")





        conn.commit()
        conn.close()
        if not secure_file_permissions(DB_FILE):
            raise PermissionError("Could not restrict access to the vault database")
        migrate_decoy_passwords_schema()
        migrate_entries_schema()
    finally:
        conn.close()


def get_kdf_iterations():
    conn = sqlite3.connect(DB_FILE)
    try:
        row = conn.execute("SELECT v FROM meta WHERE k='kdf_iterations'").fetchone()
    finally:
        conn.close()
    try:
        iterations = int(row[0]) if row else KDF_ITERATIONS
    except (TypeError, ValueError):
        raise ValueError("Invalid stored PBKDF2 iteration count") from None
    if not MIN_KDF_ITERATIONS <= iterations <= MAX_KDF_ITERATIONS:
        raise ValueError("Unsupported stored PBKDF2 iteration count")
    return iterations


def get_kdf_params() -> dict:
    """Versioned KDF parameters of this vault (legacy vaults report PBKDF2)."""
    conn = sqlite3.connect(DB_FILE)
    try:
        row = conn.execute("SELECT v FROM meta WHERE k='kdf_params'").fetchone()
    finally:
        conn.close()
    if row and row[0]:
        text = row[0].decode("utf-8") if isinstance(row[0], (bytes, bytearray)) else row[0]
        return load_kdf_params(text)
    return pbkdf2_params(get_kdf_iterations())


def get_meta_value(key, default=None):
    conn = sqlite3.connect(DB_FILE)
    try:
        row = conn.execute("SELECT v FROM meta WHERE k = ?", (key,)).fetchone()
    finally:
        conn.close()
    if not row or row[0] is None:
        return default
    v = row[0]
    return v.decode("utf-8") if isinstance(v, (bytes, bytearray)) else v


def set_meta_value(key, value):
    conn = sqlite3.connect(DB_FILE)
    try:
        conn.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", (key, str(value)))
        conn.commit()
    finally:
        conn.close()


def get_otp_last_step() -> int:
    try:
        return int(get_meta_value("otp_last_step", 0))
    except (TypeError, ValueError):
        return 0


def clear_otp_last_step():
    conn = sqlite3.connect(DB_FILE)
    try:
        conn.execute("DELETE FROM meta WHERE k = 'otp_last_step'")
        conn.commit()
    finally:
        conn.close()


def verify_and_track_otp(secret, code) -> bool:
    """
    TOTP check with replay protection: a code is accepted ONCE. Re-entering the same
    (or an older) code inside its ~90 s validity window is refused, so a code seen over
    someone's shoulder or in a log cannot be reused.
    """
    from core.otp import totp_matched_step
    step = totp_matched_step(secret, code)
    if step is None:
        return False
    conn = sqlite3.connect(DB_FILE)
    try:
        conn.execute("BEGIN IMMEDIATE")          # check-and-set must be atomic
        row = conn.execute("SELECT v FROM meta WHERE k = 'otp_last_step'").fetchone()
        try:
            last = int(row[0]) if row else 0
        except (TypeError, ValueError):
            last = 0
        if step <= last:
            conn.rollback()
            return False
        conn.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('otp_last_step', ?)", (str(step),))
        conn.commit()
        return True
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        conn.close()


def vault_uses_secret_key() -> bool:
    return bool(get_kdf_params().get("sk"))


def set_kdf_params(params: dict):
    """Persist KDF parameters (PBKDF2 keeps using the legacy `kdf_iterations` key)."""
    text = dump_kdf_params(params)
    params = load_kdf_params(text)
    conn = sqlite3.connect(DB_FILE)
    try:
        if params["kdf"] == "pbkdf2" and not params.get("sk"):
            conn.execute("DELETE FROM meta WHERE k='kdf_params'")
            conn.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('kdf_iterations', ?)",
                         (str(params["i"]),))
        else:
            conn.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('kdf_params', ?)", (text,))
        conn.commit()
    finally:
        conn.close()


def set_kdf_iterations(iterations):
    try:
        iterations = int(iterations)
    except (TypeError, ValueError):
        raise ValueError("Invalid PBKDF2 iteration count") from None
    if not MIN_KDF_ITERATIONS <= iterations <= MAX_KDF_ITERATIONS:
        raise ValueError("Unsupported PBKDF2 iteration count")
    conn = sqlite3.connect(DB_FILE)
    try:
        conn.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('kdf_iterations', ?)",
                     (str(iterations),))
        conn.commit()
    finally:
        conn.close()


def get_login_lockout_remaining():
    from datetime import datetime, timezone
    conn = sqlite3.connect(DB_FILE)
    try:
        row = conn.execute("SELECT v FROM meta WHERE k='login_lock_until'").fetchone()
    finally:
        conn.close()
    if not row:
        return 0
    try:
        return max(0, int(float(row[0]) - datetime.now(timezone.utc).timestamp()))
    except (TypeError, ValueError):
        return 0


def increment_failed_login_attempts():
    from datetime import datetime, timezone
    conn = sqlite3.connect(DB_FILE)
    try:
        row = conn.execute("SELECT v FROM meta WHERE k='login_failures'").fetchone()
        count = int(row[0]) + 1 if row else 1
        conn.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('login_failures', ?)", (str(count),))
        if count >= MAX_WRONG_ATTEMPTS:
            # Escalating lockout: 60s, 120s, 240s ... capped at 1 hour. The
            # round counter is only reset by a successful login.
            lrow = conn.execute("SELECT v FROM meta WHERE k='login_lockouts'").fetchone()
            try:
                rounds = int(lrow[0]) + 1 if lrow else 1
            except (TypeError, ValueError):
                rounds = 1
            duration = min(LOGIN_LOCKOUT_SECONDS * (2 ** (rounds - 1)), MAX_LOGIN_LOCKOUT_SECONDS)
            until = datetime.now(timezone.utc).timestamp() + duration
            conn.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('login_lockouts', ?)", (str(rounds),))
            conn.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('login_lock_until', ?)", (str(until),))
            conn.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('login_failures', '0')")
        conn.commit()
    finally:
        conn.close()
    return count


def clear_failed_login_attempts():
    conn = sqlite3.connect(DB_FILE)
    try:
        conn.execute("DELETE FROM meta WHERE k IN ('login_failures', 'login_lock_until', 'login_lockouts')")
        conn.commit()
    finally:
        conn.close()


def get_otp_lockout_remaining():
    import math
    from datetime import datetime, timezone
    with sqlite3.connect(DB_FILE) as conn:
        row = conn.execute("SELECT v FROM meta WHERE k='otp_lock_until'").fetchone()
        started_row = conn.execute("SELECT v FROM meta WHERE k='otp_lock_started'").fetchone()
    if not row and not started_row:
        return 0
    try:
        now = datetime.now(timezone.utc).timestamp()
        if started_row:
            # Recompute from the configured policy so changing
            # OTP_LOCKOUT_SECONDS also updates an active lockout.
            lock_until = float(started_row[0]) + OTP_LOCKOUT_SECONDS
            return max(0, math.ceil(lock_until - now))
        else:
            # Compatibility with lockouts created before the start timestamp
            # was stored. Apply a shorter new policy immediately, but do not
            # extend an old lockout whose original start time is unknown.
            legacy_remaining = math.ceil(float(row[0]) - now)
            return max(0, min(legacy_remaining, OTP_LOCKOUT_SECONDS))
    except (TypeError, ValueError):
        return 0


def increment_failed_otp_attempts():
    from datetime import datetime, timezone
    with sqlite3.connect(DB_FILE) as conn:
        row = conn.execute("SELECT v FROM meta WHERE k='otp_failures'").fetchone()
        try:
            count = int(row[0]) + 1 if row else 1
        except (TypeError, ValueError):
            count = 1
        conn.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('otp_failures', ?)", (str(count),))
        if count >= MAX_OTP_ATTEMPTS:
            now = datetime.now(timezone.utc).timestamp()
            until = now + OTP_LOCKOUT_SECONDS
            conn.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('otp_lock_until', ?)", (str(until),))
            conn.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('otp_lock_started', ?)", (str(now),))
            conn.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('otp_failures', '0')")
    return count


def clear_failed_otp_attempts():
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute("DELETE FROM meta WHERE k IN ('otp_failures', 'otp_lock_until', 'otp_lock_started')")



# =========================================================
# 🧂 SALT
# =========================================================

def load_salt():
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT v FROM meta WHERE k = ?", (SALT_KEY,))
        row = c.fetchone()
        conn.close()

        if not row:
            raise RuntimeError("Salt missing; database not initialized correctly.")
        return row[0]
    finally:
        conn.close()


# =========================================================
# 📥 FETCH
# =========================================================

def fetch_all_entries(fake: bool = False):
    """Fetch active entries (not deleted)"""
    table = "entries_aux" if fake else "entries"

    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute(f"SELECT id, service, data FROM {table} WHERE is_deleted = 0 OR is_deleted IS NULL ORDER BY id ASC")
        rows = c.fetchall()
        conn.close()
        return rows
    finally:
        conn.close()

def fetch_entries_for_backup(fake: bool = False):
    """Fetch ALL entries including deleted ones for backup purposes"""
    table = "entries_aux" if fake else "entries"

    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute(f"SELECT id, service, data, is_deleted, updated_at FROM {table} ORDER BY id ASC")
        rows = c.fetchall()
        conn.close()
        return rows
    finally:
        conn.close()

def fetch_deleted_entries(fake: bool = False, fernet=None):
    """Fetch minimal metadata for entries currently in the Recycle Bin"""
    table = "entries_aux" if fake else "entries"

    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        # Fetch only ID and Service Name (instant even for thousands of rows)
        c.execute(f"SELECT id, data FROM {table} WHERE is_deleted = 1 ORDER BY id DESC")
        rows = c.fetchall()
        conn.close()
        if fernet is None:
            return [(row_id, "Deleted entry") for row_id, _ in rows]
        result = []
        for row_id, blob in rows:
            try:
                result.append((row_id, decrypt_entry(fernet, blob).get("service", "Deleted entry")))
            except Exception:
                result.append((row_id, "Unavailable entry"))
        return result
    finally:
        conn.close()

def fetch_vault_entries_paged(fake: bool = False, limit=20, offset=0, search_query=None, category="All", filter_type="all", sort_by="recent", fernet=None):
    """
    Fetch vault list metadata after decrypting entries so service/category/favorite
    values never need to be stored in plaintext columns.
    sort_by: "recent" | "alpha_asc" | "alpha_desc"
    """
    table = "entries_aux" if fake else "entries"
    
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
    
        query = f"SELECT id, updated_at, data, is_deleted FROM {table} WHERE is_deleted = 0 OR is_deleted IS NULL"
    
        query += " ORDER BY id DESC"
        c.execute(query)
        rows = c.fetchall()
        conn.close()
        result = []
        from datetime import datetime, timezone, timedelta
        cutoff = datetime.now(timezone.utc) - timedelta(days=90)
        needle = (search_query or "").strip().casefold()
        for row_id, updated, blob, _ in rows:
            try:
                payload = decrypt_entry(fernet, blob) if fernet else {}
            except Exception:
                continue
            service = payload.get("service", "")
            if needle and needle not in service.casefold() and needle not in str(payload.get("login", "")).casefold():
                continue
            if category and category != "All" and payload.get("category", "All") != category:
                continue
            if filter_type == "favorites" and not payload.get("favorite", False):
                continue
            if filter_type == "old":
                try:
                    stamp = datetime.fromisoformat((updated or "").replace("Z", "+00:00"))
                    if stamp.tzinfo is None: stamp = stamp.replace(tzinfo=timezone.utc)
                    if stamp >= cutoff: continue
                except Exception:
                    continue
            result.append((row_id, service))
        if sort_by == "alpha_asc": result.sort(key=lambda row: row[1].casefold())
        elif sort_by == "alpha_desc": result.sort(key=lambda row: row[1].casefold(), reverse=True)
        return result[offset:offset + limit]
    finally:
        conn.close()

def count_vault_entries(fake: bool = False, search_query=None, category="All", filter_type="all", fernet=None):
    """Get total count for current filters (needed for scroll bar logic)"""
    table = "entries_aux" if fake else "entries"
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        if fernet is None and not search_query and category == "All" and filter_type == "all":
            c.execute(f"SELECT COUNT(*) FROM {table} WHERE is_deleted = 0 OR is_deleted IS NULL")
            count = c.fetchone()[0]
            conn.close()
            return count
        c.execute(f"SELECT id FROM {table} WHERE is_deleted = 0 OR is_deleted IS NULL")
        ids = [row[0] for row in c.fetchall()]
        conn.close()
        return len(fetch_vault_entries_paged(fake, limit=len(ids), offset=0,
            search_query=search_query, category=category, filter_type=filter_type,
            sort_by="recent", fernet=fernet))
    finally:
        conn.close()

def fetch_entry_details(entry_ids: list[int], fake: bool = False):
    """Fetch full details (data blob and timestamp) for specific entries (on-demand)"""
    if not entry_ids: return []
    table = "entries_aux" if fake else "entries"

    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
    
        # Use IN clause for batch fetch
        placeholders = ",".join("?" for _ in entry_ids)
        c.execute(f"SELECT id, updated_at, data FROM {table} WHERE id IN ({placeholders})", entry_ids)
        rows = c.fetchall()
        conn.close()
        return rows
    finally:
        conn.close()


# =========================================================
# ✍️ CRUD
# =========================================================

def _store_entry_db(entry_id, fernet, payload, fake=False):
    blob = encrypt_entry(fernet, payload)
    table = "entries_aux" if fake else "entries"
    service_name = ""
    updated_at = payload.get("updated_at", "")
    category = "All"
    is_favorite = 0
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        if entry_id is None:
            c.execute(
                f"INSERT INTO {table} (service, data, updated_at, category, is_favorite) VALUES (?, ?, ?, ?, ?)",
                (service_name, blob, updated_at, category, is_favorite),
            )
            result = c.lastrowid
        else:
            c.execute(
                f"UPDATE {table} SET service = ?, data = ?, updated_at = ?, category = ?, is_favorite = ? WHERE id = ?",
                (service_name, blob, updated_at, category, is_favorite, entry_id),
            )
            result = None
        conn.commit()
        return result
    finally:
        conn.close()


def add_entry_db(fernet, payload, fake: bool = False):
    return _store_entry_db(None, fernet, payload, fake)


def update_entry_db(entry_id, fernet, payload, fake: bool = False):
    _store_entry_db(entry_id, fernet, payload, fake)


def delete_entry_db(entry_id, fake: bool = False):
    """Soft-delete an entry by moving it to the Recycle Bin.
    Sets updated_at to now so the 30-day auto-purge countdown starts from deletion time."""
    from datetime import datetime, timezone
    table = "entries_aux" if fake else "entries"
    deleted_at = datetime.now(timezone.utc).isoformat()

    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute(
            f"UPDATE {table} SET is_deleted = 1, updated_at = ? WHERE id = ?",
            (deleted_at, entry_id,)
        )
        conn.commit()
        conn.close()
    finally:
        conn.close()

def delete_vault_entries_batch(entry_ids: list, fake: bool = False):
    """Soft-delete multiple entries in a single transaction"""
    if not entry_ids: return
    from datetime import datetime, timezone
    table = "entries_aux" if fake else "entries"
    deleted_at = datetime.now(timezone.utc).isoformat()
    
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        placeholders = ",".join("?" for _ in entry_ids)
        c.execute(
            f"UPDATE {table} SET is_deleted = 1, updated_at = ? WHERE id IN ({placeholders})",
            [deleted_at] + entry_ids
        )
        conn.commit()
        conn.close()
    finally:
        conn.close()

def restore_entry_db(entry_id, fake: bool = False):
    """Restore an entry from the Recycle Bin"""
    table = "entries_aux" if fake else "entries"

    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute(
            f"UPDATE {table} SET is_deleted = 0 WHERE id = ?",
            (entry_id,)
        )
        conn.commit()
        conn.close()
    finally:
        conn.close()

def hard_delete_entry_db(entry_id, fake: bool = False):
    """Permanently delete an entry from the database"""
    table = "entries_aux" if fake else "entries"

    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("PRAGMA secure_delete = ON")
        c.execute(
            f"DELETE FROM {table} WHERE id = ?",
            (entry_id,)
        )
        if not fake:
            # Old passwords of a permanently deleted entry must not live on forever.
            c.execute("DELETE FROM password_history WHERE entry_id = ?", (entry_id,))
        conn.commit()
        conn.close()
    finally:
        conn.close()


def auto_purge_expired_deleted(days: int = 30) -> int:
    """
    Permanently delete entries that have been in the Recycle Bin
    for more than `days` days. Runs automatically on app startup.
    Returns the number of entries purged.
    """
    from datetime import datetime, timezone, timedelta
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    cutoff_str = cutoff.isoformat()

    total_purged = 0
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()

        c.execute("PRAGMA secure_delete = ON")
        try:
            c.execute(
                "DELETE FROM password_history WHERE entry_id IN "
                "(SELECT id FROM entries WHERE is_deleted = 1 AND updated_at IS NOT NULL AND updated_at <= ?)",
                (cutoff_str,)
            )
        except Exception:
            pass
        for table in ["entries", "entries_aux"]:
            try:
                c.execute(
                    f"DELETE FROM {table} WHERE is_deleted = 1 AND updated_at IS NOT NULL AND updated_at <= ?",
                    (cutoff_str,)
                )
                total_purged += c.rowcount
            except Exception:
                pass

        conn.commit()
        conn.close()
        return total_purged
    finally:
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
    try:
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
    finally:
        conn.close()


def has_master_password_verifier():
    """Return whether a master-password verifier has been initialized."""
    with sqlite3.connect(DB_FILE) as conn:
        row = conn.execute("SELECT 1 FROM meta WHERE k = 'verifier'").fetchone()
    return row is not None


def verify_master_password(fernet):
    """
    Verify password using verifier.
    Safe for:
    - new vault
    - existing vault
    """
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT v FROM meta WHERE k = 'verifier'")
        row = c.fetchone()
        conn.close()

        if not row:
            return True

        try:
            fernet.decrypt(row[0])
            return True
        except Exception:
            return False
    finally:
        conn.close()


def init_decoy_log_table():
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS access_aux (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                used_password TEXT,
                timestamp_utc TEXT,
                source TEXT
            )
        """)
        conn.commit()
        conn.close()
    finally:
        conn.close()

def migrate_decoy_passwords_schema():
    """
    Ensure auth_aux table has password_hash column.
    Safe to run multiple times.
    """
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()

        c.execute("PRAGMA table_info(auth_aux)")
        cols = [row[1] for row in c.fetchall()]

        if "password_hash" not in cols:
            c.execute(
                "ALTER TABLE auth_aux ADD COLUMN password_hash TEXT"
            )
        conn.commit()
        conn.close()
    finally:
        conn.close()

def migrate_entries_schema():
    """
    Ensure entries and entries_aux tables have updated_at AND is_deleted columns.
    Also creates password_history table if not present.
    """
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()

        for table in ["entries", "entries_aux"]:
            c.execute(f"PRAGMA table_info({table})")
            cols = [row[1] for row in c.fetchall()]

            if "updated_at" not in cols:
                c.execute(f"ALTER TABLE {table} ADD COLUMN updated_at TEXT")

            if "is_deleted" not in cols:
                c.execute(f"ALTER TABLE {table} ADD COLUMN is_deleted INTEGER DEFAULT 0")

        # Password history table
        c.execute("""
            CREATE TABLE IF NOT EXISTS password_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entry_id INTEGER NOT NULL,
                password_enc BLOB NOT NULL,
                changed_at TEXT NOT NULL
            )
        """)

        conn.commit()
        conn.close()
    finally:
        conn.close()


def save_security_value(key: str, blob: bytes):
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute(
            "INSERT OR REPLACE INTO security (k, v) VALUES (?, ?)",
            (key, blob)
        )
        conn.commit()
        conn.close()
    finally:
        conn.close()


def load_security_value(key: str):
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute(
            "SELECT v FROM security WHERE k = ?",
            (key,)
        )
        row = c.fetchone()
        conn.close()
        return row[0] if row else None
    finally:
        conn.close()

def delete_security_key(key):
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("DELETE FROM security WHERE k = ?", (key,))
        conn.commit()
        conn.close()
    finally:
        conn.close()

def force_clear_all_otp():
    """
    FORCE remove OTP secret completely.
    Used only for migration / fixing corrupted OTP.
    """
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("DELETE FROM security")
        conn.commit()
        conn.close()
    finally:
        conn.close()


_RC_SCHEME = "rc1"
_RC_ITERATIONS = 300_000


def _normalize_recovery_code(code) -> str:
    return (code or "").strip().upper()


def hash_recovery_code(code: str, salt: bytes = None, iterations: int = _RC_ITERATIONS) -> str:
    """Salted PBKDF2 hash:  rc1$<iterations>$<salt_b64>$<digest_b64>."""
    salt = os.urandom(16) if salt is None else salt
    digest = hashlib.pbkdf2_hmac("sha256", _normalize_recovery_code(code).encode("utf-8"), salt, iterations)
    return f"{_RC_SCHEME}${iterations}${_b64.b64encode(salt).decode()}${_b64.b64encode(digest).decode()}"


def recovery_code_matches(code: str, stored: str) -> bool:
    """
    Constant-time check against a stored hash. Understands the new salted
    format and the legacy unsalted SHA-256 hex format (old vaults/backups).
    """
    if not code or not stored:
        return False
    try:
        if len(stored) == 64 and "$" not in stored:          # legacy
            legacy = hashlib.sha256(code.encode()).hexdigest()
            legacy_norm = hashlib.sha256(_normalize_recovery_code(code).encode()).hexdigest()
            return hmac.compare_digest(stored, legacy) or hmac.compare_digest(stored, legacy_norm)
        scheme, iterations, salt, expected = stored.split("$", 3)
        if scheme != _RC_SCHEME:
            return False
        iterations = int(iterations)
        if not 50_000 <= iterations <= 2_000_000:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", _normalize_recovery_code(code).encode("utf-8"),
                                     _b64.b64decode(salt), iterations)
        return hmac.compare_digest(actual, _b64.b64decode(expected))
    except (ValueError, TypeError):
        return False


def find_matching_recovery_hash(code: str, stored_hashes):
    """Return the stored hash that `code` matches, or None."""
    for stored in stored_hashes or []:
        if recovery_code_matches(code, stored):
            return stored
    return None


def save_recovery_codes(codes: list[str]):
    """
    Store salted+slow hashes of recovery codes (overwrite old ones).
    """
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("DELETE FROM recovery_codes")

        for code in codes:
            c.execute(
                "INSERT INTO recovery_codes (code_hash) VALUES (?)",
                (hash_recovery_code(code),)
            )

        conn.commit()
        conn.close()
    finally:
        conn.close()


def verify_and_consume_recovery_code(code: str) -> bool:
    """
    Verify recovery code and delete it if valid (single use).
    """
    conn = sqlite3.connect(DB_FILE)
    try:
        c = conn.cursor()
        c.execute("SELECT code_hash FROM recovery_codes")
        match = find_matching_recovery_hash(code, [r[0] for r in c.fetchall()])
        if match is None:
            return False
        c.execute("DELETE FROM recovery_codes WHERE code_hash = ?", (match,))
        conn.commit()
        return True
    finally:
        conn.close()


def count_recovery_codes() -> int:
    """
    Return number of remaining (unused) recovery codes.
    """
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM recovery_codes")
        count = c.fetchone()[0]
        conn.close()
        return count
    finally:
        conn.close()


def delete_otp_secret():
    """Remove OTP secret from security table"""
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute(
            "DELETE FROM security WHERE k = 'otp_secret'"
        )
        conn.commit()
        conn.close()
    finally:
        conn.close()

def is_otp_enabled() -> bool:
    """Check if OTP/2FA is enabled (Shared Logic)"""
    try:
        return load_security_value("otp_secret") is not None
    except Exception:
        return False

def is_cloud_backup_enabled() -> bool:
    """Check if cloud backup (OneDrive) is enabled (Shared Logic)"""
    from core.config import BACKUP_DIR
    from core.config import is_cloud_synced_path
    return is_cloud_synced_path(BACKUP_DIR)


def get_idle_lock_minutes():
    """
    Get configured idle lock minutes.
    Returns value from DB, or defaults to config IDLE_LOCK_MINUTES.
    """
    from core.config import IDLE_LOCK_MINUTES
    try:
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
    finally:
        conn.close()


def set_idle_lock_minutes(minutes: int):
    """
    Save idle lock minutes to DB.
    """
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute(
            "INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
            ('idle_lock_minutes', str(minutes))
        )
        conn.commit()
        conn.close()
    finally:
        conn.close()


def get_notification_setting(key: str, default: bool = True) -> bool:
    """
    Get boolean setting (e.g. 'notify_login', 'notify_logout').
    """
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT v FROM meta WHERE k = ?", (key,))
        row = c.fetchone()
        conn.close()
    
        if row:
            return str(row[0]).lower() == "true"
        return default
    finally:
        conn.close()

def set_notification_setting(key: str, state: bool):
    """
    Save boolean setting.
    """
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute(
            "INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
            (key, str(state).lower())
        )
        conn.commit()
        conn.close()
    finally:
        conn.close()


# =========================================================
# 📜 PASSWORD HISTORY
# =========================================================

_HISTORY_KEEP = 5  # max entries per password

def save_password_history(fernet, entry_id: int, old_password: str):
    """
    Encrypt and store an old password for an entry.
    Keeps only the latest _HISTORY_KEEP entries.
    """
    if not old_password:
        return
    from core.crypto import encrypt_entry
    from datetime import datetime, timezone
    blob = encrypt_entry(fernet, {"password": old_password})
    changed_at = datetime.now(timezone.utc).isoformat()

    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute(
            "INSERT INTO password_history (entry_id, password_enc, changed_at) VALUES (?, ?, ?)",
            (entry_id, blob, changed_at)
        )
        # Prune oldest beyond limit
        c.execute(
            """
            DELETE FROM password_history WHERE id NOT IN (
                SELECT id FROM password_history WHERE entry_id = ?
                ORDER BY id DESC LIMIT ?
            ) AND entry_id = ?
            """,
            (entry_id, _HISTORY_KEEP, entry_id)
        )
        conn.commit()
        conn.close()
    finally:
        conn.close()


def get_password_history(fernet, entry_id: int) -> list:
    """
    Fetch and decrypt password history for an entry.
    Returns list of dicts with 'password' and 'changed_at'.
    """
    from core.crypto import decrypt_entry
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute(
            "SELECT password_enc, changed_at FROM password_history WHERE entry_id = ? ORDER BY id DESC",
            (entry_id,)
        )
        rows = c.fetchall()
        conn.close()

        history = []
        for blob, changed_at in rows:
            try:
                data = decrypt_entry(fernet, blob)
                history.append({
                    "password": data.get("password", ""),
                    "changed_at": changed_at,
                })
            except Exception:
                continue
        return history
    finally:
        conn.close()


def clear_password_history(entry_id: int):
    """Delete all history for an entry (e.g. when entry is deleted)."""
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("DELETE FROM password_history WHERE entry_id = ?", (entry_id,))
        conn.commit()
        conn.close()
    finally:
        conn.close()


# =========================================================
# 🏷️ CUSTOM CATEGORIES
# =========================================================

import json

BUILTIN_CATEGORIES = [
    "Personal", "Work", "Finance", "Social Media",
    "Shopping", "Entertainment", "Education", "Other"
]


def get_custom_categories() -> list:
    """Return user-defined custom category names."""
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT v FROM meta WHERE k = 'custom_categories'")
        row = c.fetchone()
        conn.close()
        raw = _open_meta(row[0]) if row and row[0] else None
        if raw:
            try:
                return json.loads(raw)
            except Exception:
                pass
        return []
    finally:
        conn.close()


def save_custom_categories(cats: list):
    """Persist user-defined category names."""
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute(
            "INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
            ('custom_categories', _seal_meta(json.dumps(cats)))
        )
        conn.commit()
        conn.close()
    finally:
        conn.close()


def get_all_categories() -> list:
    """Return built-in + custom categories, with 'Other' always at the end."""
    custom = get_custom_categories()
    seen = set(BUILTIN_CATEGORIES)
    extra = [c for c in custom if c not in seen]
    all_cats = BUILTIN_CATEGORIES + extra
    if "Other" in all_cats:
        all_cats.remove("Other")
        all_cats.append("Other")
    return all_cats


# =========================================================
# 🔒 LOCK ON MINIMIZE
# =========================================================

def get_lock_on_minimize() -> bool:
    """Return whether the vault should lock when minimized."""
    return get_notification_setting('lock_on_minimize', default=False)


def set_lock_on_minimize(state: bool):
    """Set lock-on-minimize preference."""
    set_notification_setting('lock_on_minimize', state)


def clear_all_sessions():
    """
    EMERGENCY: Clear all active sessions.
    """
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("DELETE FROM sessions")
        conn.commit()
        conn.close()
    finally:
        conn.close()

def set_force_reset_flag(state: bool):
    """
    Set flag to force master password reset on next login.
    """
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute(
            "INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
            ("force_pw_reset", str(state).lower())
        )
        conn.commit()
        conn.close()
    finally:
        conn.close()

def get_force_reset_flag() -> bool:
    """
    Check if password reset is required.
    """
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT v FROM meta WHERE k = 'force_pw_reset'")
        row = c.fetchone()
        conn.close()
    
        if row:
            return str(row[0]).lower() == "true"
        return False
    finally:
        conn.close()

# --- metadata encrypted with the vault key -----------------------------------------------
# alert e-mail, SMTP user name, display name and custom category names used to sit in the
# database in plain text. They are now sealed with the vault key ("enc1:" + Fernet token).
ENC_PREFIX = "enc1:"
ENCRYPTED_META_KEYS = ("alert_email", "smtp_user", "user_display_name", "custom_categories")
_session_fernet = None


def bind_session_key(fernet):
    """Called after a real (non-decoy) sign-in and after every re-key."""
    global _session_fernet
    _session_fernet = fernet


def unbind_session_key():
    global _session_fernet
    _session_fernet = None


def _seal_meta(value, fernet=None):
    f = fernet or _session_fernet
    if value is None or f is None:
        return value                      # not signed in: stored as before, sealed at the next sign-in
    return ENC_PREFIX + f.encrypt(str(value).encode("utf-8")).decode("ascii")


def _open_meta(raw, fernet=None):
    if raw is None:
        return None
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode("utf-8", "replace")
    if not raw.startswith(ENC_PREFIX):
        return raw                        # older plaintext value
    f = fernet or _session_fernet
    if f is None:
        return None
    try:
        return f.decrypt(raw[len(ENC_PREFIX):].encode("ascii")).decode("utf-8")
    except Exception:
        return None


def encrypt_plain_meta(fernet) -> int:
    """Seal any metadata that is still stored in plain text. Idempotent; returns how many were sealed."""
    sealed = 0
    conn = sqlite3.connect(DB_FILE)
    try:
        # The replaced cell may contain the old plaintext e-mail/name/category
        # values. Ask SQLite to scrub deleted cell content during the update.
        conn.execute("PRAGMA secure_delete = ON")
        for key in ENCRYPTED_META_KEYS:
            row = conn.execute("SELECT v FROM meta WHERE k = ?", (key,)).fetchone()
            if not row or row[0] is None:
                continue
            raw = row[0].decode("utf-8", "replace") if isinstance(row[0], (bytes, bytearray)) else row[0]
            if raw.startswith(ENC_PREFIX):
                continue
            conn.execute("UPDATE meta SET v = ? WHERE k = ?", (_seal_meta(raw, fernet), key))
            sealed += 1
        conn.commit()
    finally:
        conn.close()
    return sealed


def smtp_configured() -> bool:
    """True when SMTP credentials exist (no decryption; used by check_smtp.py)."""
    conn = sqlite3.connect(DB_FILE)
    try:
        rows = dict(conn.execute("SELECT k, v FROM meta WHERE k IN ('smtp_user','smtp_password')").fetchall())
    finally:
        conn.close()
    return bool(rows.get("smtp_user")) and bool(rows.get("smtp_password"))


def get_alert_email() -> str:
    """
    Get the configured alert email address.
    """
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT v FROM meta WHERE k = 'alert_email'")
        row = c.fetchone()
        conn.close()
        return _open_meta(row[0]) if row else None
    finally:
        conn.close()

def set_alert_email(email: str):
    """
    Update the configured alert email address.
    """
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute(
            "INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
            ("alert_email", _seal_meta(email))
        )
        conn.commit()
        conn.close()
    finally:
        conn.close()

def get_user_name() -> str:
    """
    Get the user's display name for personalization.
    """
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT v FROM meta WHERE k = 'user_display_name'")
        row = c.fetchone()
        conn.close()
        return _open_meta(row[0]) if row else None
    finally:
        conn.close()

def set_user_name(name: str):
    """
    Set the user's display name.
    """
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute(
            "INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
            ("user_display_name", _seal_meta(name))
        )
        conn.commit()
        conn.close()
    finally:
        conn.close()

import base64

# Only these settings may travel inside a backup. Anything else (lockout
# state, KDF parameters, verifier, force-reset flag ...) is rejected on restore.
EXPORTED_META_KEYS = (
    'alert_email',
    'smtp_user',
    'smtp_password',
    'email_notifications_enabled',
    'idle_lock_minutes',
    'lock_on_minimize',
    'custom_categories',
    'user_display_name',
)
ALLOWED_SECURITY_KEYS = ('otp_secret',)


def get_full_security_export():
    """
    Export all security settings (OTP, SMTP, Alerts) for backup.
    Returns a dict with base64 encoded values for binary safety.
    """
    data = {}
    
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
    
        c.execute("SELECT k, v FROM security")
        sec_rows = c.fetchall()
        data['security_table'] = {k: base64.b64encode(v).decode('ascii') if v else None for k, v in sec_rows}
    
        keys_to_export = list(EXPORTED_META_KEYS)
    
        ph = ",".join("?" for _ in keys_to_export)
        c.execute(f"SELECT k, v FROM meta WHERE k IN ({ph})", keys_to_export)
        meta_rows = c.fetchall()
    
        c.execute("SELECT code_hash FROM recovery_codes")
        recovery_rows = c.fetchall()
        recovery_list = [r[0] for r in recovery_rows]
        data['recovery_codes'] = recovery_list
    
        def safely_encode(val):
            if val is None: return None
            if isinstance(val, str):
                return base64.b64encode(val.encode('utf-8')).decode('ascii')
            if isinstance(val, int):
                return base64.b64encode(str(val).encode('utf-8')).decode('ascii')
            return base64.b64encode(val).decode('ascii')

        opened_rows = []
        for k, v in meta_rows:
            if k in ENCRYPTED_META_KEYS:
                v = _open_meta(v)
                if v is None:
                    continue                  # sealed and no key available: leave it out rather than export garbage
            opened_rows.append((k, v))
        data['meta_table'] = {k: safely_encode(v) for k, v in opened_rows}    # Light/dark theme lives in a small JSON file next to the DB
        try:
            theme_path = os.path.join(APP_DIR, "theme.json")
            if os.path.exists(theme_path):
                with open(theme_path) as fh:
                    data['theme'] = json.load(fh)
        except Exception:
            pass

        # View preferences (sort order, ...) live in a JSON file next to the DB
        try:
            prefs_path = os.path.join(APP_DIR, "user_data.json")
            if os.path.exists(prefs_path):
                with open(prefs_path) as fh:
                    data['prefs'] = json.load(fh)
        except Exception:
            pass

        # Password history — entry ids are remapped when the backup is applied
        c.execute("SELECT entry_id, password_enc, changed_at FROM password_history")
        data['password_history'] = [
            {'entry_id': e, 'password_enc': base64.b64encode(p).decode('ascii'), 'changed_at': t}
            for e, p, t in c.fetchall()
        ]

        # Decoy (dummy) vault
        c.execute("SELECT service, data, updated_at, is_deleted, category, is_favorite FROM entries_aux")
        data['fake_entries'] = [
            {'service': s, 'data_b64': base64.b64encode(d).decode('ascii'), 'updated_at': u,
             'is_deleted': int(i or 0), 'category': cat or 'All', 'is_favorite': int(f or 0)}
            for s, d, u, i, cat, f in c.fetchall()
        ]

        # Decoy login passwords
        c.execute("SELECT password_hash, password_enc, created_at, active FROM auth_aux")
        data['decoy_passwords'] = [
            {'password_hash': h, 'password_enc': base64.b64encode(p).decode('ascii'),
             'created_at': ca, 'active': int(a or 0)}
            for h, p, ca, a in c.fetchall()
        ]

        # Security audit trail + login history
        c.execute("SELECT timestamp, event_type, description, device_hash, ip_address FROM audit_log")
        data['audit_log'] = [
            {'timestamp': t, 'event_type': e, 'description': d, 'device_hash': dh, 'ip_address': ip}
            for t, e, d, dh, ip in c.fetchall()
        ]
        c.execute("SELECT user_id, event_type, timestamp, ip_address, device_info, location, is_new_device FROM login_events")
        data['login_events'] = [
            {'user_id': u, 'event_type': e, 'timestamp': t, 'ip_address': ip,
             'device_info': di, 'location': lo, 'is_new_device': int(n or 0)}
            for u, e, t, ip, di, lo, n in c.fetchall()
        ]

        conn.close()
        return data
    finally:
        conn.close()


def restore_security_import(data, entry_id_map=None, conn=None, commit=True,
                            strict=False, restore_files=True):
    """
    Restore security settings from backup (b64 encoded).
    `entry_id_map` maps backup entry ids -> ids created by this restore/import,
    so password history can be re-attached to the right rows.
    """
    if not data:
        return

    owns_connection = conn is None
    if owns_connection:
        conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    
    sec_data = data.get('security_table', {})
    for k, v_b64 in sec_data.items():
        if k not in ALLOWED_SECURITY_KEYS:
            if strict:
                raise ValueError("Backup contains an unsupported security record")
            continue
        if v_b64:
            try:
                blob = base64.b64decode(v_b64, validate=True)
                c.execute("INSERT OR REPLACE INTO security (k, v) VALUES (?, ?)", (k, blob))
            except Exception:
                if strict:
                    raise
        
    meta_data = data.get('meta_table', {})

    for k, v_b64 in meta_data.items():
        if k not in EXPORTED_META_KEYS:
            if strict:
                raise ValueError("Backup contains an unsupported setting")
            continue
        if v_b64:
            try:
                blob = base64.b64decode(v_b64, validate=True)
                
                try:
                    val_str = blob.decode('utf-8')
                    if k in ENCRYPTED_META_KEYS:
                        val_str = _seal_meta(val_str)
                    c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", (k, val_str))
                except UnicodeDecodeError:
                    c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", (k, blob))

            except Exception:
                if strict:
                    raise
    
    recovery_list = data.get('recovery_codes', [])
    if recovery_list is not None:
        c.execute("DELETE FROM recovery_codes")
        for code_hash in recovery_list:
             c.execute("INSERT INTO recovery_codes (code_hash) VALUES (?)", (code_hash,))
        
    # Theme preference (small JSON file next to the DB)
    theme = data.get('theme')
    if restore_files and isinstance(theme, dict) and theme.get('theme'):
        try:
            with open(os.path.join(APP_DIR, "theme.json"), "w") as fh:
                json.dump(theme, fh)
        except Exception:
            if strict:
                raise

    # Password history -> attach to the row ids created by this restore/import
    for h in (data.get('password_history') or []):
        new_id = (entry_id_map or {}).get(h.get('entry_id'))
        if not new_id or not h.get('password_enc'):
            continue
        try:
            c.execute(
                "INSERT INTO password_history (entry_id, password_enc, changed_at) VALUES (?, ?, ?)",
                (new_id, base64.b64decode(h['password_enc'], validate=True), h.get('changed_at'))
            )
        except Exception:
            if strict:
                raise

    # Decoy (dummy) vault
    for fe in (data.get('fake_entries') or []):
        if not fe.get('data_b64'):
            continue
        try:
            c.execute(
                "INSERT INTO entries_aux (service, data, updated_at, is_deleted, category, is_favorite) VALUES (?, ?, ?, ?, ?, ?)",
                ("", base64.b64decode(fe['data_b64'], validate=True), fe.get('updated_at'),
                 int(fe.get('is_deleted') or 0), 'All', 0)
            )
        except Exception:
            if strict:
                raise

    # Decoy login passwords (checked by password_hash -> idempotent)
    for dp in (data.get('decoy_passwords') or []):
        if not dp.get('password_enc'):
            continue
        try:
            c.execute("SELECT 1 FROM auth_aux WHERE password_hash IS ?",
                      (dp.get('password_hash'),))
            if c.fetchone():
                continue
            c.execute(
                "INSERT INTO auth_aux (password_hash, password_enc, created_at, active) VALUES (?, ?, ?, ?)",
                (dp.get('password_hash'), base64.b64decode(dp['password_enc'], validate=True),
                 dp.get('created_at'), int(dp.get('active') or 1))
            )
        except Exception:
            if strict:
                raise

    # Security audit trail (skip rows already stored -> re-imports don't dupe)
    for a in (data.get('audit_log') or []):
        try:
            c.execute("SELECT 1 FROM audit_log WHERE timestamp IS ? AND event_type IS ? AND description IS ?",
                      (a.get('timestamp'), a.get('event_type'), a.get('description')))
            if c.fetchone():
                continue
            c.execute(
                "INSERT INTO audit_log (timestamp, event_type, description, device_hash, ip_address) VALUES (?, ?, ?, ?, ?)",
                (a.get('timestamp'), a.get('event_type'), a.get('description'), None, None)
            )
        except Exception:
            if strict:
                raise

    # Login history (same de-duplication)
    for le in (data.get('login_events') or []):
        try:
            c.execute("SELECT 1 FROM login_events WHERE user_id IS ? AND event_type IS ? AND timestamp IS ?",
                      (le.get('user_id'), le.get('event_type'), le.get('timestamp')))
            if c.fetchone():
                continue
            c.execute(
                "INSERT INTO login_events (user_id, event_type, timestamp, ip_address, device_info, location, is_new_device) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (le.get('user_id'), le.get('event_type'), le.get('timestamp'), None,
                 None, None, int(le.get('is_new_device') or 0))
            )
        except Exception:
            if strict:
                raise

    # View preferences (sort order, ...) — small JSON file next to the DB
    prefs = data.get('prefs')
    if restore_files and isinstance(prefs, dict) and prefs:
        try:
            with open(os.path.join(APP_DIR, "user_data.json"), "w") as fh:
                json.dump(prefs, fh)
        except Exception:
            if strict:
                raise

    if commit:
        conn.commit()
    if owns_connection:
        conn.close()


def restore_security_preferences(data):
    """Restore non-database preferences after the database transaction commits."""
    if not data:
        return
    theme = data.get('theme')
    if isinstance(theme, dict) and theme.get('theme'):
        with open(os.path.join(APP_DIR, "theme.json"), "w", encoding="utf-8") as fh:
            json.dump(theme, fh)
    prefs = data.get('prefs')
    if isinstance(prefs, dict) and prefs:
        with open(os.path.join(APP_DIR, "user_data.json"), "w", encoding="utf-8") as fh:
            json.dump(prefs, fh)

def get_smtp_credentials(fernet=None):
    """
    Get configured SMTP sender credentials.
    Returns (user, password). Password is decrypted if fernet is provided.
    """
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT k, v FROM meta WHERE k IN ('smtp_user', 'smtp_password')")
        rows = dict(c.fetchall())
        conn.close()
    
        user = _open_meta(rows.get('smtp_user'), fernet)
        password_blob = rows.get('smtp_password')
    
        if not user or not password_blob:
            return None, None
        
        if fernet and password_blob:
            try:
                if password_blob.startswith("gAAAA"):
                    password = fernet.decrypt(password_blob.encode()).decode()
                    return user, password
            except Exception:
                pass
            
        return user, password_blob
    finally:
        conn.close()

def set_smtp_credentials(user, password, fernet):
    """
    Save SMTP sender credentials securely (encrypted).
    """
    if not user or not password:
        return

    encrypted_pwd = fernet.encrypt(password.encode()).decode()

    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", ("smtp_user", _seal_meta(user, fernet)))
        c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", ("smtp_password", encrypted_pwd))
        conn.commit()
        conn.close()
    finally:
        conn.close()

