# core/config.py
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

# ---- Cryptography ----
KDF_ITERATIONS = 200_000          # PBKDF2 iterations
SALT_KEY = "kdf_salt"             # meta table key (DO NOT CHANGE)

# ---- Password / Clipboard ----
DEFAULT_PWD_LENGTH = 16
CLIPBOARD_CLEAR_SEC = 15          # seconds
PASSWORD_AGE_LIMIT_DAYS = 90     # days before recommendation to change

# ---- Auto-lock ----
IDLE_LOCK_MINUTES = 5             # default fallback (override in Security Health)

# ---- Brute-force protection ----
MAX_WRONG_ATTEMPTS = 3            # app exits after this

# ---- Decoy & panic vault ----

PANIC_PASSWORD = "SAFEEXIT!!"               # emergency wipe password

# ---- Backup retention ----
BACKUP_KEEP = 14                  # encrypted backups to keep

# ---- Anti-debug ----
ANTI_DEBUG_ENABLED = False         # enforced in utils.py


# =========================================================
# 📁 PATH DETECTION
# =========================================================

def detect_onedrive_path():
    """
    Detect OneDrive folder reliably across Windows setups.
    Returns path string or None.
    """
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

    home = Path.home()
    user = os.environ.get("USERNAME") or os.environ.get("USER") or ""

    candidates = [
        home / "OneDrive",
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

    if platform.system().lower() == "windows":
        userprofile = os.environ.get("USERPROFILE")
        if userprofile:
            p = Path(userprofile) / "OneDrive"
            if p.exists() and p.is_dir():
                return str(p)

    return None


# =========================================================
# ☁️ BACKUP DIRECTORY (OneDrive preferred)
# =========================================================

_ONE_DRIVE = detect_onedrive_path()

if _ONE_DRIVE:
    BACKUP_DIR = os.path.join(_ONE_DRIVE, "Password_vault_backups")
else:
    BACKUP_DIR = os.path.join(str(Path.home()), "Password_vault_backups")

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

    d = base / "password_vault"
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