import sqlite3
from core.config import DB_FILE

# ---------------- EXPORT / IMPORT SECURITY ----------------

def get_full_security_export():
    """
    Export all security settings (OTP, SMTP, Aletrs) for backup.
    Returns a dict.
    """
    data = {}
    
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    
    # 1. Security Table (OTP Secret)
    c.execute("SELECT k, v FROM security")
    sec_rows = c.fetchall()
    data['security_table'] = {k: v for k, v in sec_rows}
    
    # 2. Meta Table (SMTP, Alerts, Settings)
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
    data['meta_table'] = {k: v for k, v in meta_rows}
    
    conn.close()
    return data


def restore_security_import(data):
    """
    Restore security settings from backup.
    """
    if not data:
        return

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    
    # 1. Restore Security Table
    sec_data = data.get('security_table', {})
    for k, v in sec_data.items():
        c.execute("INSERT OR REPLACE INTO security (k, v) VALUES (?, ?)", (k, v))
        
    # 2. Restore Meta Table
    meta_data = data.get('meta_table', {})
    for k, v in meta_data.items():
        c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", (k, v))
        
    conn.commit()
    conn.close()
