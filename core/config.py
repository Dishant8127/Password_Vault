"""
Central configuration for Password_Vault
Security-focused, multi-laptop safe, OneDrive-aware
"""

import os
import platform
from pathlib import Path

# =========================================================
# 🔐 SECURITY CONSTANTS
# =========================================================

# ---- Application ----
APP_VERSION = "2.0.0"

# High-security deployments: refuse to write backups into a cloud-synced folder (OneDrive)
# unless the vault is protected by a Secret Key. Off by default so nothing silently stops working.
REQUIRE_SECRET_KEY_FOR_CLOUD_BACKUP = False

# ---- Cryptography ----
KDF_ITERATIONS = 600_000
LEGACY_KDF_ITERATIONS = 200_000
MIN_KDF_ITERATIONS = 100_000
MAX_KDF_ITERATIONS = 2_000_000
# ---- Memory-hard KDF (Argon2id) -- default for every NEW or UPGRADED vault ----
# 64 MiB x 3 passes x 4 lanes: roughly 0.2-0.5 s per unlock on a laptop, but an
# attacker holding a stolen vault.db pays that memory cost for EVERY guess, which
# removes the cheap GPU/ASIC speed-up that PBKDF2 allows.
ARGON2_MEMORY_KIB = 65_536
ARGON2_ITERATIONS = 3
ARGON2_LANES = 4
ARGON2_MIN_MEMORY_KIB = 19_456       # OWASP minimum; lower values are refused
ARGON2_MAX_MEMORY_KIB = 1_048_576    # 1 GiB cap so a tampered header cannot exhaust RAM
ARGON2_MAX_ITERATIONS = 10
ARGON2_MAX_LANES = 16
SALT_KEY = "kdf_salt"             

# ---- Password / Clipboard ----
DEFAULT_PWD_LENGTH = 16
CLIPBOARD_CLEAR_SEC = 15          
PASSWORD_AGE_LIMIT_DAYS = 90     

# ---- Auto-lock ----
IDLE_LOCK_MINUTES = 5             

# ---- Brute-force protection ----
MAX_WRONG_ATTEMPTS = 3            
LOGIN_LOCKOUT_SECONDS = 60
MAX_LOGIN_LOCKOUT_SECONDS = 3600   # escalation cap (1 hour)
MAX_OTP_ATTEMPTS = 3
OTP_LOCKOUT_SECONDS = 300

# ---- Decoy vault ----

# ---- Backup retention ----
BACKUP_KEEP = 14                  

# ---- Anti-debug ----
ANTI_DEBUG_ENABLED = True         


# =========================================================
# 📁 PATH DETECTION
# =========================================================

def detect_onedrive_path():
    """
    Detect OneDrive folder reliably across Windows setups.
    Uses Registry lookup (most reliable) followed by Env vars and candidates.
    """
    if platform.system().lower() == "windows":
        try:
            import winreg
            # 1. Check Personal OneDrive
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\OneDrive") as key:
                    path, _ = winreg.QueryValueEx(key, "UserFolder")
                    if path and os.path.isdir(path):
                        return os.path.normpath(path)
            except Exception: pass

            # 2. Check Business OneDrive
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\OneDrive\Accounts\Business1") as key:
                    path, _ = winreg.QueryValueEx(key, "UserFolder")
                    if path and os.path.isdir(path):
                        return os.path.normpath(path)
            except Exception: pass
        except Exception:
            pass

    # Fallback to Env Vars
    env_names = [
        "OneDrive",
        "ONEDRIVE",
        "OneDriveCommercial",
        "OneDriveConsumer"
    ]

    for e in env_names:
        val = os.environ.get(e)
        if val and os.path.isdir(val):
            return os.path.normpath(val)

    # Fallback to Path Guessing
    home = Path.home()
    user = os.environ.get("USERNAME") or os.environ.get("USER") or ""

    candidates = [
        home / "OneDrive",
        home / "OneDrive - Personal",
        home / "OneDrive - Personal",
        home / f"OneDrive - {user}",
        home / f"OneDrive - {user.title()}",
    ]

    for c in candidates:
        try:
            if c.exists() and c.is_dir():
                return str(c)
        except Exception:
            pass

    return None


