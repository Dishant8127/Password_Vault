import json
import os
import time
from core.config import APP_DIR

PREFS_FILE = os.path.join(APP_DIR, "user_data.json")

def _load_prefs():
    if not os.path.exists(PREFS_FILE):
        return {}
    try:
        with open(PREFS_FILE, 'r') as f:
            return json.load(f)
    except Exception:
        return {}

def _save_prefs(data):
    try:
        with open(PREFS_FILE, 'w') as f:
            json.dump(data, f)
    except Exception:
        pass

def save_last_login():
    """Save current timestamp as last login"""
    data = _load_prefs()
    data['last_login'] = time.time()
    _save_prefs(data)

def get_last_login():
    """Get formatted last login string"""
    data = _load_prefs()
    ts = data.get('last_login')
    if not ts:
        return "First Login"
    
    diff = time.time() - ts
    
    if diff < 60:
        return "Just now"
    elif diff < 3600:
        mins = int(diff / 60)
        return f"{mins} min{'s' if mins!=1 else ''} ago"
    elif diff < 86400:
        hours = int(diff / 3600)
        return f"{hours} hour{'s' if hours!=1 else ''} ago"
    else:
        days = int(diff / 86400)
        return f"{days} day{'s' if days!=1 else ''} ago"


def save_sort_pref(sort_by: str):
    """Save the user's chosen sort order. sort_by: 'recent'|'alpha_asc'|'alpha_desc'"""
    data = _load_prefs()
    data['vault_sort'] = sort_by
    _save_prefs(data)


def get_sort_pref() -> str:
    """Get the saved sort order, defaulting to 'recent'."""
    data = _load_prefs()
    return data.get('vault_sort', 'recent')
