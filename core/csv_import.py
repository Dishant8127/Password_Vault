"""
CSV Import — Chrome, Firefox, Bitwarden
Parses exported CSVs and inserts entries into the vault DB.
"""
import csv
import io
from datetime import datetime, timezone

from core.database import DB_FILE, add_entry_db
import sqlite3


# ── Column Signatures ───────────────────────────────────────────────────────

_CHROME_COLS   = {"name", "url", "username", "password"}
_FIREFOX_COLS  = {"url", "username", "password"}
_BITWARDEN_COLS = {"name", "login_username", "login_password"}


def detect_format(path: str) -> str:
    """Read the CSV header and return 'chrome', 'firefox', 'bitwarden', or 'unknown'."""
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.reader(f)
            headers = {h.strip().lower() for h in next(reader, [])}
        if _BITWARDEN_COLS <= headers:
            return "bitwarden"
        if _CHROME_COLS <= headers:
            return "chrome"
        if _FIREFOX_COLS <= headers:
            return "firefox"
    except Exception:
        pass
    return "unknown"


# ── Parsers ─────────────────────────────────────────────────────────────────

def _now_iso():
    return datetime.now(timezone.utc).isoformat()


def parse_chrome_csv(path: str) -> list:
    entries = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            row = {k.strip().lower(): v for k, v in row.items()}
            service  = row.get("name", "").strip()
            url      = row.get("url", "").strip()
            login    = row.get("username", "").strip()
            password = row.get("password", "").strip()
            if not service and url:
                # Derive service name from domain
                from urllib.parse import urlparse
                host = urlparse(url).hostname or url
                service = host.replace("www.", "")
            if not service or not password:
                continue
            entries.append({
                "service": service,
                "login": login,
                "password": password,
                "url": url,
                "category": "Personal",
                "notes": "",
                "tags": [],
                "favorite": False,
                "created_at": _now_iso(),
                "updated_at": _now_iso(),
            })
    return entries


def parse_firefox_csv(path: str) -> list:
    entries = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            row = {k.strip().lower(): v for k, v in row.items()}
            url      = row.get("url", "").strip()
            login    = row.get("username", "").strip()
            password = row.get("password", "").strip()
            if not password:
                continue
            # Derive service name from URL
            service = url
            try:
                from urllib.parse import urlparse
                host = urlparse(url).hostname or url
                service = host.replace("www.", "")
            except Exception:
                pass
            if not service:
                service = "Imported"
            entries.append({
                "service": service,
                "login": login,
                "password": password,
                "url": url,
                "category": "Personal",
                "notes": "",
                "tags": [],
                "favorite": False,
                "created_at": _now_iso(),
                "updated_at": _now_iso(),
            })
    return entries


def parse_bitwarden_csv(path: str) -> list:
    entries = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            row = {k.strip().lower(): v for k, v in row.items()}
            # Only import login items
            if row.get("type", "login").strip().lower() not in ("login", ""):
                continue
            service  = row.get("name", "").strip()
            login    = row.get("login_username", "").strip()
            password = row.get("login_password", "").strip()
            url      = row.get("login_uri", "").strip()
            notes    = row.get("notes", "").strip()
            folder   = row.get("folder", "").strip()
            if not service or not password:
                continue
            # Map folder → category
            category = folder if folder else "Personal"
            entries.append({
                "service": service,
                "login": login,
                "password": password,
                "url": url,
                "category": category,
                "notes": notes,
                "tags": [],
                "favorite": row.get("favorite", "0").strip() == "1",
                "created_at": _now_iso(),
                "updated_at": _now_iso(),
            })
    return entries


# ── Public API ───────────────────────────────────────────────────────────────

def import_csv(fernet, path: str, fake: bool = False) -> tuple:
    """
    Detect format, parse, encrypt and insert entries.
    Returns (count_imported, format_name).
    Raises ValueError for unknown format.
    """
    fmt = detect_format(path)
    if fmt == "chrome":
        entries = parse_chrome_csv(path)
    elif fmt == "firefox":
        entries = parse_firefox_csv(path)
    elif fmt == "bitwarden":
        entries = parse_bitwarden_csv(path)
    else:
        raise ValueError(
            "Unrecognised CSV format.\n"
            "Supported: Chrome, Firefox, Bitwarden exports."
        )

    count = 0
    for entry in entries:
        try:
            add_entry_db(fernet, entry, fake=fake)
            count += 1
        except Exception:
            continue

    return count, fmt
