import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
import threading
import logging

from core.database import get_alert_email, get_smtp_credentials

# Placeholder config - defaults
SMTP_CONFIG = {
    "enabled": False, 
    "host": "smtp.gmail.com",
    "port": 587,
    "user": "",
    "password": "", 
    "to_email": "" # Fallback
}

def is_email_configured():
    # Check DB for Sender AND Recipient
    db_email = get_alert_email()
    smtp_user, smtp_pass = get_smtp_credentials()
    
    has_sender = bool(smtp_user and smtp_pass)
    has_recipient = bool(db_email or SMTP_CONFIG["to_email"])
    
    # Enable if we have credentials
    if has_sender:
        return True
        
    return SMTP_CONFIG["enabled"] and has_recipient

def _send_async(subject, body, is_html=False, target_email=None, fernet=None, failed_callback=None):
    # Fetch credentials (decrypted if fernet provided)
    smtp_user, smtp_pass = get_smtp_credentials(fernet)
    
    # Fallback to hardcoded if not in DB (for dev/testing)
    if not smtp_user:
        smtp_user = SMTP_CONFIG['user']
        smtp_pass = SMTP_CONFIG['password']

    if not smtp_user or not smtp_pass:
        return

    # Determine recipient
    to_addr = target_email or get_alert_email() or SMTP_CONFIG['to_email']
    if not to_addr:
        return

    try:
        msg = MIMEMultipart()
        msg['From'] = f"Password_Vault Security <{smtp_user}>"
        msg['To'] = to_addr
        msg['Subject'] = subject

        if is_html:
            msg.attach(MIMEText(body, 'html'))
        else:
            msg.attach(MIMEText(body, 'plain'))

        server = smtplib.SMTP(SMTP_CONFIG['host'], SMTP_CONFIG['port'])
        server.starttls()
        # Strip spaces from App Password (common issue)
        server.login(smtp_user.strip(), smtp_pass.replace(" ", "").strip())
        server.send_message(msg)
        server.quit()
        # print(f"DEBUG: Email sent - {subject}")
    except Exception as e:
        print(f"❌ Email Failed: {e}")
        if failed_callback:
            # Shorten error for toast
            err_msg = str(e)
            if "535" in err_msg:
                err_msg = "Bad SMTP Credentials (Auth Failed)"
            failed_callback(err_msg)

def send_security_alert(event_type, device_info, ip_address, is_new_device=False, fernet=None, failed_callback=None):
    """
    Send security alert email.
    Spawns a thread to avoid blocking the UI/Login.
    """
    if not is_email_configured():
        # print("DEBUG: Email not configured, skipping.")
        return

    timestamp = datetime.now().strftime("%d %b %Y, %I:%M %p")
    
    # Subject Logic
    if is_new_device:
        subject = f"🚨 New Login from {device_info.split(' ')[0]}"
    elif event_type == "LOGOUT":
        subject = "Session Ended: Password_Vault"
    else:
        subject = f"Login Detected: {device_info.split(' ')[0]}"

    # Body Logic (HTML)
    color = "#EF4444" if is_new_device else "#3B82F6" # Red for new, Blue for known
    headline = "New Login Detected" if event_type == "LOGIN" else "Logout Detected"
    
    if is_new_device:
        headline = "🚨 New Device Login Detected"

    html_body = f"""
    <html>
      <body style="font-family: Arial, sans-serif; color: #333;">
        <div style="max-width: 500px; margin: 0 auto; border: 1px solid #e5e7eb; border-radius: 8px; overflow: hidden;">
            <div style="background-color: {color}; padding: 16px; color: white;">
                <h2 style="margin: 0;">{headline}</h2>
            </div>
            <div style="padding: 20px;">
                <p>Hello,</p>
                <p>A <strong>{event_type}</strong> event was detected on your Password_Vault account.</p>
                
                <table style="width: 100%; border-collapse: collapse; margin-top: 10px;">
                    <tr>
                        <td style="padding: 8px 0; color: #666;">DEVICE</td>
                        <td style="padding: 8px 0; font_weight: bold;">{device_info}</td>
                    </tr>
                    <tr>
                        <td style="padding: 8px 0; color: #666;">LOCATION</td>
                        <td style="padding: 8px 0; font_weight: bold;">Local Device (IP: {ip_address})</td>
                    </tr>
                    <tr>
                        <td style="padding: 8px 0; color: #666;">TIME</td>
                        <td style="padding: 8px 0; font_weight: bold;">{timestamp}</td>
                    </tr>
                </table>

                {"<p style='color: #DC2626; font-weight: bold; margin-top: 20px;'>⚠ If this wasn't you, please secure your account immediately.</p>" if is_new_device else ""}
            </div>
            <div style="background-color: #f9fafb; padding: 12px; text-align: center; font-size: 12px; color: #9ca3af;">
                Password_Vault Security System
            </div>
        </div>
      </body>
    </html>
    """
    
    # Run in thread
    t = threading.Thread(target=_send_async, args=(subject, html_body, True, None, fernet, failed_callback))
    t.daemon = True # Don't block app exit
    t.start()

def send_verification_email(target_email, code, fernet=None):
    """
    Send verification OTP to a new email address.
    """
    if not is_email_configured():
        print("Mocker: Email sending disabled. Code would be:", code)
        return

    subject = "Verify your Email - Password_Vault"
    
    html_body = f"""
    <html>
      <body style="font-family: Arial, sans-serif; color: #333;">
        <div style="max-width: 400px; margin: 0 auto; border: 1px solid #e5e7eb; border-radius: 8px; overflow: hidden;">
            <div style="background-color: #3B82F6; padding: 16px; color: white;">
                <h2 style="margin: 0;">Verify Email</h2>
            </div>
            <div style="padding: 20px;">
                <p>Hello,</p>
                <p>Please use the detailed code below to verify your email address for Password_Vault security alerts.</p>
                
                <div style="background-color: #f3f4f6; padding: 15px; text-align: center; font-size: 24px; letter-spacing: 5px; font-weight: bold; margin: 20px 0;">
                    {code}
                </div>
                
                <p style="color: #666; font-size: 12px;">If you didn't request this, please ignore this email.</p>
            </div>
        </div>
      </body>
    </html>
    """
    
    t = threading.Thread(target=_send_async, args=(subject, html_body, True, target_email, fernet))
    t.daemon = True
    t.start()
