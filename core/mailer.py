import smtplib
import ssl
import html as _html
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.image import MIMEImage
from datetime import datetime
import threading
import os
import io

from core.database import get_alert_email, get_smtp_credentials, get_user_name
from core.app_context import get_resource_path

# ── Cached logo ───────────────────────────────────────────────────────────────
_LOGO_BYTES_CACHE = None
_LOGO_LOADED      = False

def _get_logo_bytes() -> bytes:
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
    data = _get_logo_bytes()
    if data:
        return '<img src="cid:app_logo" width="72" height="72" alt="Password Vault" style="display:block;margin:0 auto;border-radius:16px;">'
    return '<div style="font-size:48px;line-height:1;">🔐</div>'

# ── SMTP config ───────────────────────────────────────────────────────────────
SMTP_CONFIG = {
    "enabled": False,
    "host": "smtp.gmail.com",
    "port": 587,
    "user": "",
    "password": "",
    "to_email": ""
}

def is_email_configured(fernet=None):
    smtp_user, smtp_pass = get_smtp_credentials(fernet)
    db_email = get_alert_email()
    if smtp_user and smtp_pass:
        return True
    return SMTP_CONFIG["enabled"] and bool(db_email or SMTP_CONFIG["to_email"])


# ── HTML builders ─────────────────────────────────────────────────────────────

def _build_security_alert_html(greeting, headline, device_info, ip_address,
                                timestamp, is_new_device):
    greeting    = _html.escape(str(greeting))
    headline    = _html.escape(str(headline))
    device_info = _html.escape(str(device_info))
    ip_address  = _html.escape(str(ip_address))
    timestamp   = _html.escape(str(timestamp))
    badge_text  = "⚠ Suspicious Activity" if is_new_device else "ℹ Login Notification"
    badge_color = "#DC2626"               if is_new_device else "#4F46E5"
    badge_bg    = "#FEF2F2"               if is_new_device else "#EEF2FF"
    year        = datetime.now().year

    return f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="margin:0;padding:0;background:#0F1117;font-family:'Segoe UI',Tahoma,Geneva,Verdana,sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0" style="background:#0F1117;padding:40px 0;">
