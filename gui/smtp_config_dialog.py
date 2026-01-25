import tkinter as tk
from tkinter import ttk, font
import smtplib
import threading
from gui.modern_dialogs import ModernDialog, show_error, show_info, ask_string, ask_otp
from core.database import (
    get_smtp_credentials, set_smtp_credentials, 
    get_alert_email, set_alert_email,
    load_security_value
)
from core.otp import verify_otp
from core.crypto import decrypt_entry

import secrets
from core.mailer import send_verification_email

class NotificationConfigDialog(ModernDialog):
    """
    Primary Dialog: Configure where to send alerts.
    Implements 2-Step Verification for changes.
    """
    def __init__(self, parent, fernet):
        self.fernet = fernet
        super().__init__(parent, "Notification Settings", width=550, height=500)
        
        self.current_email = get_alert_email()
        self.is_authorized = False if self.current_email else True
        
        self._create_ui()

    def _create_ui(self):
        # Header
        tk.Label(
            self.container,
            text="Email Alerts Configuration",
            font=font.Font(family="Segoe UI", size=14, weight="bold"),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg']
        ).pack(anchor="w", pady=(0, 4))
        
        # Section 1: Current Status
        status_frame = tk.Frame(self.container, bg=self.theme_colors['bg_secondary'])
        status_frame.pack(fill="x", pady=(0, 20))
        
        tk.Label(
            status_frame, text="Current Recipient:", 
            font=("Segoe UI", 10, "bold"),
            bg=self.theme_colors['bg_secondary'], fg=self.theme_colors['fg']
        ).pack(anchor="w")
        
        self.curr_val_lbl = tk.Label(
            status_frame, 
            text=self.current_email if self.current_email else "Not Configured",
            font=("Segoe UI", 10),
            bg=self.theme_colors['bg_secondary'], 
            fg=self.theme_colors['fg_secondary']
        )
        self.curr_val_lbl.pack(anchor="w", pady=(0, 8))
        
        # Change/Authorize Button (If email exists)
        if self.current_email:
            self.auth_btn = tk.Button(
                status_frame,
                text="🔄 Change Email (Requires Verification)",
                font=("Segoe UI", 9),
                bg=self.theme_colors['bg_card'],
                fg=self.theme_colors['fg'],
                relief="flat",
                bd=1,
                highlightbackground=self.theme_colors['border'],
                highlightthickness=1,
                command=self._start_old_email_verification,
                cursor="hand2",padx=12, pady=6
            )
            self.auth_btn.pack(anchor="w")
        
        # Section 2: New Email (Hidden until authorized)
        self.new_frame = tk.Frame(self.container, bg=self.theme_colors['bg_secondary'])
        # self.new_frame.pack(fill="x", pady=10) # <--- UPDATED: Don't pack immediately
        
        tk.Label(
            self.new_frame, text="New Recipient Email:", 
            font=("Segoe UI", 10, "bold"),
            bg=self.theme_colors['bg_secondary'], fg=self.theme_colors['fg']
        ).pack(anchor="w", pady=(0, 4))
        
        self.new_email_var = tk.StringVar()
        self.entry = ttk.Entry(self.new_frame, textvariable=self.new_email_var, font=("Segoe UI", 12))
        self.entry.pack(fill="x", pady=(0, 8), ipady=6)
        self.entry.bind("<Return>", lambda e: self._verify_and_save_new())
        
        self.save_btn = tk.Button(
            self.new_frame,
            text="Verify & Save New Email",
            font=("Segoe UI", 10, "bold"),
            bg=self.theme_colors['button_bg'],
            fg=self.theme_colors['button_fg'],
            relief="flat",
            command=self._verify_and_save_new,
            padx=20, pady=8,
            state="normal"
        )
        self.save_btn.pack(fill="x")
        
        # Show immediately ONLY if no email is configured
        if not self.current_email:
            self.new_frame.pack(fill="x", pady=10)

        # Bottom: Advanced Link
        ttk.Separator(self.container, orient="horizontal").pack(fill="x", pady=20)
        
        tk.Button(
            self.container,
            text="⚙️ Configure SMTP Sender (Gmail)",
            font=("Segoe UI", 9),
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg'],
            relief="flat",
            bd=1,
            highlightbackground=self.theme_colors['border'],
            highlightthickness=1,
            command=self._open_smtp_config,
            padx=12, pady=8
        ).pack(fill="x")
        
        tk.Label(
            self.container,
            text="Used for sending security alerts and backups.",
            font=("Segoe UI", 8),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg_secondary']
        ).pack(pady=(2, 0))

    def _start_old_email_verification(self):
        """Step 1: Verify ownership of OLD email"""
        if not self.current_email:
            return
            
        # Check if SMTP works first?
        # Assuming yes.
        
        code = str(secrets.randbelow(1000000)).zfill(6)
        
        # Show loading
        self.auth_btn.config(text="⏳ Sending OTP...", state="disabled")
        
        def send():
            try:
                # Send to OLD email
                send_verification_email(self.current_email, code, self.fernet)
                
                # Ask key in main thread
                self.after(0, lambda: self._prompt_otp_check(code, is_old=True))
            except Exception as e:
                self.after(0, lambda: show_error(self, "Error", f"Failed to send OTP: {e}"))
                self.after(0, lambda: self.auth_btn.config(text="🔄 Change Email", state="normal"))
                
        threading.Thread(target=send, daemon=True).start()

    def _prompt_otp_check(self, real_code, is_old=True, new_email_val=None):
        """Generic OTP prompt wrapper with 3-attempt limit"""
        if hasattr(self, 'auth_btn'):
            self.auth_btn.config(text="🔄 Change Email (Requires Verification)", state="normal")
        
        target = self.current_email if is_old else new_email_val
        msg = f"We sent a 6-digit code to:\n{target}\n\nEnter it below to verify."
        
        max_attempts = 3
        attempts = 0
        
        while attempts < max_attempts:
            user_code = ask_otp(self, "Verify Email", msg, ok_label="Verify Code")
            
            if not user_code:
                return # Cancelled
                
            if user_code.strip() == real_code:
                # ✅ Success
                if is_old:
                    # ✅ Old Verified -> Unlock UI
                    show_info(self, "Verified", "Identity Verified! ✅\nYou can now enter the new email address.")
                    
                    # Reveal New Email Section
                    self.new_frame.pack(fill="x", pady=10)
                    
                    self.auth_btn.pack_forget() # Hide auth button
                    self.curr_val_lbl.config(text=f"{self.current_email} (Verified)", fg="#27ae60")
                    self.entry.focus_set()
                else:
                    # ✅ New Verified -> SAVE
                    set_alert_email(new_email_val)
                    
                    # 🔄 IMMEDIATE BACKUP
                    try:
                        from core.backup import auto_export_backup
                        auto_export_backup(self.fernet)
                    except Exception:
                        pass
                        
                    show_info(self, "Success", f"Email Updated Successfully! 🎉\nNew alerts will go to: {new_email_val}")
                    self.destroy()
                return # Exit success
            else:
                # ❌ Failed
                attempts += 1
                remaining = max_attempts - attempts
                if remaining > 0:
                    show_error(self, "Incorrect Code", f"❌ Invalid Code.\n{remaining} attempts remaining.")
                else:
                    show_error(self, "Failed", "❌ Too many failed attempts. Verification cancelled.")
                    return

    def _verify_and_save_new(self):
        """Step 2: Verify NEW email"""
        new_val = self.new_email_var.get().strip()
        if not new_val:
            show_error(self, "Required", "Please enter valid email.")
            return
            
        code = str(secrets.randbelow(1000000)).zfill(6)
        self.save_btn.config(text="⏳ Sending Verification...", state="disabled")
        
        def send():
            try:
                send_verification_email(new_val, code, self.fernet)
                self.after(0, lambda: self._prompt_otp_check(code, is_old=False, new_email_val=new_val))
            except Exception as e:
                self.after(0, lambda: show_error(self, "Error", f"Failed to send verification to new email: {e}"))
            finally:
                self.after(0, lambda: self.save_btn.config(text="Verify & Save New Email", state="normal"))
                
        threading.Thread(target=send, daemon=True).start()
        
    def _open_smtp_config(self):
        # 🔒 Security Check: Strict 2FA Requirement
        otp_blob = load_security_value("otp_secret")
        
        if not otp_blob:
            show_error(
                self, 
                "Access Denied", 
                "⚠️ Two-Factor Authentication (2FA) must be enabled to access SMTP settings.\n\nPlease enable 2FA in the Security Dashboard first."
            )
            return

        # Prompt for TOTP with Loop
        max_attempts = 3
        attempts = 0
        
        while attempts < max_attempts:
            code = ask_otp(
                self, 
                "Verify Identity", 
                "Enter code from Authenticator App:",
                ok_label="Confirm Identity"
            )
            
            if not code:
                return # Cancelled
                
            # Decrypt secret
            try:
                data = decrypt_entry(self.fernet, otp_blob)
                otp_secret = data.get("otp_secret")
                if not otp_secret:
                    raise ValueError("Empty secret")
            except Exception as e:
                show_error(self, "Error", f"Failed to decrypt 2FA check: {e}")
                return

            if verify_otp(otp_secret, code):
                # ✅ Verified - Open Dialog
                dlg = SmtpConfigDialog(self, self.fernet)
                self.wait_window(dlg)
                return # Done
            else:
                attempts += 1
                remaining = max_attempts - attempts
                if remaining > 0:
                    show_error(self, "Invalid Code", f"❌ Invalid 2FA Code.\n{remaining} attempts remaining.")
                else:
                    show_error(self, "Access Denied", "❌ Too many failed attempts.")
                    return


