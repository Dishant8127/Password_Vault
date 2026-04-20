import os
import sqlite3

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
    set_force_reset_flag
)

from core.otp import verify_otp

from core.backup import auto_export_backup, rotate_backups

from core.decoy_manager import (
    load_decoy_passwords,
    add_decoy_password,
    deactivate_decoy_password,
)

from tkinter import simpledialog
from gui.modern_dialogs import show_error
from gui.dialogs import DecoySettingsDialog , MasterPasswordDialog
from gui.recovery_ui import regenerate_recovery_codes


# -----------------------------------------------------
# AUTO LOCK / IDLE TIMER
# -----------------------------------------------------
def reset_idle_timer(self, event=None):
    if getattr(self, "fake_mode", False):
        if self.lock_after_id:
            try:
                self.root.after_cancel(self.lock_after_id)
            except Exception:
                pass
            self.lock_after_id = None
        return

    if event and getattr(event.widget, "cget", None):
        try:
            if event.widget.cget("text") in ("Refresh", "View Details", "Copy Password"):
                if event.widget.cget("text") == "Refresh":
                    return
        except Exception:
            pass
    if self.lock_after_id:
        try:
            self.root.after_cancel(self.lock_after_id)
        except Exception:
            pass

    self.lock_after_id = None
    if self.idle_ms > 0:
        self.lock_after_id = self.root.after(
            self.idle_ms,
            lambda: lock_vault(self, reason="idle")
        )


# -----------------------------------------------------
# LOCK / AUTH FLOW (OTP + RECOVERY)
# -----------------------------------------------------

def lock_vault(self, reason="startup"):
    """
    reason:
      - "startup" → full authentication (OTP / Recovery)
      - "idle"    → master password ONLY
    """
    if getattr(self, "is_locked", False):
        return True
        
    if getattr(self, "_is_refreshing", False):
        return False

    try:
        if reason == "idle":
            self.is_locked = True
            # Reset nav state so post-unlock navigation is not blocked
            self.current_view_name = None
            self._nav_in_progress = False
            
            def _show_idle_lock_dialog_internal():
                from gui.modern_dialogs import ask_string
                pw = ask_string(
                    self.root,
                    "Vault Locked",
                    "🔐 Vault locked due to inactivity.",
                    password=True,
                    allow_empty=False,
                    ok_label="Unlock Vault"
                )

                if pw is None:
                    if hasattr(self, 'logout'):
                        self.logout()
                    else:
                        self.root.destroy()
                    return

                if pw != self.master_password:
                    from gui.toast import show_toast
                    show_toast(self.root, "❌ Incorrect master password", "warning", duration=3000)
                    if hasattr(self, 'logout'):
                        self.logout()
                    else:
                        self.root.destroy()
                    return False

                if hasattr(self, 'otp_verified_in_session'):
                    self.otp_verified_in_session = False
                self.is_locked = False
                reset_idle_timer(self)
                return True

            if self.root.state() == 'iconic':
                def on_window_restore(event):
                    if event.widget == self.root and self.root.state() != 'iconic':
                         if hasattr(self, '_restore_bind_id'):
                             self.root.unbind('<Map>', self._restore_bind_id)
                             del self._restore_bind_id
                         
                         self.root.after_idle(lambda: _show_idle_lock_dialog_internal())
                
                self._restore_bind_id = self.root.bind('<Map>', on_window_restore, add="+")
                return True
            else:
                return _show_idle_lock_dialog_internal()

        enc_otp = load_security_value("otp_secret")

        if enc_otp and not self.fake_mode:
            try:
                data = decrypt_entry(self.fernet, enc_otp)
                otp_secret = data.get("otp_secret")
            except Exception:
                from gui.toast import show_toast
                show_toast(self.root, "⚠️ OTP Data Corrupted (Resetting 2FA)", "warning", duration=4000)
                reset_idle_timer(self)
                return True

            max_attempts = 3
            for attempt in range(max_attempts):
                from gui.modern_dialogs import ModernOTPDialog
                
                msg = "Enter 6-digit OTP or Recovery Code:"
                if attempt > 0:
                    msg += f"\n(Attempt {attempt + 1}/{max_attempts})"

                otp_dlg = ModernOTPDialog(
                    self.root,
                    "Authentication Required",
                    msg
                )
                self.root.wait_window(otp_dlg)
                otp = otp_dlg.result

                if not otp:
                    self.logout()
                    return False

                if "-" in otp:
                    if verify_and_consume_recovery_code(otp):
                        self.used_recovery_login = True

                        if count_recovery_codes() == 0:
                            from gui.recovery_ui import auto_regenerate_recovery_codes
                            auto_regenerate_recovery_codes(self)

                        reset_idle_timer(self)
                        return True
                    else:
                        pass

                elif verify_otp(otp_secret, otp):
                    self.used_recovery_login = False
                    if hasattr(self, 'otp_verified_in_session'):
                        self.otp_verified_in_session = True
                    reset_idle_timer(self)
                    return True

                from gui.toast import show_toast
                remaining = max_attempts - 1 - attempt
                if remaining > 0:
                    show_toast(self.root, f"❌ Invalid code. {remaining} attempts left.", "warning", duration=2500)
                else:
                    show_toast(self.root, "❌ Too many failed attempts. Closing.", "error", duration=3000)
                    self.root.quit()
                    return False

            self.used_recovery_login = False
            if hasattr(self, 'otp_verified_in_session'):
                self.otp_verified_in_session = True

        reset_idle_timer(self)
        return True

    except Exception:
        try:
            if self.root.winfo_exists():
                show_error(
                    self.root,
                    "Authentication Failed",
                    "Unable to verify authentication."
                )
        except:
            pass
        try:
            self.root.quit()
        except:
            pass



