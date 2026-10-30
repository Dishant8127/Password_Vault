import re
"""
Utility helpers for Password_Vault
- Clipboard hardening
- Password generation & strength
- Anti-debug protection
- Time utilities
"""

import sys
import secrets
import string
import threading
import time
import ctypes
from ctypes import wintypes
from datetime import datetime, timezone, timedelta

from core.config import (
    CLIPBOARD_CLEAR_SEC,
    ANTI_DEBUG_ENABLED,
    DEFAULT_PWD_LENGTH,
)

# =========================================================
# 🛑 ANTI-DEBUG PROTECTION
# =========================================================

def anti_debug():
    """
    Exit application if running inside a real debugger.
    Safe for normal IDE execution.
    """
    if not ANTI_DEBUG_ENABLED:
        return

    try:
        if sys.gettrace() is not None:
            sys.exit("Debugger detected. Exiting.")
    except Exception:
        pass


# =========================================================
# 🖼️ APP ICON
# =========================================================
def set_app_icon(window):
    """
    Set application icon from assets/icon.png.
    """
    import os
    import tkinter as tk
    try:
        from PIL import Image, ImageTk
        HAS_PIL = True
    except ImportError:
        HAS_PIL = False
    
    try:
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        icon_path = os.path.join(base_dir, "assets", "icon.png")
        
        if os.path.exists(icon_path):
            if HAS_PIL:
                img = Image.open(icon_path)
                photo = ImageTk.PhotoImage(img)
            else:
                photo = tk.PhotoImage(file=icon_path)
                
            window.iconphoto(True, photo)
            window._icon_reference = photo
        else:
            pass
    except Exception as e:
        pass


# =========================================================
# 📋 CLIPBOARD HARDENING
# =========================================================

try:
    import pyperclip
    PYPERCLIP_AVAILABLE = True
except Exception:
    PYPERCLIP_AVAILABLE = False

_clipboard_lock = threading.Lock()


def windows_secure_copy(text: str) -> bool:
    """
    Copy text to clipboard on Windows with 'CanIncludeInClipboardHistory' = 0
    to prevent it from being saved in Win+V history.
    """
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        
        kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
        kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
        
        kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
        kernel32.GlobalLock.restype = ctypes.c_void_p
        
        kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
        kernel32.GlobalUnlock.restype = wintypes.BOOL
        
        user32.OpenClipboard.argtypes = [wintypes.HWND]
        user32.OpenClipboard.restype = wintypes.BOOL
        
        user32.EmptyClipboard.argtypes = []
        user32.EmptyClipboard.restype = wintypes.BOOL
        
        user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HGLOBAL]
        user32.SetClipboardData.restype = wintypes.HGLOBAL
        
        user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
        user32.RegisterClipboardFormatW.restype = wintypes.UINT
        
        user32.CloseClipboard.argtypes = []
        user32.CloseClipboard.restype = wintypes.BOOL

        CF_UNICODETEXT = 13
        GMEM_MOVEABLE = 0x0002
        GMEM_ZEROINIT = 0x0040
        
        if not user32.OpenClipboard(None):
            return False
            
        try:
            if not user32.EmptyClipboard():
                return False
            
            text_bytes = text.encode('utf-16le') + b'\x00\x00'
            h_text = kernel32.GlobalAlloc(GMEM_MOVEABLE | GMEM_ZEROINIT, len(text_bytes))
            if not h_text:
                return False
                
            p_text = kernel32.GlobalLock(h_text)
            if not p_text:
                return False
                
            ctypes.memmove(p_text, text_bytes, len(text_bytes))
            kernel32.GlobalUnlock(h_text)
            
            if not user32.SetClipboardData(CF_UNICODETEXT, h_text):
                return False
            
            fmt_name = "CanIncludeInClipboardHistory"
            cf_history = user32.RegisterClipboardFormatW(fmt_name)
            
            if cf_history:
                h_hist = kernel32.GlobalAlloc(GMEM_MOVEABLE | GMEM_ZEROINIT, 4)
                if h_hist:
                    p_hist = kernel32.GlobalLock(h_hist)
                    if p_hist:
                        ctypes.memmove(p_hist, (0).to_bytes(4, byteorder='little'), 4)
                        kernel32.GlobalUnlock(h_hist)
                        user32.SetClipboardData(cf_history, h_hist)
                
            return True
            
        finally:
            user32.CloseClipboard()
            
    except Exception as e:
        return False


