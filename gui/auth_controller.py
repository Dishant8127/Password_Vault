import os
import sqlite3

from PyQt6.QtCore import QTimer

from core.config import IDLE_LOCK_MINUTES, BACKUP_DIR, BACKUP_KEEP

from core.crypto import (
    derive_key,
    encrypt_entry,
    decrypt_entry,
    build_fernet,
)

from core.database import (
    DB_FILE,
    load_salt,
    load_security_value,
    verify_and_consume_recovery_code,
    count_recovery_codes,
    clear_all_sessions,
    set_force_reset_flag,
    get_kdf_iterations,
    get_otp_lockout_remaining,
    increment_failed_otp_attempts,
    clear_failed_otp_attempts,
    verify_master_password,
    has_master_password_verifier,
)

from core.otp import verify_otp

from core.backup import auto_export_backup, rotate_backups

from core.decoy_manager import (
    load_decoy_passwords,
    add_decoy_password,
    deactivate_decoy_password,
)

from gui.modern_dialogs import show_error, ask_string
from gui.dialogs import DecoySettingsDialog, MasterPasswordDialog
from gui.recovery_ui import regenerate_recovery_codes
from gui.toast import show_toast
from core.config import MAX_OTP_ATTEMPTS


def _verify_entered_master_password(password):
    """Verify a re-entered master password without retaining it in the UI."""
    if not password:
        return False
    try:
        if not has_master_password_verifier():
            return False
        key = derive_key(password, load_salt(), get_kdf_iterations())
        return verify_master_password(build_fernet(key))
    except Exception:
        return False


# -----------------------------------------------------
# AUTO LOCK / IDLE TIMER
# -----------------------------------------------------
def reset_idle_timer(controller, event=None):
    """
    Reset idle timer by updating last activity timestamp.
    VaultGUI's 1-second interval timer (_check_idle_timeout) handles
    warning display and actual locking — we only need to update the
    timestamp so it knows the user is active.
    """
    if getattr(controller, "fake_mode", False):
        # Stop the timer for decoy mode (no auto-lock needed)
        if hasattr(controller, 'idle_timer') and controller.idle_timer:
            controller.idle_timer.stop()
            controller.idle_timer = None
        return

    # Simply update the activity timestamp — VaultGUI._check_idle_timeout
    # runs every 1 second and will handle warning/lock logic using this.
    import time as _time
    controller.last_activity_time = _time.time()
    controller.warning_shown = False


# -----------------------------------------------------
# LOCK / AUTH FLOW (OTP + RECOVERY)
# -----------------------------------------------------

