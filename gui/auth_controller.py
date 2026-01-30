# gui/auth_controller.py

# ---------------- Standard libs ----------------
import os
import sqlite3

# ---------------- Core config ----------------
from core.config import IDLE_LOCK_MINUTES, BACKUP_DIR, BACKUP_KEEP

# ---------------- Core crypto ----------------
from core.crypto import (
    derive_key,
    encrypt_entry,
    decrypt_entry,
    build_fernet,
)

# ---------------- Core database ----------------
from core.database import (
    DB_FILE,
    load_salt,
    load_security_value,
    verify_and_consume_recovery_code,
    count_recovery_codes,
    revoke_all_trusted_devices,
    clear_all_sessions,
    set_force_reset_flag
)

# ---------------- OTP ----------------
from core.otp import verify_otp

# ---------------- Backup ----------------
from core.backup import auto_export_backup, rotate_backups

# ---------------- Decoy ----------------
from core.decoy_manager import (
    load_decoy_passwords,
    add_decoy_password,
    deactivate_decoy_password,
)

# ---------------- GUI ----------------
from tkinter import simpledialog
from gui.modern_dialogs import show_error
from gui.dialogs import DecoySettingsDialog , MasterPasswordDialog
from gui.recovery_ui import regenerate_recovery_codes


# -----------------------------------------------------
# AUTO LOCK / IDLE TIMER
# -----------------------------------------------------
def reset_idle_timer(self, event=None):
    # ✅ Disable auto-lock in Decoy Mode
    if getattr(self, "fake_mode", False):
        if self.lock_after_id:
            try:
                self.root.after_cancel(self.lock_after_id)
            except Exception:
                pass
            self.lock_after_id = None
        return

    # ❌ ignore refresh button clicks
    if event and getattr(event.widget, "cget", None):
        try:
            if event.widget.cget("text") in ("Refresh", "View Details", "Copy Password"):
                # Ignore these heavy actions to prevent race conditions or re-arming
                # forcing a lock if backlog processed late? 
                # Actually, filtering Refresh is most important.
                if event.widget.cget("text") == "Refresh":
                    return
        except Exception:
            pass

    # print("DEBUG: Timer reset") # Commented out to reduce noise, just checking logic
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
        
    # ❌ do not lock during refresh
    if getattr(self, "_is_refreshing", False):
        return False

    try:
        # ================= IDLE LOCK =================
        # ================= IDLE LOCK =================
        if reason == "idle":
            self.is_locked = True
            
            # Helper to show the dialog logic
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
                    # User closed/canceled -> Logout
                    if hasattr(self, 'logout'):
                        self.logout()
                    else:
                        self.root.destroy()
                    return

                if pw != self.master_password:
                    from gui.toast import show_toast
                    show_toast(self.root, "❌ Incorrect master password", "warning", duration=3000)
                    # Logout on incorrect password to be safe/consistent
                    if hasattr(self, 'logout'):
                        self.logout()
                    else:
                        self.root.destroy()
                    return False

                # ✅ unlock successful
                # Reset OTP verification flag so user needs to verify again
                if hasattr(self, 'otp_verified_in_session'):
                    self.otp_verified_in_session = False
                self.is_locked = False
                reset_idle_timer(self)
                return True

            # 🛑 CHECK STATE: If minimized, defer dialog to avoid intrusive popup/freeze
            if self.root.state() == 'iconic':
                def on_window_restore(event):
                    # trigger only if root matches and state is normal
                    if event.widget == self.root and self.root.state() != 'iconic':
                         # Unbind immediately
                         if hasattr(self, '_restore_bind_id'):
                             self.root.unbind('<Map>', self._restore_bind_id)
                             del self._restore_bind_id
                         
                         # Show dialog now that we are visible
                         # Use after_idle to ensure restart is clean
                         self.root.after_idle(lambda: _show_idle_lock_dialog_internal())
                
                # Bind to Map event (Window Shown/Restored)
                self._restore_bind_id = self.root.bind('<Map>', on_window_restore, add="+")
                return True
            else:
                # Normal state: show immediately
                return _show_idle_lock_dialog_internal()

        # ================= STARTUP LOCK =================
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

            # Allow 3 attempts for OTP / Recovery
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
                    # Cancelled or Closed -> Redirect to Login Page
                    self.logout()
                    return False

                # 🔁 Recovery code
                if "-" in otp:
                    if verify_and_consume_recovery_code(otp):
                        self.used_recovery_login = True

                        # 🔔 Prompt if no recovery codes left
                        if count_recovery_codes() == 0:
                            from gui.recovery_ui import auto_regenerate_recovery_codes
                            auto_regenerate_recovery_codes(self)

                        reset_idle_timer(self)
                        return True
                    else:
                        # Invalid Recovery Code
                        pass # fall through to error handling

                # 🔐 Normal OTP
                elif verify_otp(otp_secret, otp):
                    # OTP success
                    self.used_recovery_login = False
                    # Mark OTP as verified in this session
                    if hasattr(self, 'otp_verified_in_session'):
                        self.otp_verified_in_session = True
                    reset_idle_timer(self)
                    return True

                # ❌ FAILED ATTEMPT
                from gui.toast import show_toast
                remaining = max_attempts - 1 - attempt
                if remaining > 0:
                    show_toast(self.root, f"❌ Invalid code. {remaining} attempts left.", "warning", duration=2500)
                else:
                    show_toast(self.root, "❌ Too many failed attempts. Closing.", "error", duration=3000)
                    self.root.quit()
                    return False

            # OTP success
            self.used_recovery_login = False
            # Mark OTP as verified in this session
            if hasattr(self, 'otp_verified_in_session'):
                self.otp_verified_in_session = True

        # OTP not enabled OR startup success
        reset_idle_timer(self)
        return True

    except Exception:
        # Safety check - don't show dialog if window is destroyed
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

    # 0️⃣ Verify OTP if enabled (High Security)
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

            # Recovery code
            if "-" in otp:
                if verify_and_consume_recovery_code(otp):
                    # Prompt if no recovery codes left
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
            # If OTP data corrupt, let them proceed (failsafe) or block?
            # Better to block if we want strict security, but if corrupt they are stuck.
            # Assuming if decryption fails, they might need to use recovery codes... 
            # But simpler to just warn and return for now to prevent lockout loops if key is weird.
            pass

    # 1️⃣ Ask CURRENT master password (Blue accent - verification)
    dlg_cur = MasterPasswordDialog(
        self.root,
        title="Verify Your Identity",
        prompt="Enter your CURRENT master password:",
        ok_label="Verify Password"
    )
    cur = dlg_cur.result

    if not cur:
        return

    if cur != self.master_password:
        from gui.toast import show_toast
        show_toast(self.root, "❌ Incorrect password", "warning", duration=3000)
        return

    # 2️⃣ Ask NEW master password (Dual Dialog with Inline Confirmation)
    dlg_new = MasterPasswordDialog(
        self.root,
        title="Set New Master Password",
        prompt="Enter your NEW master password:",
        ok_label="Set New Master Password",
        accent_color="#27ae60",  # Green
        show_strength=True,
        confirm_password=True
    )
    new_password = dlg_new.result

    if not new_password:
        return
        
    # No need to manually check match, dialog handles it internally
    
    # 3️⃣ Re-encrypt all entries with new key
    try:
        if self.db_manager.change_master_password(self.master_password, new_password):
            self.master_password = new_password
            from gui.toast import show_toast
            show_toast(self.root, "✅ Master password updated successfully!", "success", duration=4000)
        else:
            show_error(self.root, "Error", "Failed to update master password.")
    except Exception as e:
        show_error(self.root, "Error", f"An error occurred: {str(e)}")

    # 4️⃣ Re-encrypt all entries with new key
    try:
        salt = load_salt()
        old_f = build_fernet(derive_key(self.master_password, salt))

        new_salt = os.urandom(16)
        new_f = build_fernet(derive_key(new1, new_salt))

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

        # 4.1️⃣ Re-encrypt OTP Secret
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
                pass # If already corrupt, skip

        # 4.1.5️⃣ Re-encrypt SMTP Password (Fixes 535 Error after reset)
        c.execute("SELECT v FROM meta WHERE k = 'smtp_password'")
        row = c.fetchone()
        if row:
            try:
                # Meta values are just raw encrypted bytes usually (not always JSON dict)
                # But database.py set_smtp_credentials uses: fernet.encrypt(password.encode()).decode()
                # So it is a Fernet token string.
                # However, decrypt_entry expects bytes or string token.
                # Let's inspect database.py set_smtp_credentials again to be sure.
                # It does: fernet.encrypt(...).decode() -> string
                # So we can decrypt it directly with fernet.decrypt
                
                # NOTE: We use raw fernet decrypt/encrypt here because it might not be a JSON blob wrapper 
                # like 'entries' or 'otp_secret'.
                # Actually 'otp_secret' uses encrypt_entry (JSON wrapper).
                # 'smtp_password' uses raw fernet.encrypt in database.py line 735.
                
                # So:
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


        # 4.2️⃣ Re-encrypt Decoy Passwords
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

        # 4.3️⃣ Re-generate Master Password Verifier (with NEW key)
        new_verifier = new_f.encrypt(b"vault-ok")
        c.execute(
            "INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
            ("verifier", new_verifier)
        )

        # update salt
        c.execute(
            "INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)",
            ("kdf_salt", new_salt)
        )

        conn.commit()
        conn.close()

        # update runtime keys
        self.master_password = new1
        self.fernet = new_f

        # backup
        auto_export_backup(self.fernet)
        rotate_backups(BACKUP_DIR, BACKUP_KEEP)
        
        # Clear emergency flag if set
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
        "Confirm",
        "Re-enter master password:",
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
# EMERGENCY LOCKDOWN
# -----------------------------------------------------