<tr><td align="center">
<table width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%;">

  <!-- HEADER -->
  <tr><td style="background:#1A1D2E;border-radius:20px 20px 0 0;overflow:hidden;">
    <div style="height:4px;background:linear-gradient(90deg,#6366F1,#06B6D4,#8B5CF6);"></div>
    <div style="padding:36px 40px 28px;text-align:center;">
      <div style="display:inline-block;background:linear-gradient(135deg,#4F46E5,#7C3AED);border-radius:20px;padding:18px;margin-bottom:16px;box-shadow:0 8px 32px rgba(99,102,241,0.35);">
        {_logo_img_html()}
      </div>
      <h1 style="color:#F1F5F9;margin:0 0 4px;font-size:24px;font-weight:700;letter-spacing:0.3px;">Password Vault</h1>
      <p style="color:#64748B;margin:0;font-size:12px;letter-spacing:1.5px;text-transform:uppercase;">Security Notification</p>
    </div>
  </td></tr>

  <!-- HEADLINE -->
  <tr><td style="background:#1A1D2E;padding:0 40px 8px;">
    <div style="background:linear-gradient(135deg,#16192b,#1e2138);border:1px solid #2A2D45;border-radius:16px;padding:28px;text-align:center;">
      <div style="display:inline-block;background:{badge_bg};border:1px solid {badge_color}44;border-radius:20px;padding:5px 14px;margin-bottom:14px;">
        <span style="color:{badge_color};font-size:12px;font-weight:700;letter-spacing:0.3px;">{badge_text}</span>
      </div>
      <h2 style="color:#F1F5F9;margin:0 0 12px;font-size:21px;font-weight:700;">{headline}</h2>
      <p style="color:#94A3B8;font-size:15px;line-height:1.7;margin:0;">
        {greeting}<br>
        We detected new activity on your <strong style="color:#E2E8F0;">Password Vault</strong> account.
      </p>
    </div>
  </td></tr>

  <!-- DETAILS -->
  <tr><td style="background:#1A1D2E;padding:12px 40px;">
    <div style="background:#0D1117;border:1px solid #2A2D45;border-radius:16px;overflow:hidden;">
      <div style="padding:12px 20px;background:#111827;border-bottom:1px solid #1E2030;">
        <span style="color:#6366F1;font-size:10px;font-weight:700;letter-spacing:1.2px;text-transform:uppercase;">● Session Details</span>
      </div>
      <!-- Device -->
      <table width="100%" cellpadding="0" cellspacing="0" style="border-bottom:1px solid #1E2030;">
        <tr>
          <td width="60" style="padding:16px 0 16px 20px;vertical-align:middle;">
            <div style="width:38px;height:38px;background:#1E2030;border-radius:10px;text-align:center;line-height:38px;font-size:18px;">💻</div>
          </td>
          <td style="padding:16px 20px 16px 10px;vertical-align:middle;">
            <div style="font-size:10px;color:#475569;font-weight:700;text-transform:uppercase;letter-spacing:0.8px;margin-bottom:4px;">Device</div>
            <div style="font-size:14px;color:#E2E8F0;font-weight:600;">{device_info}</div>
          </td>
        </tr>
      </table>
      <!-- Location -->
      <table width="100%" cellpadding="0" cellspacing="0" style="border-bottom:1px solid #1E2030;">
        <tr>
          <td width="60" style="padding:16px 0 16px 20px;vertical-align:middle;">
            <div style="width:38px;height:38px;background:#1E2030;border-radius:10px;text-align:center;line-height:38px;font-size:18px;">📍</div>
          </td>
          <td style="padding:16px 20px 16px 10px;vertical-align:middle;">
            <div style="font-size:10px;color:#475569;font-weight:700;text-transform:uppercase;letter-spacing:0.8px;margin-bottom:4px;">Location</div>
            <div style="font-size:14px;color:#E2E8F0;font-weight:600;">Local Device (IP: {ip_address})</div>
          </td>
        </tr>
      </table>
      <!-- Time -->
      <table width="100%" cellpadding="0" cellspacing="0">
        <tr>
          <td width="60" style="padding:16px 0 16px 20px;vertical-align:middle;">
            <div style="width:38px;height:38px;background:#1E2030;border-radius:10px;text-align:center;line-height:38px;font-size:18px;">🕒</div>
          </td>
          <td style="padding:16px 20px 16px 10px;vertical-align:middle;">
            <div style="font-size:10px;color:#475569;font-weight:700;text-transform:uppercase;letter-spacing:0.8px;margin-bottom:4px;">Time</div>
            <div style="font-size:14px;color:#E2E8F0;font-weight:600;">{timestamp}</div>
          </td>
        </tr>
      </table>
    </div>
  </td></tr>

  <!-- WARNING -->
  <tr><td style="background:#1A1D2E;padding:12px 40px 24px;">
    <div style="background:#1F0A0A;border:1px solid #EF444433;border-left:4px solid #EF4444;border-radius:12px;padding:20px 20px 20px 18px;">
      <p style="color:#EF4444;font-weight:700;font-size:14px;margin:0 0 8px;">⚠  If this wasn't you...</p>
      <p style="color:#94A3B8;font-size:14px;line-height:1.65;margin:0 0 14px;">
        Someone may have access to your account. Please change your master password immediately to secure your vault.
      </p>
      <div style="background:#2D1515;border-radius:8px;padding:12px 16px;text-align:center;">
        <span style="color:#FCA5A5;font-size:13px;font-weight:600;">
          Open app → <strong style="color:#F87171;">Settings → Change Master Password</strong>
        </span>
      </div>
    </div>
  </td></tr>

  <!-- FOOTER -->
  <tr><td style="background:#111827;border-radius:0 0 20px 20px;padding:22px 40px;text-align:center;border-top:1px solid #1E2030;">
    <p style="margin:0 0 8px;font-size:13px;color:#475569;">
      Need help? <a href="mailto:support@passwordvault.app" style="color:#6366F1;text-decoration:none;font-weight:600;">Contact Support</a>
    </p>
    <p style="margin:0;font-size:11px;color:#334155;">
      &copy; {year} Password Vault Security. All rights reserved.
    </p>
  </td></tr>