# =========================================================
# ☁️ BACKUP DIRECTORY (OneDrive preferred)
# =========================================================

CLOUD_FOLDER_MARKERS = (
    "onedrive", "dropbox", "google drive", "googledrive", "icloud", "box sync", "box ", "pcloud",
    "mega", "sync.com", "nextcloud", "tresorit", "owncloud",
)


def is_cloud_synced_path(path) -> bool:
    """True when any folder in `path` belongs to a well-known cloud-sync client (not just OneDrive)."""
    import re
    parts = [p.lower() for p in re.split(r"[\\/]+", str(path)) if p]      # works for Windows and POSIX paths
    return any(part.startswith(marker) for part in parts for marker in CLOUD_FOLDER_MARKERS)


def adopt_legacy_dir(new, old, marker_suffixes=()):
    """
    The data/backup folders were renamed (password_vault -> simple_vault,
    Password_vault_backups -> simple_vault_backups). Move existing user data across so an
    existing vault and its backups are neither lost nor left behind as stale copies.
    Returns the directory the application must use. Never raises: if the move fails the
    legacy folder keeps being used.
    """
    import shutil
    new, old = Path(new), Path(old)

    def has_data(folder):
        try:
            return folder.is_dir() and any(
                p.is_file() and (not marker_suffixes or p.name.endswith(tuple(marker_suffixes)))
                for p in folder.iterdir())
        except OSError:
            return False

    try:
        if not old.is_dir() or not has_data(old):
            return new
        if not new.exists():
            os.replace(old, new)                      # same parent folder: an atomic rename
            return new
        for item in old.iterdir():                    # both exist: bring across what is missing
            target = new / item.name
            if not target.exists():
                shutil.move(str(item), str(target))
        return new
    except Exception:
        return old if old.is_dir() else new


_ONE_DRIVE = detect_onedrive_path()
_BACKUP_PARENT = _ONE_DRIVE if _ONE_DRIVE else str(Path.home())
BACKUP_DIR = str(adopt_legacy_dir(
    Path(_BACKUP_PARENT) / "simple_vault_backups",
    Path(_BACKUP_PARENT) / "Password_vault_backups",
    marker_suffixes=(".vault", ".sha256"),
))

os.makedirs(BACKUP_DIR, exist_ok=True)


# =========================================================
# 🗄️ APPLICATION DATA DIRECTORY
# =========================================================

def get_app_dir():
    """
    Return OS-appropriate secure application directory.
    """
    home = Path.home()

    if platform.system().lower() == "windows":
        base = Path(os.getenv("APPDATA", home))
    elif platform.system().lower() == "darwin":
        base = home / "Library" / "Application Support"
    else:
        base = home / ".local" / "share"

    d = adopt_legacy_dir(base / "simple_vault", base / "password_vault",
                         marker_suffixes=("vault.db",))
    d.mkdir(parents=True, exist_ok=True)
    return d


APP_DIR = get_app_dir()
DB_FILE = str(APP_DIR / "vault.db")


# =========================================================
# 🔍 DEBUG / INFO (SAFE, NON-SENSITIVE)
# =========================================================

def debug_summary():
    """
    Return non-sensitive config info (for logs / diagnostics).
    """
    return {
        "platform": platform.system(),
        "app_dir": str(APP_DIR),
        "backup_dir": BACKUP_DIR,
        "onedrive_detected": bool(_ONE_DRIVE),
        "anti_debug": ANTI_DEBUG_ENABLED,
        "idle_lock_minutes": IDLE_LOCK_MINUTES,
        "max_wrong_attempts": MAX_WRONG_ATTEMPTS,
    }