class SmtpConfigDialog(ModernDialog):
    """
    Secondary Dialog: Configure the Sender (SMTP) credentials.
    Access via NotificationConfigDialog.
    """
    
    def __init__(self, parent, fernet):
        self.fernet = fernet
        super().__init__(parent, "Configure Sender (SMTP)", width=600, height=580)
        
        # Header
        header_lbl = tk.Label(
            self.container,
            text="Setup Sender Account",
            font=font.Font(family="Segoe UI", size=14, weight="bold"),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg']
        )
        header_lbl.pack(anchor="w", pady=(0, 4))
        
        desc_lbl = tk.Label(
            self.container,
            text="This account will be used to SEND emails.\nRequires Gmail App Password.",
            font=font.Font(family="Segoe UI", size=10),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg_secondary'],
            justify="left"
        )
        desc_lbl.pack(anchor="w", pady=(0, 20))
        
        # Form Frame
        form_frame = tk.Frame(self.container, bg=self.theme_colors['bg_secondary'])
        form_frame.pack(fill="x", pady=(0, 20))
        
        # Sender Email
        tk.Label(
            form_frame, text="Gmail Address (Sender):", 
            font=("Segoe UI", 10, "bold"),
            bg=self.theme_colors['bg_secondary'], fg=self.theme_colors['fg']
        ).pack(anchor="w", pady=(0, 4))
        
        self.email_var = tk.StringVar()
        self.email_entry = ttk.Entry(form_frame, textvariable=self.email_var, font=("Segoe UI", 10))
        self.email_entry.pack(fill="x", pady=(0, 12))
        
        # App Password
        tk.Label(
            form_frame, text="App Password (16 chars):", 
            font=("Segoe UI", 10, "bold"),
            bg=self.theme_colors['bg_secondary'], fg=self.theme_colors['fg']
        ).pack(anchor="w", pady=(0, 4))
        
        self.pwd_var = tk.StringVar()
        pwd_frame = ttk.Frame(form_frame)
        pwd_frame.pack(fill="x", pady=(0, 12))
        
        # Toggle Button
        self.show_pwd = False
        self.toggle_btn = tk.Button(
            pwd_frame, text="👁", font=("Segoe UI", 12),
            bg=self.theme_colors['bg_secondary'], fg=self.theme_colors['fg'],
            relief="flat", bd=0, cursor="hand2", command=self._toggle_password
        )
        self.toggle_btn.pack(side="right", padx=(4, 0))

        self.pwd_entry = ttk.Entry(
            pwd_frame, textvariable=self.pwd_var, font=("Segoe UI", 10), show="●"
        )
        self.pwd_entry.pack(side="left", fill="x", expand=True)

        # 🔒 Security Note
        tk.Label(
            form_frame,
            text="🔒 App passwords are stored encrypted and never emailed.",
            font=("Segoe UI", 8),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg_secondary'],
            anchor="w"
        ).pack(fill="x", pady=(4, 0))

        # Load existing
        curr_user, curr_pass = get_smtp_credentials(self.fernet)
        if curr_user: self.email_var.set(curr_user)
        if curr_pass: self.pwd_var.set(curr_pass)
        
        # Status
        self.status_lbl = tk.Label(
            self.container, text="", font=("Segoe UI", 9),
            bg=self.theme_colors['bg_secondary'], fg=self.theme_colors['fg_secondary']
        )
        self.status_lbl.pack(pady=(0, 10))
        
        # Buttons
        btn_frame = tk.Frame(self.container, bg=self.theme_colors['bg_secondary'])
        btn_frame.pack(side="bottom", fill="x")
        
        self.test_btn = tk.Button(
            btn_frame, text="Test Connection (Verify Login)",
            font=("Segoe UI", 10), bg=self.theme_colors['bg_card'], fg=self.theme_colors['fg'],
            relief="flat", bd=1, highlightthickness=1,
            command=self._test_connection, padx=16, pady=8
        )
        self.test_btn.pack(side="left")
        
        self.save_btn = tk.Button(
            btn_frame, text="Save Sender",
            font=("Segoe UI", 10, "bold"), bg=self.theme_colors['button_bg'], fg=self.theme_colors['button_fg'],
            relief="flat", command=self._save, padx=20, pady=8
        )
        self.save_btn.pack(side="right")
        
        tk.Button(
            btn_frame, text="Close", font=("Segoe UI", 10),
            bg=self.theme_colors['bg_secondary'], fg=self.theme_colors['fg'],
            relief="flat", command=self.destroy, padx=12, pady=8
        ).pack(side="right", padx=8)

    def _toggle_password(self):
        self.show_pwd = not self.show_pwd
        if self.show_pwd:
            self.pwd_entry.config(show="")
            self.toggle_btn.config(text="🙈", fg=self.theme_colors['button_bg'])
        else:
            self.pwd_entry.config(show="●")
            self.toggle_btn.config(text="👁", fg=self.theme_colors['fg'])

    def _test_connection(self):
        email = self.email_var.get().strip()
        pwd = self.pwd_var.get().strip().replace(" ", "")
        
        if not email or not pwd:
            self.status_lbl.config(text="⚠️ Enter credentials first", fg="#f39c12")
            return
            
        self.status_lbl.config(text="⏳ Verifying Login...", fg=self.theme_colors['fg'])
        self.test_btn.config(state="disabled")
        
        def run_test():
            try:
                server = smtplib.SMTP("smtp.gmail.com", 587)
                server.starttls()
                server.login(email, pwd)
                server.quit()
                self._update_status("✅ Login Successful! Account is ready.", "#27ae60")
            except Exception as e:
                err_msg = str(e)
                if "535" in err_msg:
                     self._update_status("❌ Auth Failed! Check App Password.", "#e74c3c")
                else:
                     self._update_status(f"❌ Failed: {err_msg[:30]}...", "#e74c3c")
            finally:
                self.after(0, lambda: self.test_btn.config(state="normal"))
                
        threading.Thread(target=run_test, daemon=True).start()
        
    def _update_status(self, text, color):
        self.after(0, lambda: self.status_lbl.config(text=text, fg=color))

    def _save(self):
        email = self.email_var.get().strip()
        pwd = self.pwd_var.get().strip().replace(" ", "")
        
        if not email or not pwd:
            show_error(self, "Required", "Email & Password required")
            return
            
        set_smtp_credentials(email, pwd, self.fernet)
        
        # 🔄 IMMEDIATE BACKUP (Persistence)
        try:
            from core.backup import auto_export_backup
            auto_export_backup(self.fernet)
        except Exception as e:
            print(f"Backup trigger failed: {e}")
            
        show_info(self, "Saved", "Sender Account Saved!\nBackup updated.", ok_label="Done")
        self.destroy()