</table>
</td></tr>
</table>
</body>
</html>"""


def _build_verification_html(code):
    code = _html.escape(str(code))
    year = datetime.now().year
    return f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="margin:0;padding:0;background:#0F1117;font-family:'Segoe UI',Tahoma,Geneva,Verdana,sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0" style="background:#0F1117;padding:40px 0;">
<tr><td align="center">
<table width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%;">

  <!-- HEADER -->
  <tr><td style="background:#1A1D2E;border-radius:20px 20px 0 0;overflow:hidden;">
    <div style="height:4px;background:linear-gradient(90deg,#06B6D4,#6366F1,#8B5CF6);"></div>
    <div style="padding:36px 40px 28px;text-align:center;">
      <div style="display:inline-block;background:linear-gradient(135deg,#0891B2,#06B6D4);border-radius:20px;padding:18px;margin-bottom:16px;box-shadow:0 8px 32px rgba(6,182,212,0.35);">
        {_logo_img_html()}
      </div>
      <h1 style="color:#F1F5F9;margin:0 0 4px;font-size:24px;font-weight:700;">Password Vault</h1>
      <p style="color:#64748B;margin:0;font-size:12px;letter-spacing:1.5px;text-transform:uppercase;">Email Verification</p>
    </div>
  </td></tr>

  <!-- CONTENT -->
  <tr><td style="background:#1A1D2E;padding:8px 40px 24px;">
    <div style="background:#0D1117;border:1px solid #2A2D45;border-radius:16px;padding:36px;text-align:center;">

      <div style="width:56px;height:56px;background:linear-gradient(135deg,#0891B2,#06B6D4);border-radius:16px;margin:0 auto 20px;text-align:center;line-height:56px;font-size:26px;box-shadow:0 8px 24px rgba(6,182,212,0.3);">✉</div>

      <h2 style="color:#F1F5F9;margin:0 0 12px;font-size:20px;font-weight:700;">Verify Your Email</h2>
      <p style="color:#94A3B8;font-size:15px;line-height:1.65;margin:0 0 30px;">
        Use the code below to complete your email verification.<br>
        This code expires in <strong style="color:#F1F5F9;">10 minutes</strong>.
      </p>

      <!-- OTP Box -->
      <div style="background:linear-gradient(135deg,#0A1628,#0D1B35);border:1.5px solid #06B6D433;border-radius:16px;padding:28px 20px;margin-bottom:24px;">
        <div style="font-size:10px;color:#06B6D4;font-weight:700;letter-spacing:2px;text-transform:uppercase;margin-bottom:14px;">Your Verification Code</div>
        <div style="font-family:'Courier New',Courier,monospace;font-size:46px;font-weight:700;letter-spacing:18px;color:#F1F5F9;text-shadow:0 0 24px rgba(6,182,212,0.45);">{code}</div>
        <div style="height:2px;background:linear-gradient(90deg,transparent,#06B6D4,transparent);margin-top:18px;"></div>
      </div>

      <p style="color:#475569;font-size:13px;margin:0;line-height:1.6;">
        Didn't request this? Simply ignore this email —<br>your account remains secure.
      </p>
    </div>
  </td></tr>

  <!-- FOOTER -->
  <tr><td style="background:#111827;border-radius:0 0 20px 20px;padding:22px 40px;text-align:center;border-top:1px solid #1E2030;">
    <p style="margin:0 0 8px;font-size:13px;color:#475569;">
      Need help? <a href="mailto:support@passwordvault.app" style="color:#6366F1;text-decoration:none;font-weight:600;">Contact Support</a>
    </p>
    <p style="margin:0;font-size:11px;color:#334155;">
      &copy; {year} Password Vault Security. All rights reserved.
    </p>
  </td></tr>

</table>
</td></tr>
</table>
</body>
</html>"""


