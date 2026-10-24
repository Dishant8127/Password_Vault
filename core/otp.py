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


# 32 symbols, no look-alikes (0/O, 1/I) -> 5 bits per character.
RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
RECOVERY_GROUPS = 2
RECOVERY_GROUP_LEN = 5          # 10 characters = 50 bits of entropy


def generate_recovery_codes(count=5):
    """
    Generate human-readable recovery codes (50 bits each).
    Example: X7A9K-P2MQ4
    """
    codes = []
    for _ in range(count):
        groups = [
            "".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(RECOVERY_GROUP_LEN))
            for _ in range(RECOVERY_GROUPS)
        ]
        codes.append("-".join(groups))

    return codes
