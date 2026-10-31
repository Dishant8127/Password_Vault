"""Interactive credential flow for restoring a complete vault backup."""

from core.backup import Invalid2FAError, Requires2FAError, restore_from_vault
from core.crypto import SecretKeyRequired
from gui.modern_dialogs import ask_otp, show_error
from gui.secret_key_ui import recover_with_secret_key


def restore_backup_with_prompts(parent, password, backup_path, clear_existing=False):
    """Restore a backup, prompting for each required credential in sequence."""
    secret_key = None
    otp_code = None

    while True:
        try:
            return restore_from_vault(
                password,
                backup_path,
                clear_existing=clear_existing,
                otp_code=otp_code,
                secret_key=secret_key,
            )
        except SecretKeyRequired:
            secret_key = recover_with_secret_key(
                parent, "This backup is protected with a Secret Key."
            )
            if not secret_key:
                return None
        except Requires2FAError as exc:
            if "temporarily locked" in str(exc).lower():
                show_error(parent, "2FA Temporarily Locked", str(exc))
                return None
            otp_code = ask_otp(
                parent,
                "2FA Required",
                "This backup is protected by 2FA. Enter its 6-digit OTP or a recovery code:",
            )
            if not otp_code:
                return None
        except Invalid2FAError as exc:
            show_error(parent, "Backup Verification Failed", str(exc))
            return None