def lock_vault(controller, reason="startup"):
    """
    reason:
      - "startup" → full authentication (OTP / Recovery)
      - "idle"    → master password ONLY
    """
    if getattr(controller, "is_locked", False):
        return True
        
    if getattr(controller, "_is_refreshing", False):
        return False

    try:
        if reason == "idle":
            controller.is_locked = True
            # A locked overlay kept the master password, Fernet key, and view
            # objects alive. End the session so unlocking runs the full login
            # and 2FA flow again.
            if hasattr(controller, "logout"):
                controller.logout()
            else:
                controller.root_window.close()
            return False

        enc_otp = load_security_value("otp_secret")

        if enc_otp and not getattr(controller, 'fake_mode', False):
            remaining = get_otp_lockout_remaining()
            if remaining:
                show_toast(controller.root_window, f"Two-factor login is locked. Try again in {remaining}s.", "error", duration=4000)
                import sys
                sys.exit(0)
            # 2. Try OTP if enabled
            try:
                data = decrypt_entry(controller.fernet, enc_otp)
                otp_secret = data.get("otp_secret")
            except Exception:
                show_error(
                    controller.root_window,
                    "Authentication Failed",
                    "The stored two-factor secret could not be verified. Access is blocked. Restore a valid vault backup to recover the authentication data."
                )
                controller.logout()
                return False

            max_attempts = MAX_OTP_ATTEMPTS
            for attempt in range(max_attempts):
                from gui.modern_dialogs import ModernOTPDialog
                
                msg = "Enter 6-digit OTP or Recovery Code:"
                if attempt > 0:
                    msg += f"\n(Attempt {attempt + 1}/{max_attempts})"

                otp_dlg = ModernOTPDialog(
                    controller.root_window,
                    "Authentication Required",
                    msg
                )
                otp_dlg.exec()
                otp = getattr(otp_dlg, 'result', None)

                if not otp:
                    controller.logout()
                    return False

                if "-" in otp:
                    if verify_and_consume_recovery_code(otp):
                        clear_failed_otp_attempts()
                        controller.used_recovery_login = True

                        if count_recovery_codes() == 0:
                            from gui.recovery_ui import auto_regenerate_recovery_codes
                            auto_regenerate_recovery_codes(controller)

                        reset_idle_timer(controller)
                        return True
                    else:
                        pass

                elif verify_otp(otp_secret, otp):
                    clear_failed_otp_attempts()
                    controller.used_recovery_login = False
                    if hasattr(controller, 'otp_verified_in_session'):
                        controller.otp_verified_in_session = True
                    reset_idle_timer(controller)
                    return True

                failure_count = increment_failed_otp_attempts()
                lockout_remaining = get_otp_lockout_remaining()
                attempts_left = max(0, MAX_OTP_ATTEMPTS - failure_count)
                if not lockout_remaining and attempts_left > 0 and attempt < max_attempts - 1:
                    show_toast(controller.root_window, f"❌ Invalid code. {attempts_left} attempts left.", "warning", duration=2500)
                else:
                    show_toast(controller.root_window, "❌ Too many failed attempts. Try again after the lockout period.", "error", duration=3000)
                    import sys
                    sys.exit(0)
                    return False

        reset_idle_timer(controller)
        return True

    except Exception as e:
        try:
            show_error(
                controller.root_window,
                "Authentication Failed",
                "Unable to verify authentication."
            )
        except:
            pass
        import sys
        sys.exit(0)



# -----------------------------------------------------
# MASTER PASSWORD CHANGE
# -----------------------------------------------------