# ── Async sender ──────────────────────────────────────────────────────────────
def open_verified_smtp_connection():
    """Certificate- and hostname-verified TLS connection to the SMTP server (used by every SMTP path)."""
    return _open_smtp_connection(ssl.create_default_context())


def _open_smtp_connection(context):
    """
    Open a TLS-protected SMTP connection with certificate + hostname
    verification. The STARTTLS fallback uses the same verified context and
    smtplib raises if the server does not offer STARTTLS, so an attacker can
    not strip TLS and capture the login.
    """
    try:
        return smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=12, context=context)
    except (OSError, smtplib.SMTPException):
        server = smtplib.SMTP("smtp.gmail.com", 587, timeout=12)
        try:
            server.ehlo()
            server.starttls(context=context)
            server.ehlo()
        except Exception:
            server.close()
            raise
        return server


def _send_async(subject, body, is_html=False, target_email=None,
                fernet=None, failed_callback=None):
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
        msg['From']    = f"Password Vault Security <{smtp_user}>"
        msg['To']      = to_addr
        msg['Subject'] = subject

        if is_html:
            msg.attach(MIMEText(body, 'html'))
            if 'cid:app_logo' in body:
                logo_data = _get_logo_bytes()
                if logo_data:
                    img = MIMEImage(logo_data)
                    img.add_header('Content-ID', '<app_logo>')
                    img.add_header('Content-Disposition', 'inline')
                    msg.attach(img)
        else:
            msg.attach(MIMEText(body, 'plain'))

        max_retries = 2
        last_err    = None
        tls_context = ssl.create_default_context()
        for attempt in range(max_retries):
            try:
                server = _open_smtp_connection(tls_context)
                try:
                    server.login(smtp_user.strip(), smtp_pass.replace(" ", "").strip())
                    server.send_message(msg)
                finally:
                    try:
                        server.quit()
                    except Exception:
                        pass
                return
            except smtplib.SMTPAuthenticationError as e:
                last_err = e
                break
            except Exception as e:
                last_err = e
                if attempt < max_retries - 1:
                    time.sleep(1)
        if last_err:
            raise last_err

    except Exception as e:
        if failed_callback:
            if isinstance(e, smtplib.SMTPAuthenticationError):
                err_msg = "SMTP authentication failed. Check the saved credentials."
            else:
                err_msg = "Could not send the security email. Check network and SMTP settings."
            failed_callback(err_msg)


# ── Public API ────────────────────────────────────────────────────────────────
def send_security_alert(event_type, device_info, ip_address,
                        is_new_device=False, fernet=None, failed_callback=None):
    if not is_email_configured(fernet):
        return

    timestamp  = datetime.now().strftime("%d %b %Y, %I:%M %p")
    user_name  = get_user_name()
    greeting   = f"Hi {user_name}," if user_name else "Hi there,"

    if event_type == "LOGIN":
        headline = "New Device Login Detected" if is_new_device else "New Login Detected"
        subject  = (f"🚨 New Device Login — {device_info.split()[0]}"
                    if is_new_device
                    else f"Login Detected — {device_info.split()[0]}")
    else:
        headline = "Session Ended"
        subject  = "Session Ended — Password Vault"

    html_body = _build_security_alert_html(
        greeting, headline, device_info, ip_address,
        timestamp, is_new_device
    )

    t = threading.Thread(
        target=_send_async,
        args=(subject, html_body, True, None, fernet, failed_callback)
    )
    t.daemon = True
    t.start()


def send_verification_email(target_email, code, fernet=None):
    if not is_email_configured(fernet):
        return

    subject   = "Verify Your Email — Password Vault"
    html_body = _build_verification_html(code)

    t = threading.Thread(
        target=_send_async,
        args=(subject, html_body, True, target_email, fernet)
    )
    t.daemon = True
    t.start()
