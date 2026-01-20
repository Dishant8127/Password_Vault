# core/otp.py

import pyotp
import qrcode
import base64
from io import BytesIO
import secrets
import string

def generate_otp_secret():
    return pyotp.random_base32()

def get_totp(secret):
    return pyotp.TOTP(secret)

def verify_otp(secret, code):
    totp = get_totp(secret)
    return totp.verify(code, valid_window=1)

def generate_qr(username, issuer, secret):
    uri = pyotp.totp.TOTP(secret).provisioning_uri(
        name=username,
        issuer_name=issuer
    )

    img = qrcode.make(uri)
    buffer = BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()


def generate_qr_png(username: str, issuer: str, secret: str, fg="black", bg="white") -> bytes:
    """
    Generate QR code PNG bytes for authenticator apps
    """
    import pyotp
    import qrcode
    from io import BytesIO

    uri = pyotp.totp.TOTP(secret).provisioning_uri(
        name=username,
        issuer_name=issuer
    )

    qr = qrcode.QRCode(border=1)
    qr.add_data(uri)
    qr.make(fit=True)
    
    img = qr.make_image(fill_color=fg, back_color=bg)
    
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def generate_recovery_codes(count=5):
    """
    Generate human-readable recovery codes.
    Example: X7A9-KP2M
    """
    codes = []
    alphabet = string.ascii_uppercase + string.digits

    for _ in range(count):
        code = (
            "".join(secrets.choice(alphabet) for _ in range(4))
            + "-"
            + "".join(secrets.choice(alphabet) for _ in range(4))
        )
        codes.append(code)

    return codes