def change_master_password(root_window, fernet, controller):
    if getattr(controller, 'fake_mode', False):
        return

    enc_otp = load_security_value("otp_secret")
    if enc_otp:
        if get_otp_lockout_remaining():
            show_toast(root_window, "Two-factor attempts are temporarily locked. Try again later.", "error", duration=4000)
            return
        try:
            data = decrypt_entry(fernet, enc_otp)
            otp_secret = data.get("otp_secret")

            from gui.modern_dialogs import ModernOTPDialog
            otp_dlg = ModernOTPDialog(
                root_window,
                "Authentication Required",
                "Enter 6-digit OTP to change Master Password:"
            )
            otp_dlg.exec()
            otp = getattr(otp_dlg, 'result', None)

            if not otp:
                return

            if "-" in otp:
                if verify_and_consume_recovery_code(otp):
                    if count_recovery_codes() == 0:
                        from gui.recovery_ui import auto_regenerate_recovery_codes
                        auto_regenerate_recovery_codes(controller)
                else:
                    increment_failed_otp_attempts()
                    show_toast(root_window, "❌ Invalid recovery code", "warning", duration=3000)
                    return
            
            # Normal OTP
            elif not verify_otp(otp_secret, otp):
                increment_failed_otp_attempts()
                show_toast(root_window, "❌ Invalid OTP", "warning", duration=3000)
                return
            clear_failed_otp_attempts()

        except Exception:
            show_error(
                root_window,
                "Authentication Failed",
                "Two-factor authentication could not be verified. The master password was not changed."
            )
            return

    dlg_cur = MasterPasswordDialog(
        root_window,
        title="Verify Your Identity",
        prompt="Enter your current master password:",
        ok_label="Verify Password"
    )
    cur = dlg_cur.result

    if not cur:
        return

    if not _verify_entered_master_password(cur) or not verify_master_password(fernet):
        show_toast(root_window, "❌ Incorrect password", "warning", duration=3000)
        return

    dlg_new = MasterPasswordDialog(
        root_window,
        title="Set New Master Password",
        prompt="Enter your new master password:",
        ok_label="Set New Master Password",
        warning="Use a varied 12+ character password or a varied 20+ character passphrase.",
        show_strength=True,
        confirm_password=True
    )
    new_password = dlg_new.result

    if not new_password:
        return

    conn = None
    try:
        salt = load_salt()
        old_f = fernet

        new_salt = os.urandom(16)
        new_f = build_fernet(derive_key(new_password, new_salt))

        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT id, data FROM entries")
        rows = c.fetchall()

        for id_, blob in rows:
            payload = decrypt_entry(old_f, blob)
            c.execute(
                "UPDATE entries SET data = ? WHERE id = ?",
                (encrypt_entry(new_f, payload), id_)
            )

        # Password history uses the master key too; migrate it before the new
        # salt and verifier are committed.
        c.execute("SELECT id, password_enc FROM password_history")
        for history_id, history_blob in c.fetchall():
            history_payload = decrypt_entry(old_f, history_blob)
            c.execute(
                "UPDATE password_history SET password_enc = ? WHERE id = ?",
                (encrypt_entry(new_f, history_payload), history_id)
            )

        # Fake entries use a key derived from the vault salt too. Re-key them
        # with their own old/new decoy Fernet so changing the real password
        # doesn't make the decoy vault unreadable.
        from core.decoy import build_decoy_fernet
        old_fake_f = build_decoy_fernet("fake_vault", salt)
        new_fake_f = build_decoy_fernet("fake_vault", new_salt)
        c.execute("SELECT id, data FROM fake_entries")
        for fake_id, fake_blob in c.fetchall():
            try:
                fake_payload = decrypt_entry(old_fake_f, fake_blob)
            except Exception:
                # Older builds may have written these rows under the real key.
                fake_payload = decrypt_entry(old_f, fake_blob)
            c.execute(
                "UPDATE fake_entries SET data = ? WHERE id = ?",
                (encrypt_entry(new_fake_f, fake_payload), fake_id)
            )

        c.execute("SELECT v FROM security WHERE k = 'otp_secret'")
        row = c.fetchone()
        if row:
            otp_data = decrypt_entry(old_f, row[0])
            new_blob = encrypt_entry(new_f, otp_data)
            c.execute(
                "UPDATE security SET v = ? WHERE k = 'otp_secret'",
                (new_blob,)
            )

        c.execute("SELECT v FROM meta WHERE k = 'smtp_password'")
        row = c.fetchone()
        if row:
            enc_token = row[0]
            if isinstance(enc_token, str):
                enc_token = enc_token.encode()
            if enc_token.startswith(b"gAAAA"):
                decrypted_smtp_pw = old_f.decrypt(enc_token).decode()
            else:
                # Older releases stored this field as plaintext.
                decrypted_smtp_pw = enc_token.decode("utf-8")
            new_smtp_enc = new_f.encrypt(decrypted_smtp_pw.encode()).decode()
            c.execute(
                "UPDATE meta SET v = ? WHERE k = 'smtp_password'",
                (new_smtp_enc,)
            )


        c.execute("SELECT id, password_enc FROM decoy_passwords")
        decoy_rows = c.fetchall()
        for d_id, d_blob in decoy_rows:
            d_payload = decrypt_entry(old_f, d_blob)
            d_new_blob = encrypt_entry(new_f, d_payload)
            c.execute(
                "UPDATE decoy_passwords SET password_enc = ? WHERE id = ?",
                (d_new_blob, d_id)
            )

        new_verifier = new_f.encrypt(b"vault-ok")
        c.execute(
            "INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
            ("verifier", new_verifier)
        )

        c.execute(
            "INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
            ("kdf_salt", new_salt)
        )
        from core.config import KDF_ITERATIONS
        c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('kdf_iterations', ?)",
                  (str(KDF_ITERATIONS),))

        conn.commit()
        conn.close()
        conn = None

        controller.fernet = new_f
        if hasattr(controller, "findChildren"):
            from PyQt6.QtCore import QObject
            for obj in controller.findChildren(QObject):
                if hasattr(obj, "fernet"):
                    try:
                        obj.fernet = new_f
                    except RuntimeError:
                        pass
        post_commit_warnings = []
        try:
            auto_export_backup(controller.fernet)
            rotate_backups(BACKUP_DIR, BACKUP_KEEP)
        except Exception:
            post_commit_warnings.append("The password changed, but the backup could not be refreshed.")
        try:
            set_force_reset_flag(False)
        except Exception:
            post_commit_warnings.append("The password changed, but the emergency-reset flag could not be cleared.")

        if post_commit_warnings:
            show_toast(
                root_window,
                "Master password changed. " + " ".join(post_commit_warnings),
                "warning",
                duration=6000,
            )
        else:
            show_toast(
                root_window,
                "✅ Master password changed. Older backup files still open with your PREVIOUS "
                "password - delete them (and cloud version history) if it was exposed.",
                "success", duration=7000)

    except Exception:
        if conn is not None:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass
        show_toast(root_window, "❌ Something went wrong. Please try again.", "warning", duration=4000)

