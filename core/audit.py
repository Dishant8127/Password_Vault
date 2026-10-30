from core.timeutil import utc_now_iso
import logging
import sqlite3
import platform
import socket
import os
import hashlib
import uuid
from datetime import datetime
from core.database import DB_FILE, get_notification_setting
from core.config import APP_DIR
from core.mailer import send_security_alert 

def get_or_create_device_secret():
    """
    Get persistent random salt for this device installation.
    Stored in APP_DIR/device.secret (NOT synced).
    """
    secret_file = os.path.join(str(APP_DIR), "device.secret")
    if os.path.exists(secret_file):
        try:
            with open(secret_file, "r") as f:
                return f.read().strip()
        except OSError:
            pass
    
    new_secret = str(uuid.uuid4())
    try:
        with open(secret_file, "w") as f:
            f.write(new_secret)
        if platform.system().lower() == "windows":
            import subprocess
            subprocess.run(['attrib', '+h', secret_file], capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError:
        # Could not persist. A random value would change on every call and trigger a "new device"
        # alert at every sign-in, so fall back to a value that is stable for this machine.
        logging.getLogger("Password_Vault").warning("device.secret could not be written; using a machine-stable fallback")
        return hashlib.sha256(f"{platform.node()}|{uuid.getnode()}".encode()).hexdigest()

    return new_secret

def get_device_hash(device_info_str):
    """
    Hash = sha256(device_info + random_salt)
    """
    salt = get_or_create_device_secret()
    raw = f"{device_info_str}|{salt}"
    return hashlib.sha256(raw.encode()).hexdigest()

def get_device_info():
    """
    Gather local device info to simulate "User-Agent" tracking.
    """
    try:
        uname = platform.uname()
        # e.g. "Windows 11 (AMD64) - DISHANTPC"
        return f"{uname.system} {uname.release} ({uname.machine}) - {uname.node}"
    except Exception:
        return "Unknown Device"

def get_local_ip():
    """
    Get local IP address.
    """
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.1) # ⚡ Fail fast if no network
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"

def log_login_event(event_type="LOGIN", fernet=None, failed_callback=None):
    """
    Record a login event in the local DB.
    Checks and updates 'trusted_devices'.
    """
    try:
        user_id = "local_admin"
        timestamp = utc_now_iso()
        ip = get_local_ip()
        device = get_device_info()
        location = "Local Device"

        is_new = 0

        with sqlite3.connect(DB_FILE) as conn:
            c = conn.cursor()

            c.execute("""
                INSERT INTO login_events 
                (user_id, event_type, timestamp, ip_address, device_info, location, is_new_device)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (user_id, event_type, timestamp, None, None, None, is_new))
            
            conn.commit()

        should_send = False
        is_enabled = get_notification_setting("email_notifications_enabled", default=True)

        if is_new == 1:
            should_send = True 
        elif is_enabled and event_type == "LOGIN":
            should_send = True

        if should_send:
            send_security_alert(
                event_type=event_type,
                device_info=device,
                ip_address=ip,
                is_new_device=(is_new == 1),
                fernet=fernet,
                failed_callback=failed_callback
            )
    except Exception as e:
        print(f"Error logging access: {e}")

def log_event(event_type, description, user="System"):
    """
    Log security event to audit_log table. (Thread-safe)
    """
    import threading
    def _log_worker():
        try:
            with sqlite3.connect(DB_FILE) as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT INTO audit_log (event_type, description, device_hash, ip_address)
                    VALUES (?, ?, ?, ?)
                """, (event_type, description, None, None))
                conn.commit()
        except Exception as e:
            print(f"Audit Log Error: {e}")

    threading.Thread(target=_log_worker, daemon=True).start()