# -----------------------------------------------------
# MASTER PASSWORD CHANGE
# -----------------------------------------------------

def change_master_password(self):
    if self.fake_mode:
        return

    enc_otp = load_security_value("otp_secret")
    if enc_otp:
        try:
            data = decrypt_entry(self.fernet, enc_otp)
            otp_secret = data.get("otp_secret")

            from gui.modern_dialogs import ModernOTPDialog
            otp_dlg = ModernOTPDialog(
                self.root,
                "Authentication Required",
                "Enter 6-digit OTP to change Master Password:"
            )
            self.root.wait_window(otp_dlg)
            otp = otp_dlg.result

            if not otp:
                return

            if "-" in otp:
                if verify_and_consume_recovery_code(otp):
                    if count_recovery_codes() == 0:
                        from gui.recovery_ui import auto_regenerate_recovery_codes
                        auto_regenerate_recovery_codes(self)
                else:
                    from gui.toast import show_toast
                    show_toast(self.root, "❌ Invalid recovery code", "warning", duration=3000)
                    return
            
            # Normal OTP
            elif not verify_otp(otp_secret, otp):
                from gui.toast import show_toast
                show_toast(self.root, "❌ Invalid OTP", "warning", duration=3000)
                return

        except Exception:
            pass

    dlg_cur = MasterPasswordDialog(
        self.root,
        title="Verify Your Identity",
        prompt="Enter your current master password:",
        ok_label="Verify Password"
    )
    cur = dlg_cur.result

    if not cur:
        return

    if cur != self.master_password:
        from gui.toast import show_toast
        show_toast(self.root, "❌ Incorrect password", "warning", duration=3000)
        return

    dlg_new = MasterPasswordDialog(
        self.root,
        title="Set New Master Password",
        prompt="Enter your new master password:",
        ok_label="Set New Master Password",
        accent_color="#27ae60",  # Green
        show_strength=True,
        confirm_password=True
    )
    new_password = dlg_new.result

    if not new_password:
        return
        
    try:
        salt = load_salt()
        old_f = build_fernet(derive_key(self.master_password, salt))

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

        self.master_password = new_password
        self.fernet = new_f

        auto_export_backup(self.fernet)
        rotate_backups(BACKUP_DIR, BACKUP_KEEP)
        
        set_force_reset_flag(False)

        from gui.toast import show_toast
        show_toast(self.root, "✅ Master password changed successfully", "success", duration=3000)

    except Exception as e:
        from gui.toast import show_toast
        show_toast(self.root, "❌ Something went wrong. Please try again.", "warning", duration=4000)

# -----------------------------------------------------
# DECOY SETTINGS
# -----------------------------------------------------
def open_decoy_settings(self):
    from gui.modern_dialogs import ask_string
    from gui.toast import show_toast
    
    pw = ask_string(
        self.root,
        "Verify Master Password",
        "Re-enter your master password to continue:",
        password=True,
        ok_label="Verify Master Password"
    )

    if pw is None:
        return

    if pw != self.master_password:
        show_toast(self.root, "❌ Incorrect master password", toast_type="warning", duration=3000)
        return

    current = load_decoy_passwords(self.fernet)
    dlg = DecoySettingsDialog(self.root, current)

    if not dlg.result:
        return

    new_list = dlg.result

    for old in current:
        if old not in new_list:
            deactivate_decoy_password(self.fernet, old)

    for new in new_list:
        if new not in current:
            add_decoy_password(self.fernet, new)

    show_toast(self.root, "✅ Decoy passwords updated successfully", toast_type="success", duration=3000)


# -----------------------------------------------------
# IDENTITY VERIFICATION (FOR SENSITIVE ACTIONS)
# -----------------------------------------------------
def verify_user_identity(self, action_name="continue"):
    """
    Prompts the user to re-verify their Master Password and 2FA (if enabled)
    before allowing a highly sensitive action like importing/exporting backups.
    """
    if getattr(self, "fake_mode", False):
        return True

    from gui.dialogs import MasterPasswordDialog
    from gui.toast import show_toast

    # 1. Master Password Verification
    dlg_cur = MasterPasswordDialog(
        self.root,
        title="Verify Your Identity",
        prompt=f"Enter master password to {action_name}:",
        ok_label="Verify"
    )

    if not dlg_cur.result:
        return False
        
    if dlg_cur.result != self.master_password:
        show_toast(self.root, "❌ Incorrect master password", toast_type="warning", duration=3000)
        return False

    # 2. 2FA (OTP) Verification
    enc_otp = load_security_value("otp_secret")
    if enc_otp:
        try:
            data = decrypt_entry(self.fernet, enc_otp)
            otp_secret = data.get("otp_secret")

            from gui.modern_dialogs import ModernOTPDialog
            otp_dlg = ModernOTPDialog(
                self.root,
                "Authentication Required",
                f"Enter 6-digit OTP to {action_name}:"
            )
            self.root.wait_window(otp_dlg)
            otp = otp_dlg.result

            if not otp:
                return False

            if "-" in otp:
                if verify_and_consume_recovery_code(otp):
                    if count_recovery_codes() == 0:
                        from gui.recovery_ui import auto_regenerate_recovery_codes
                        auto_regenerate_recovery_codes(self)
                else:
                    show_toast(self.root, "❌ Invalid recovery code", "warning", duration=3000)
                    return False
            elif not verify_otp(otp_secret, otp):
                show_toast(self.root, "❌ Invalid OTP code", "warning", duration=3000)
                return False
        except Exception:
            pass
            
    return True