# -----------------------------------------------------
# DECOY SETTINGS
# -----------------------------------------------------
def open_decoy_settings(root_window, fernet, controller):
    pw = ask_string(
        root_window,
        "Verify Master Password",
        "Re-enter your master password to continue:",
        password=True,
        ok_label="Verify Master Password"
    )

    if pw is None:
        return

    if not _verify_entered_master_password(pw) or not verify_master_password(fernet):
        show_toast(root_window, "❌ Incorrect master password", toast_type="warning", duration=3000)
        return

    current = load_decoy_passwords(fernet)
    dlg = DecoySettingsDialog(root_window, current)

    if not getattr(dlg, 'result', None):
        return

    new_list = dlg.result

    for old in current:
        if old not in new_list:
            deactivate_decoy_password(fernet, old)

    for new in new_list:
        if new not in current:
            add_decoy_password(fernet, new)

    show_toast(root_window, "✅ Decoy passwords updated successfully", toast_type="success", duration=3000)


# -----------------------------------------------------
# IDENTITY VERIFICATION (FOR SENSITIVE ACTIONS)
# -----------------------------------------------------
def verify_user_identity(controller, action_name="continue"):
    """
    Prompts the user to re-verify their Master Password and 2FA (if enabled)
    before allowing a highly sensitive action like importing/exporting backups.
    """
    if getattr(controller, "fake_mode", False):
        return True

    # 1. Master Password Verification
    dlg_cur = MasterPasswordDialog(
        controller.root_window,
        title="Verify Your Identity",
        prompt=f"Enter master password to {action_name}:",
        ok_label="Verify"
    )

    if not dlg_cur.result:
        return False
        
    if not _verify_entered_master_password(dlg_cur.result) or not verify_master_password(controller.fernet):
        show_toast(controller.root_window, "❌ Incorrect master password", toast_type="warning", duration=3000)
        return False

    # 3. 2FA (OTP) Verification (Fallback or Primary)
    enc_otp = load_security_value("otp_secret")
    if enc_otp:
        if get_otp_lockout_remaining():
            show_toast(controller.root_window, "Two-factor attempts are temporarily locked. Try again later.", "error", duration=4000)
            return False
        try:
            data = decrypt_entry(controller.fernet, enc_otp)
            otp_secret = data.get("otp_secret")

            from gui.modern_dialogs import ModernOTPDialog
            otp_dlg = ModernOTPDialog(
                controller.root_window,
                "Authentication Required",
                f"Enter 6-digit OTP to {action_name}:"
            )
            otp_dlg.exec()
            otp = getattr(otp_dlg, 'result', None)

            if not otp:
                return False

            if "-" in otp:
                if verify_and_consume_recovery_code(otp):
                    clear_failed_otp_attempts()
                    if count_recovery_codes() == 0:
                        from gui.recovery_ui import auto_regenerate_recovery_codes
                        auto_regenerate_recovery_codes(controller)
                else:
                    increment_failed_otp_attempts()
                    show_toast(controller.root_window, "❌ Invalid recovery code", "warning", duration=3000)
                    return False
            elif not verify_otp(otp_secret, otp):
                increment_failed_otp_attempts()
                show_toast(controller.root_window, "❌ Invalid OTP code", "warning", duration=3000)
                return False
            else:
                clear_failed_otp_attempts()
        except Exception:
            show_error(
                controller.root_window,
                "Authentication Failed",
                "Two-factor verification failed. This action was cancelled."
            )
            return False
            
    return True
