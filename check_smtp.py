import sys
import os
import sqlite3
import smtplib

# Add root
sys.path.append(os.path.abspath(os.path.dirname(__file__)))

from core.database import get_smtp_credentials

def check_smtp():
    print("🔍 Checking Stored SMTP Credentials...")
    
    user, password = get_smtp_credentials()
    
    if not user or not password:
        print("❌ No credentials found in DB.")
        return

    print(f"User: {repr(user)}")
    # Mask password but show length and spaces
    masked_pass = password[0] + "*" * (len(password)-2) + password[-1] if len(password) > 2 else "***"
    print(f"Password (Raw): {repr(password)}")
    print(f"Password (Stripped): {repr(password.replace(' ', ''))}")
    
    print("\n🚀 Attempting Direct SMTP Login...")
    try:
        server = smtplib.SMTP("smtp.gmail.com", 587)
        server.starttls()
        # Test 1: Raw
        # server.login(user, password) 
        
        # Test 2: Stripped (Logic used in App)
        final_pass = password.replace(" ", "").strip()
        server.login(user.strip(), final_pass)
        
        print("✅ SMTP Login SUCCESSFUL!")
        server.quit()
    except Exception as e:
        print(f"❌ SMTP Login FAILED: {e}")

if __name__ == "__main__":
    check_smtp()
