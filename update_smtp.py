import sys
import os
import sqlite3

# Add root
sys.path.append(os.path.abspath(os.path.dirname(__file__)))

from core.database import set_smtp_credentials, DB_FILE

def update_smtp_user():
    print("📧 Updating SMTP User...")
    
    user = "***REMOVED***"
    # Re-using the password provided earlier
    password = "***REMOVED***"
    
    try:
        set_smtp_credentials(user, password)
        print(f"✅ Updated User to: {user}")
    except Exception as e:
        print(f"❌ Failed to save credentials: {e}")

if __name__ == "__main__":
    update_smtp_user()
