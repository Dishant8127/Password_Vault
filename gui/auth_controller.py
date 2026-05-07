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
    load_fido2_credential
)

from core.otp import verify_otp
from core.fido2_auth import verify_fido2_credential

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


# -----------------------------------------------------
# AUTO LOCK / IDLE TIMER
# -----------------------------------------------------
def reset_idle_timer(controller, event=None):
    if getattr(controller, "fake_mode", False):
        if hasattr(controller, 'idle_timer') and controller.idle_timer:
            controller.idle_timer.stop()
            controller.idle_timer = None
        return

    # event checking would be tricky here in Qt unless we pass specific info.
    # We will assume this is called on valid user activity.
    
    if hasattr(controller, 'idle_timer') and controller.idle_timer:
        controller.idle_timer.stop()
    else:
        controller.idle_timer = QTimer()
        controller.idle_timer.setSingleShot(True)
        controller.idle_timer.timeout.connect(lambda: lock_vault(controller, reason="idle"))

    if getattr(controller, 'idle_ms', 0) > 0:
        controller.idle_timer.start(controller.idle_ms)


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
            
            from core.extension_server import ExtensionServer
            ExtensionServer.get_instance().lock()
            
            # Reset nav state so post-unlock navigation is not blocked
            controller.current_view_name = None
            controller._nav_in_progress = False
            
            def _show_idle_lock_dialog_internal():
                pw = ask_string(
                    controller.root_window,
                    "Vault Locked",
                    "🔐 Vault locked due to inactivity.",
                    password=True,
                    allow_empty=False,
                    ok_label="Unlock Vault"
                )

                if pw is None:
                    if hasattr(controller, 'logout'):
                        controller.logout()
                    else:
                        controller.root_window.close()
                    return

                if pw != controller.master_password:
                    show_toast(controller.root_window, "❌ Incorrect master password", "warning", duration=3000)
                    if hasattr(controller, 'logout'):
                        controller.logout()
                    else:
                        controller.root_window.close()
                    return False

                if hasattr(controller, 'otp_verified_in_session'):
                    controller.otp_verified_in_session = False
                controller.is_locked = False
                ExtensionServer.get_instance().start(controller.fernet, getattr(controller, 'fake_mode', False))
                reset_idle_timer(controller)
                return True

            # Simplification: just show the dialog immediately
            return _show_idle_lock_dialog_internal()

        enc_otp = load_security_value("otp_secret")
        fido_data = load_fido2_credential(controller.fernet)

        if (fido_data or enc_otp) and not getattr(controller, 'fake_mode', False):
            # 1. Try FIDO2 if enabled
            if fido_data:
                try:
                    win_id = int(controller.root_window.winId())
                except:
                    win_id = None
                try:
                    if verify_fido2_credential(fido_data, win_id):
                        controller.used_recovery_login = False
                        if hasattr(controller, 'otp_verified_in_session'):
                            controller.otp_verified_in_session = True
                        reset_idle_timer(controller)
                        return True
                except Exception:
                    pass
                
                # If FIDO2 failed or was cancelled, and there's no OTP, we must fail.
                if not enc_otp:
                    show_toast(controller.root_window, "❌ Hardware Key verification failed.", "error", duration=3000)
                    controller.logout()
                    return False

            # 2. Try OTP if enabled (or if FIDO2 failed and OTP is available as fallback)
            try:
                data = decrypt_entry(controller.fernet, enc_otp)
                otp_secret = data.get("otp_secret")
            except Exception:
                show_toast(controller.root_window, "⚠️ OTP Data Corrupted (Resetting 2FA)", "warning", duration=4000)
                reset_idle_timer(controller)
                return True

            max_attempts = 3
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
                        controller.used_recovery_login = True

                        if count_recovery_codes() == 0:
                            from gui.recovery_ui import auto_regenerate_recovery_codes
                            auto_regenerate_recovery_codes(controller)

                        reset_idle_timer(controller)
                        return True
                    else:
                        pass

                elif verify_otp(otp_secret, otp):
                    controller.used_recovery_login = False
                    if hasattr(controller, 'otp_verified_in_session'):
                        controller.otp_verified_in_session = True
                    reset_idle_timer(controller)
                    return True

                remaining = max_attempts - 1 - attempt
                if remaining > 0:
                    show_toast(controller.root_window, f"❌ Invalid code. {remaining} attempts left.", "warning", duration=2500)
                else:
                    show_toast(controller.root_window, "❌ Too many failed attempts. Closing.", "error", duration=3000)
                    import sys
                    sys.exit(0)
                    return False

            controller.used_recovery_login = False
            if hasattr(controller, 'otp_verified_in_session'):
                controller.otp_verified_in_session = True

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
                    show_toast(root_window, "❌ Invalid recovery code", "warning", duration=3000)
                    return
            
            # Normal OTP
            elif not verify_otp(otp_secret, otp):
                show_toast(root_window, "❌ Invalid OTP", "warning", duration=3000)
                return

        except Exception:
            pass

    dlg_cur = MasterPasswordDialog(
        root_window,
        title="Verify Your Identity",
        prompt="Enter your current master password:",
        ok_label="Verify Password"
    )
    cur = dlg_cur.result

    if not cur:
        return

    if cur != controller.master_password:
        show_toast(root_window, "❌ Incorrect password", "warning", duration=3000)
        return

    dlg_new = MasterPasswordDialog(
        root_window,
        title="Set New Master Password",
        prompt="Enter your new master password:",
        ok_label="Set New Master Password",
        warning="Min. 8 characters recommended for better security.",
        show_strength=True,
        confirm_password=True
    )
    new_password = dlg_new.result

    if not new_password:
        return
        
    try:
        salt = load_salt()
        old_f = build_fernet(derive_key(controller.master_password, salt))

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

        c.execute("SELECT v FROM security WHERE k = 'otp_secret'")
        row = c.fetchone()
        if row:
            try:
                otp_data = decrypt_entry(old_f, row[0])
                new_blob = encrypt_entry(new_f, otp_data)
                c.execute(
                    "UPDATE security SET v = ? WHERE k = 'otp_secret'",
                    (new_blob,)
                )
            except Exception:
                pass 

        c.execute("SELECT v FROM meta WHERE k = 'smtp_password'")
        row = c.fetchone()
        if row:
            try:
                enc_token = row[0]
                if isinstance(enc_token, str):
                    enc_token = enc_token.encode()
                    
                decrypted_smtp_pw = old_f.decrypt(enc_token).decode()
                new_smtp_enc = new_f.encrypt(decrypted_smtp_pw.encode()).decode()
                
                c.execute(
                    "UPDATE meta SET v = ? WHERE k = 'smtp_password'",
                    (new_smtp_enc,)
                )
            except Exception:
                pass 


        c.execute("SELECT id, password_enc FROM decoy_passwords")
        decoy_rows = c.fetchall()
        for d_id, d_blob in decoy_rows:
            try:
                d_payload = decrypt_entry(old_f, d_blob)
                d_new_blob = encrypt_entry(new_f, d_payload)
                c.execute(
                    "UPDATE decoy_passwords SET password_enc = ? WHERE id = ?",
                    (d_new_blob, d_id)
                )
            except Exception:
                pass

        new_verifier = new_f.encrypt(b"vault-ok")
        c.execute(
            "INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
            ("verifier", new_verifier)
        )

        c.execute(
            "INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
            ("kdf_salt", new_salt)
        )

        conn.commit()
        conn.close()

        controller.master_password = new_password
        controller.fernet = new_f

        auto_export_backup(controller.fernet)
        rotate_backups(BACKUP_DIR, BACKUP_KEEP)
        
        set_force_reset_flag(False)

        show_toast(root_window, "✅ Master password changed successfully", "success", duration=3000)

    except Exception as e:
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

    if pw != getattr(controller, 'master_password', None):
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
        
    if dlg_cur.result != controller.master_password:
        show_toast(controller.root_window, "❌ Incorrect master password", toast_type="warning", duration=3000)
        return False

    # 2. FIDO2 Verification
    fido_data = load_fido2_credential(controller.fernet)
    if fido_data:
        try:
            win_id = int(controller.root_window.winId())
        except:
            win_id = None
        try:
            if verify_fido2_credential(fido_data, win_id):
                return True
            else:
                # If FIDO2 failed, check if OTP is available for fallback
                enc_otp = load_security_value("otp_secret")
                if not enc_otp:
                    show_toast(controller.root_window, "❌ Hardware Key verification failed.", toast_type="error", duration=3000)
                    return False
        except Exception:
            enc_otp = load_security_value("otp_secret")
            if not enc_otp:
                show_toast(controller.root_window, "❌ Hardware Key verification failed.", toast_type="error", duration=3000)
                return False

    # 3. 2FA (OTP) Verification (Fallback or Primary)
    enc_otp = load_security_value("otp_secret")
    if enc_otp:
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
                    if count_recovery_codes() == 0:
                        from gui.recovery_ui import auto_regenerate_recovery_codes
                        auto_regenerate_recovery_codes(controller)
                else:
                    show_toast(controller.root_window, "❌ Invalid recovery code", "warning", duration=3000)
                    return False
            elif not verify_otp(otp_secret, otp):
                show_toast(controller.root_window, "❌ Invalid OTP code", "warning", duration=3000)
                return False
        except Exception:
            pass
            
    return True