def copy_and_clear(text: str, timeout: int = CLIPBOARD_CLEAR_SEC) -> bool:
    """
    Copy text to clipboard and auto-clear after timeout.
    Thread-safe.
    """
    success = False
    
    if sys.platform == "win32":
        if windows_secure_copy(text):
            success = True
        elif PYPERCLIP_AVAILABLE:
            try:
                with _clipboard_lock:
                    pyperclip.copy(text)
                success = True
            except Exception:
                pass
    else:
        if PYPERCLIP_AVAILABLE:
             try:
                with _clipboard_lock:
                    pyperclip.copy(text)
                success = True
             except Exception:
                pass
                
    if not success:
        return False

    def clear_later(orig_text: str, t: int):
        try:
            time.sleep(t)
            with _clipboard_lock:
                try:
                    curr = pyperclip.paste()
                    
                    if curr == orig_text or curr.strip() == orig_text.strip():
                        pyperclip.copy("")
                except Exception:
                    pass
        except Exception:
            pass

    threading.Thread(
        target=clear_later,
        args=(text, timeout),
        daemon=True
    ).start()

    return True


# =========================================================
# 🔑 PASSWORD UTILITIES
# =========================================================

def generate_password(length: int = DEFAULT_PWD_LENGTH, use_upper=True, use_digits=True, use_symbols=True) -> str:
    """
    Generate strong random password with configurable complexity.
    """
    chars = string.ascii_lowercase
    if use_upper:
        chars += string.ascii_uppercase
    if use_digits:
        chars += string.digits
    if use_symbols:
        chars += string.punctuation
        
    if not chars:
        chars = string.ascii_lowercase

    while True:
        pwd = "".join(secrets.choice(chars) for _ in range(length))
        
        valid = True
        if use_upper and not any(c.isupper() for c in pwd): valid = False
        if use_digits and not any(c.isdigit() for c in pwd): valid = False
        if use_symbols and not any(not c.isalnum() for c in pwd): valid = False
        
        if valid:
            return pwd


def password_strength_score(pw: str) -> int:
    """
    Return password strength score (0–100).
    """
    if not pw:
        return 0

    score = 0
    if len(pw) >= 8:
        score += 1
    if len(pw) >= 12:
        score += 1
    if any(c.islower() for c in pw):
        score += 1
    if any(c.isupper() for c in pw):
        score += 1
    if any(c.isdigit() for c in pw):
        score += 1
    if any(not c.isalnum() for c in pw):
        score += 1

    return min(100, int((score / 6) * 100))


_COMMON_FRAGMENTS = (
    "password", "passwort", "passw0rd", "qwerty", "qwertz", "azerty", "asdfgh", "zxcvbn",
    "letmein", "welcome", "admin", "iloveyou", "monkey", "dragon", "master", "login",
    "vault", "secret", "changeme", "football", "baseball", "sunshine", "princess",
    "trustno1", "superman", "batman", "shadow", "abc123", "123456", "654321", "111111",
    "000000", "123123", "112233", "654321", "1q2w3e", "pass1234", "india", "krishna",
)
_LEET = str.maketrans({"0": "o", "1": "l", "3": "e", "4": "a", "5": "s", "7": "t",
                       "@": "a", "$": "s", "!": "i"})


def _has_sequential_run(pw: str, run: int = 4) -> bool:
    """True for runs like 1234 / abcd / 4321 / dcba (case-insensitive)."""
    s = pw.lower()
    for i in range(len(s) - run + 1):
        chunk = s[i:i + run]
        diffs = {ord(chunk[j + 1]) - ord(chunk[j]) for j in range(run - 1)}
        if diffs in ({1}, {-1}) and all(ch.isalnum() for ch in chunk):
            return True
    return False