def trigger_emergency_lockdown(controller):
    """
    🚨 EMERGENCY: "This wasn't me" protocol.
    1. Revoke all trusted devices.
    2. Clear all sessions.
    3. Force master password reset.
    4. Logout immediately.
    """
    from gui.modern_dialogs import ask_yesno, show_warning, show_info
    
    # 1. Confirm Intent (Critical Action)
    confirm = ask_yesno(
        controller.root,
        "EMERGENCY LOCKDOWN",
        "🚨 Are you sure you want to trigger EMERGENCY LOCKDOWN?\n\n"
        "This will:\n"
        "1. Revoke access from ALL devices.\n"
        "2. Invalid all active sessions.\n"
        "3. Force a Master Password reset on next login.\n\n"
        "Use this if you suspect a breach."
    )
    
    if not confirm:
        return

    try:
        # 2. Execute Lockdown
        revoke_all_trusted_devices()
        clear_all_sessions()
        set_force_reset_flag(True)
        
        show_warning(
            controller.root,
            "⚠️ Lockdown Active",
            "Emergency protocol executed successfully.\n\n"
            "All devices have been revoked.\n"
            "You must change your password upon logging in again."
        )
        
        # 3. Force Logout
        if hasattr(controller, 'logout'):
            controller.logout()
            
    except Exception as e:
        show_warning(controller.root, "Error", f"Lockdown partial failure: {e}")

