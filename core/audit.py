import sqlite3
import platform
import socket
import os
import hashlib
import uuid
from datetime import datetime
from core.database import DB_FILE, get_notification_setting
from core.config import APP_DIR
from core.mailer import send_security_alert # 📧 Mailer Integration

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
        except:
            pass
    
    # Generate new
    new_secret = str(uuid.uuid4())
    try:
        with open(secret_file, "w") as f:
            f.write(new_secret)
        # Hide file on Windows
        if platform.system().lower() == "windows":
            import subprocess
            subprocess.run(['attrib', '+h', secret_file], capture_output=True)
    except:
        pass
        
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
    except:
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
    except:
        return "127.0.0.1"

def log_login_event(event_type="LOGIN", fernet=None, failed_callback=None):
    """
    Record a login event in the local DB.
    Checks and updates 'trusted_devices'.
    """
    try:
        user_id = "local_admin"
        timestamp = datetime.utcnow().isoformat() + "Z"
        ip = get_local_ip()
        device = get_device_info()
        location = "Local Device"

        # Unique Device ID logic
        d_hash = get_device_hash(device)
        is_new = 0

        with sqlite3.connect(DB_FILE) as conn:
            c = conn.cursor()

            # Check if trusted
            c.execute("SELECT 1 FROM trusted_devices WHERE device_hash = ?", (d_hash,))
            if not c.fetchone():
                is_new = 1
                # Auto-trust on first successful login
                c.execute("""
                    INSERT INTO trusted_devices (device_hash, device_name, first_seen, last_seen)
                    VALUES (?, ?, ?, ?)
                """, (d_hash, device, timestamp, timestamp))
            else:
                # Update last seen
                c.execute("UPDATE trusted_devices SET last_seen = ? WHERE device_hash = ?", (timestamp, d_hash))

            # Log event
            c.execute("""
                INSERT INTO login_events 
                (user_id, event_type, timestamp, ip_address, device_info, location, is_new_device)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (user_id, event_type, timestamp, ip, device, location, is_new))
            
            conn.commit()

        # 📧 Trigger Email Alert (Threaded)
        should_send = False
        is_enabled = get_notification_setting("email_notifications_enabled", default=True)

        if is_new == 1:
            should_send = True # Always alert on new device
        elif is_enabled and event_type == "LOGIN":
            should_send = True

        if should_send:
            # print(f"DEBUG: Triggering email alert. Passing fernet? {fernet is not None}")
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
    Log security event to audit_log table.
    """
    try:
        with sqlite3.connect(DB_FILE) as conn:
            cursor = conn.cursor()
            device_info = f"{platform.node()} ({platform.system()} {platform.release()})"
            device_hash = get_device_hash(device_info)
            
            cursor.execute("""
                INSERT INTO audit_log (event_type, description, device_hash, ip_address)
                VALUES (?, ?, ?, ?)
            """, (event_type, description, device_hash, "127.0.0.1"))
            conn.commit()
    except Exception as e:
        print(f"Audit Log Error: {e}")
