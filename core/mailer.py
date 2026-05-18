import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.image import MIMEImage
from datetime import datetime
import threading
import logging
import os
import base64
import io

from core.database import get_alert_email, get_smtp_credentials, get_user_name
from core.app_context import get_resource_path


# ── Cached logo (loaded once at first email send) ─────────────────────────────
_LOGO_BYTES_CACHE = None
_LOGO_LOADED = False

def _get_logo_bytes() -> bytes:
    """Return PNG bytes of app logo (80×80). Falls back to empty bytes."""
    global _LOGO_BYTES_CACHE, _LOGO_LOADED
    if _LOGO_LOADED:
        return _LOGO_BYTES_CACHE
    try:
        from PIL import Image
        logo_path = get_resource_path("assets/app_icon_sharp.png")
        if not os.path.exists(logo_path):
            logo_path = get_resource_path("assets/app_icon.ico")
        img = Image.open(logo_path).convert("RGBA").resize((80, 80), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        _LOGO_BYTES_CACHE = buf.getvalue()
    except Exception:
        _LOGO_BYTES_CACHE = b""
    _LOGO_LOADED = True
    return _LOGO_BYTES_CACHE


def _logo_img_html() -> str:
    """Return an <img> tag with the logo embedded via CID, or empty string if unavailable."""
    data = _get_logo_bytes()
    if data:
        return '<img src="cid:app_logo" width="80" height="80" alt="Password Vault" style="display:block; margin: 0 auto 12px auto; border-radius: 12px;">'
    return '<div style="font-size: 50px; margin-bottom: 15px;">&#128737;</div>'


SMTP_CONFIG = {
    "enabled": False, 
    "host": "smtp.gmail.com",
    "port": 587,
    "user": "",
    "password": "", 
    "to_email": "" 
}

def is_email_configured(fernet=None):
    db_email = get_alert_email()
    smtp_user, smtp_pass = get_smtp_credentials(fernet)
    
    has_sender = bool(smtp_user and smtp_pass)
    has_recipient = bool(db_email or SMTP_CONFIG["to_email"])
    
    if has_sender:
        return True
        
    return SMTP_CONFIG["enabled"] and has_recipient

def _send_async(subject, body, is_html=False, target_email=None, fernet=None, failed_callback=None):
    smtp_user, smtp_pass = get_smtp_credentials(fernet)
    
    if not smtp_user:
        smtp_user = SMTP_CONFIG['user']
        smtp_pass = SMTP_CONFIG['password']

    if not smtp_user or not smtp_pass:
        return

    to_addr = target_email or get_alert_email() or SMTP_CONFIG['to_email']
    if not to_addr:
        return

    try:
        import time
        msg = MIMEMultipart()
        msg['From'] = f"Password_Vault Security <{smtp_user}>"
        msg['To'] = to_addr
        msg['Subject'] = subject

        if is_html:
            msg.attach(MIMEText(body, 'html'))
            # Check if we need to attach the inline logo
            if 'cid:app_logo' in body:
                logo_data = _get_logo_bytes()
                if logo_data:
                    img = MIMEImage(logo_data)
                    img.add_header('Content-ID', '<app_logo>')
                    img.add_header('Content-Disposition', 'inline')
                    msg.attach(img)
        else:
            msg.attach(MIMEText(body, 'plain'))

        # ── Retry Loop for Stability ──────────────────────────────
        max_retries = 2
        last_err = None
        
        for attempt in range(max_retries):
            try:
                host = "smtp.gmail.com"
                
                # Priority: Try Port 465 (SSL) first as it's usually faster and less blocked
                try:
                    server = smtplib.SMTP_SSL(host, 465, timeout=12)
                except Exception:
                    # Fallback to Port 587 (TLS) if 465 fails
                    server = smtplib.SMTP(host, 587, timeout=12)
                    server.starttls()
                
                # Clean credentials
                u = smtp_user.strip()
                p = smtp_pass.replace(" ", "").strip()
                
                server.login(u, p)
                server.send_message(msg)
                server.quit()
                return # Success!
            except smtplib.SMTPAuthenticationError as e:
                # Auth errors should not be retried to avoid IP bans
                last_err = e
                break
            except Exception as e:
                last_err = e
                if attempt < max_retries - 1:
                    time.sleep(1) # Faster retry
                continue
        
        # If all retries fail, raise the last error
        if last_err:
            raise last_err

    except Exception as e:
        import traceback
        import os
        try:
            with open("email_error.log", "w", encoding="utf-8") as f:
                f.write(f"Email Failed Exception: {type(e)}\n")
                f.write(f"Message: {e}\n")
                f.write(traceback.format_exc())
            print("❌ Email Failed: See email_error.log for details")
        except Exception:
            pass
        
        if failed_callback:
            err_msg = str(e)
            if "535" in err_msg:
                err_msg = "Bad SMTP Credentials (Auth Failed)"
            failed_callback(err_msg)

def send_security_alert(event_type, device_info, ip_address, is_new_device=False, fernet=None, failed_callback=None):
    """
    Send security alert email.
    Spawns a thread to avoid blocking the UI/Login.
    """
    if not is_email_configured(fernet):
        return

    timestamp = datetime.now().strftime("%d %b %Y, %I:%M %p")
    user_name = get_user_name()
    greeting = f"Hi {user_name}," if user_name else "Hi there,"
    
    if is_new_device:
        subject = f"🚨 New Login from {device_info.split(' ')[0]}"
    elif event_type == "LOGOUT":
        subject = "Session Ended: Password_Vault"
    else:
        subject = f"Login Detected: {device_info.split(' ')[0]}"

    color = "#EF4444" if is_new_device else "#3B82F6" 
    headline = "New Login Detected" if event_type == "LOGIN" else "Logout Detected"
    
    if is_new_device:
        headline = "🚨 New Device Login Detected"

    color = "#EF4444" if is_new_device else "#3B82F6" 
    headline = "New Login Detected" if event_type == "LOGIN" else "Session Ended"
    
    if is_new_device:
        headline = "New Device Detected"

    html_body = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
    </head>
    <body style="margin: 0; padding: 0; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background-color: #f3f4f6;">
        <div style="max-width: 600px; margin: 40px auto; background-color: #ffffff; border-radius: 16px; overflow: hidden; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1), 0 2px 4px -1px rgba(0, 0, 0, 0.06);">
            
            <!-- Header with Brand Gradient (Cyan/Blue) -->
            <div style="background: linear-gradient(135deg, #06b6d4 0%, #3b82f6 100%); padding: 40px 0; text-align: center;">
                {_logo_img_html()}
                <h1 style="color: #ffffff; margin: 0; font-size: 26px; font-weight: 700; letter-spacing: 0.5px; text-shadow: 0 1px 2px rgba(0,0,0,0.1);">Password_Vault</h1>
            </div>

            <!-- Content -->
            <div style="padding: 40px 30px;">
                <h2 style="color: #1f2937; margin-top: 0; font-size: 20px; text-align: center;">{headline}</h2>
                <p style="color: #4b5563; font-size: 16px; line-height: 1.5; text-align: center; margin-bottom: 30px;">
                    {greeting}<br><br>
                    We noticed new activity on your Password_Vault account.
                </p>

                <!-- Details Card -->
                <div style="background-color: #f8fafc; border-radius: 12px; padding: 20px; border: 1px solid #e2e8f0;">
                    <table style="width: 100%; border-collapse: separate; border-spacing: 0 12px;">
                        <tr>
                            <td style="width: 40px; vertical-align: middle; font-size: 20px; text-align: center;">💻</td>
                            <td style="vertical-align: middle;">
                                <div style="font-size: 11px; color: #64748b; font-weight: 700; text-transform: uppercase; letter-spacing: 0.5px;">Device</div>
                                <div style="font-size: 15px; color: #0f172a; font-weight: 600;">{device_info}</div>
                            </td>
                        </tr>
                        <tr>
                            <td style="width: 40px; vertical-align: middle; font-size: 20px; text-align: center;">📍</td>
                            <td style="vertical-align: middle;">
                                <div style="font-size: 11px; color: #64748b; font-weight: 700; text-transform: uppercase; letter-spacing: 0.5px;">Location</div>
                                <div style="font-size: 15px; color: #0f172a; font-weight: 600;">Local Device (IP: {ip_address})</div>
                            </td>
                        </tr>
                        <tr>
                            <td style="width: 40px; vertical-align: middle; font-size: 20px; text-align: center;">🕒</td>
                            <td style="vertical-align: middle;">
                                <div style="font-size: 11px; color: #64748b; font-weight: 700; text-transform: uppercase; letter-spacing: 0.5px;">Time</div>
                                <div style="font-size: 15px; color: #0f172a; font-weight: 600;">{timestamp}</div>
                            </td>
                        </tr>
                    </table>
                </div>

                <!-- Security Action Section -->
                <div style="margin-top: 35px; border-top: 1px solid #e5e7eb; padding-top: 30px;">
                    <p style="color: #ef4444; font-weight: 600; font-size: 16px; margin-bottom: 10px;">
                        ⚠ If this wasn't you...
                    </p>
                    <p style="color: #4b5563; font-size: 15px; margin-bottom: 25px;">
                        Someone might have access to your account. Please change your master password immediately.
                    </p>
                    
                    <div style="text-align: center; margin-top: 15px;">
                        <p style="font-size: 14px; color: #DC2626; font-weight: 600;">
                            Go to <b>Settings > Change Master Password</b> in your desktop app.
                        </p>
                    </div>
                </div>
            </div>

            <!-- Footer -->
            <div style="background-color: #f9fafb; padding: 25px; text-align: center; border-top: 1px solid #e5e7eb;">
                <p style="margin: 0 0 10px 0; font-size: 14px; color: #6b7280;">
                    Need help? <a href="mailto:dishantpatel927@gmail.com" style="color: #3b82f6; text-decoration: none; font-weight: 500;">Contact Support</a>
                </p>
                <p style="margin: 0; font-size: 12px; color: #9ca3af;">
                    &copy; {datetime.now().year} Password_Vault Security. All rights reserved.
                </p>
            </div>
        </div>
    </body>
    </html>
    """
    
    t = threading.Thread(target=_send_async, args=(subject, html_body, True, None, fernet, failed_callback))
    t.daemon = True 
    t.start()

def send_verification_email(target_email, code, fernet=None):
    """
    Send verification OTP to a new email address.
    """
    if not is_email_configured(fernet):
        print("Mocker: Email sending disabled. Code would be:", code)
        return

    subject = "Verify your Email - Password_Vault"
    
    html_body = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
    </head>
    <body style="margin: 0; padding: 0; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background-color: #f3f4f6;">
        <div style="max-width: 600px; margin: 40px auto; background-color: #ffffff; border-radius: 16px; overflow: hidden; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);">
            
            <!-- Header with Brand Gradient (Cyan/Blue) -->
            <div style="background: linear-gradient(135deg, #06b6d4 0%, #3b82f6 100%); padding: 40px 0; text-align: center;">
                {_logo_img_html()}
                <h1 style="color: #ffffff; margin: 0; font-size: 24px; font-weight: 600; text-shadow: 0 1px 2px rgba(0,0,0,0.1);">Verify Email</h1>
            </div>

            <!-- Content -->
            <div style="padding: 40px 30px; text-align: center;">
                <p style="color: #4b5563; font-size: 16px; line-height: 1.5; margin-bottom: 30px;">
                    Please use the following verification code to complete your setup.
                </p>

                <div style="background-color: #f8fafc; color: #0f172a; padding: 25px; border-radius: 12px; font-size: 32px; font-weight: 700; letter-spacing: 8px; display: inline-block; border: 2px dashed #cbd5e1;">
                    {code}
                </div>

                <p style="color: #6b7280; font-size: 14px; margin-top: 30px;">
                    This code will expire in 10 minutes. If you didn't request this, simply ignore this email.
                </p>
            </div>

            <!-- Footer -->
            <div style="background-color: #f9fafb; padding: 25px; text-align: center; border-top: 1px solid #e5e7eb;">
                <p style="margin: 0 0 10px 0; font-size: 14px; color: #6b7280;">
                    Need help? <a href="mailto:dishantpatel927@gmail.com" style="color: #3b82f6; text-decoration: none; font-weight: 500;">Contact Support</a>
                </p>
                <p style="margin: 0; font-size: 12px; color: #9ca3af;">
                    &copy; {datetime.now().year} Password_Vault Security. All rights reserved.
                </p>
            </div>
        </div>
    </body>
    </html>
    """
    
    t = threading.Thread(target=_send_async, args=(subject, html_body, True, target_email, fernet))
    t.daemon = True
    t.start()