def _is_repeated_pattern(pw: str) -> bool:
    n = len(pw)
    return any(n % size == 0 and pw[:size] * (n // size) == pw for size in range(1, n // 2 + 1))


def estimate_entropy_bits(pw: str) -> float:
    """
    Conservative guessing-entropy estimate (bits). Deliberately pessimistic: known
    words, keyboard walks, sequential runs and repeats are discounted. It is an
    ESTIMATE used only to reject weak choices, not a proof of strength.
    """
    import math
    if not pw:
        return 0.0
    words = re.findall(r"[A-Za-z]{3,}", pw)
    is_phrase = len(words) >= 3 and len(pw) >= 15 and (" " in pw or "-" in pw)
    if is_phrase:
        digits = sum(ch.isdigit() for ch in pw)
        symbols = sum(1 for ch in pw if not ch.isalnum() and ch not in " -")
        return len(words) * 11.0 + digits * 3.3 + symbols * 3.0   # ~11 bits per random common word
    pool = 0
    if any(c.islower() for c in pw): pool += 26
    if any(c.isupper() for c in pw): pool += 26
    if any(c.isdigit() for c in pw): pool += 10
    if any((not c.isalnum()) and ord(c) < 128 for c in pw): pool += 33
    if any(ord(c) >= 128 for c in pw): pool += 100
    per_char = math.log2(max(pool, 2))
    if _is_repeated_pattern(pw):
        return per_char * 2 + 8
    own = own_content_length(pw)
    unique_ratio = len(set(pw)) / len(pw)
    return max(own * per_char * (0.6 + 0.4 * unique_ratio), 0.0)


_KEYBOARD_ROWS = ("qwertyuiop", "asdfghjkl", "zxcvbnm", "1234567890", "qazwsxedcrfv", "1qaz2wsx",
                  "1q2w3e4r5t6y7u8i9o0p", "q1w2e3r4t5y6u7i8o9p0", "zaq12wsxcde34rfv")
_FAMOUS_PHRASES = (
    "correcthorsebatterystaple", "thequickbrownfox", "tobeornottobe", "openthedoor", "opensesame",
    "letmeinletmein", "iloveyou", "ihatemyjob", "trustno1", "monkeybusiness",
)
_RUN = 6    # a run this long (abcdef / 123456 / qwerty) is never "own" content


def _compact(pw: str) -> str:
    return "".join(ch for ch in pw.lower() if ch.isalnum())


def contains_famous_phrase(pw: str) -> bool:
    """Well-known phrases are in every attacker's dictionary, however long they are."""
    compact = _compact(pw)
    return any(phrase in compact for phrase in _FAMOUS_PHRASES)


def _mark_pattern_chars(text: str):
    """Boolean mask of characters that belong to a keyboard run, sequential run or common word."""
    n = len(text)
    covered = [False] * n

    def cover(start, length):
        for i in range(start, min(n, start + length)):
            covered[i] = True

    for variant in {text, text.translate(_LEET)}:
        for frag in _COMMON_FRAGMENTS + _FAMOUS_PHRASES:
            start = variant.find(frag)
            while start != -1:
                cover(start, len(frag))
                start = variant.find(frag, start + 1)
    for i in range(n - _RUN + 1):
        window = text[i:i + _RUN]
        if not window.isalnum():
            continue                       # symbols break a run
        diffs = {ord(window[j + 1]) - ord(window[j]) for j in range(_RUN - 1)}
        if diffs in ({1}, {-1}):
            cover(i, _RUN)
        for row in _KEYBOARD_ROWS:
            if window in row or window in row[::-1]:
                cover(i, _RUN)
    return covered


def own_content_length(pw: str) -> int:
    """Characters left after removing common words, famous phrases, keyboard walks and runs."""
    text = pw.lower()                      # symbols and spaces count as the person's own content
    covered = _mark_pattern_chars(text)
    return sum(1 for flag in covered if not flag)


MIN_PASSWORD_ENTROPY_BITS = 50
MIN_OWN_CONTENT = 12


def is_master_password_acceptable(pw: str) -> bool:
    """
    A master password must be:
      * 12+ characters with 8+ distinct characters and no repeated chunk;
      * not mostly made of common words, famous phrases, keyboard walks or sequential
        runs - this applies to LONG passwords too (alphabet, qwerty row, 'passwordpassword');
      * at least ~50 bits by a pessimistic entropy estimate.
    Short (<20) passwords must also keep the original character-variety score.
    """
    if len(pw) < 12 or len(set(pw)) < 8:
        return False
    if _is_repeated_pattern(pw):
        return False
    if contains_famous_phrase(pw):
        return False
    if own_content_length(pw) < MIN_OWN_CONTENT:
        return False
    if estimate_entropy_bits(pw) < MIN_PASSWORD_ENTROPY_BITS:
        return False
    if len(pw) >= 20:
        return True
    lowered = pw.lower()
    leet = lowered.translate(_LEET)
    if any(frag in lowered or frag in leet for frag in _COMMON_FRAGMENTS):
        return False
    if _has_sequential_run(pw):
        return False
    return password_strength_score(pw) >= 80


# =========================================================
# 🕒 TIME UTILITIES (UTC → IST)
# =========================================================

IST_OFFSET = timedelta(hours=5, minutes=30)


def utc_to_ist_display(utc_str: str) -> str:
    """
    Convert UTC ISO string:
    2025-12-15T17:41:46.888251Z
    → 15-12-2025 11:11:46 PM IST
    """
    try:
        if not utc_str:
            return ""

        if utc_str.endswith("Z"):
            utc_str = utc_str.replace("Z", "")

        utc_dt = datetime.fromisoformat(utc_str).replace(
            tzinfo=timezone.utc
        )
        ist_dt = utc_dt.astimezone(timezone(IST_OFFSET))

        return ist_dt.strftime("%d-%m-%Y %I:%M:%S %p IST")
    except Exception:
        return utc_str


def time_ago(utc_str: str) -> str:
    """
    Convert UTC ISO string to relative time:
    2025-12-15T17:41:46.888251Z → "2d ago", "5m ago", etc.
    """
    try:
        if not utc_str:
            return "Never"
        
        if utc_str.endswith("Z"):
            utc_str = utc_str.replace("Z", "")
        
        utc_dt = datetime.fromisoformat(utc_str).replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        diff = now - utc_dt
        
        if diff.total_seconds() < 60:
            return "Just now"
        elif diff.total_seconds() < 3600:
            minutes = int(diff.total_seconds() / 60)
            return f"{minutes}m ago"
        elif diff.total_seconds() < 86400:
            hours = int(diff.total_seconds() / 3600)
            return f"{hours}h ago"
        elif diff.days < 30:
            days = diff.days
            return f"{days}d ago"
        elif diff.days < 365:
            months = diff.days // 30
            return f"{months}mo ago"
        else:
            years = diff.days // 365
            return f"{years}y ago"
    except Exception:
        return "Unknown"


def mask_login(login: str) -> str:
    """
    Mask login for display:
    dishant@gmail.com → dish***@gmail.com
    dishant → dish***
    """
    if not login:
        return ""
    
    if "@" in login:
        parts = login.split("@")
        if len(parts[0]) > 4:
            masked = parts[0][:4] + "***"
        else:
            masked = parts[0][:2] + "***"
        return f"{masked}@{parts[1]}"
    else:
        if len(login) > 4:
            return login[:4] + "***"
        elif len(login) > 2:
            return login[:2] + "***"
        else:
            return "***"


def get_strength_display(score: int) -> tuple[str, str]:
    """
    Get strength display with emoji and text.
    Returns: (emoji, text) e.g., ("🟢", "Strong")
    """
    if score >= 80:
        return ("🟢", "Strong")
    elif score >= 50:
        return ("🟡", "Medium")
    else:
        return ("🔴", "Weak")


def is_password_old(date_str: str) -> bool:
    """
    Check if a password is older than PASSWORD_AGE_LIMIT_DAYS.
    Handles various ISO formats and timezones safely.
    """
    try:
        from core.config import PASSWORD_AGE_LIMIT_DAYS
        if not date_str or not isinstance(date_str, str):
            return False
            
        if date_str.endswith("Z"):
            date_str = date_str.replace("Z", "+00:00")
            
        dt = datetime.fromisoformat(date_str)
        
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
            
        now = datetime.now(timezone.utc)
        age_days = (now - dt).days
        
        return age_days >= PASSWORD_AGE_LIMIT_DAYS
    except Exception:
        return False


def get_password_age_days(date_str: str) -> int:
    """
    Get password age in days.
    """
    try:
        if not date_str or not isinstance(date_str, str):
            return 0
        if date_str.endswith("Z"):
            date_str = date_str.replace("Z", "+00:00")
        dt = datetime.fromisoformat(date_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        return max(0, (now - dt).days)
    except Exception:
        return 0


def get_duplicate_passwords_map(fernet, fake_mode=False) -> set:
    """
    Get set of all duplicate passwords in the vault.
    """
    from core.database import fetch_all_entries
    from core.crypto import decrypt_entry
    try:
        from core.decoy import safe_decrypt_fake
    except ImportError:
        safe_decrypt_fake = None
        
    rows = fetch_all_entries(fake=fake_mode)
    pwd_counts = {}
    for r in rows:
        eid, svc, blob = r
        try:
            payload = safe_decrypt_fake(fernet, blob) if fake_mode else decrypt_entry(fernet, blob)
            pwd = payload.get("password", "")
            if pwd:
                pwd_counts[pwd] = pwd_counts.get(pwd, 0) + 1
        except Exception:
            pass
    return {pwd for pwd, count in pwd_counts.items() if count > 1}



def secure_delete(path) -> bool:
    """
    Best-effort delete of a file that holds secrets (e.g. an imported CSV): overwrite, flush, remove.
    On SSDs and journaling / cloud-synced folders old copies can survive, so this is not a guarantee.
    """
    import os as _os
    try:
        size = _os.path.getsize(path)
        with open(path, "r+b") as fh:
            fh.write(b"\x00" * size)
            fh.flush()
            _os.fsync(fh.fileno())
    except OSError:
        pass
    try:
        _os.remove(path)
        return True
    except OSError:
        return False
