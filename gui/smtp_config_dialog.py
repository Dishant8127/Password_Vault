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
        super().__init__(parent, "Notification Settings", width=550, height=480) # Increased height
        
        self.current_email = get_alert_email()
        self.is_authorized = False if self.current_email else True
        
        self._create_ui()

    def _create_ui(self):
        tk.Label(
            self.container,
            text="Email Alerts Configuration",
            font=font.Font(family="Segoe UI", size=14, weight="bold"),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg']
        ).pack(anchor="w", pady=(0, 4))
        
        status_frame = tk.Frame(self.container, bg=self.theme_colors['bg_secondary'])
        status_frame.pack(fill="x", pady=(0, 20))
        
        tk.Label(
            status_frame, text="Current Recipient:", 
            font=("Segoe UI", 10, "bold"),
            bg=self.theme_colors['bg_secondary'], fg=self.theme_colors['fg']
        ).pack(anchor="w")
        
        is_configured = bool(self.current_email)
        status_text  = f"● {self.current_email}" if is_configured else "● Not Configured"
        status_color = "#27ae60" if is_configured else "#e74c3c"
        
        self.curr_val_lbl = tk.Label(
            status_frame, 
            text=status_text,
            font=("Segoe UI", 10, "bold"),
            bg=self.theme_colors['bg_secondary'], 
            fg=status_color
        )
        self.curr_val_lbl.pack(anchor="w", pady=(0, 8))
        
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
        
        self.new_frame = tk.Frame(self.container, bg=self.theme_colors['bg_secondary'])
        
        tk.Label(
            self.new_frame, text="New Recipient Email:", 
            font=("Segoe UI", 10, "bold"),
            bg=self.theme_colors['bg_secondary'], fg=self.theme_colors['fg']
        ).pack(anchor="w", pady=(0, 4))
        
        self.new_email_var = tk.StringVar()
        entry_frame = tk.Frame(
            self.new_frame, bg=self.theme_colors['entry_bg'],
            highlightthickness=1, highlightbackground=self.theme_colors['border'], bd=0
        )
        entry_frame.pack(fill="x", pady=(0, 8))
        
        self.entry = tk.Entry(
            entry_frame, textvariable=self.new_email_var,
            font=("Segoe UI", 11),
            bg=self.theme_colors['entry_bg'], fg=self.theme_colors['fg'],
            insertbackground=self.theme_colors['fg'],
            relief="flat", highlightthickness=0
        )
        self.entry.pack(fill="x", expand=True, padx=10, ipady=8)
        
        # Placeholder
        PLACEHOLDER = "e.g. user@gmail.com"
        self.entry.insert(0, PLACEHOLDER)
        self.entry.config(fg=self.theme_colors['fg_secondary'])
        def _on_focus_in(e):
            if self.new_email_var.get() == PLACEHOLDER:
                self.entry.delete(0, "end")
                self.entry.config(fg=self.theme_colors['fg'])
            entry_frame.config(highlightbackground=self.theme_colors.get('button_bg', '#00BCD4'), highlightthickness=1) # Thin focus border
        def _on_focus_out(e):
            if not self.new_email_var.get():
                self.entry.insert(0, PLACEHOLDER)
                self.entry.config(fg=self.theme_colors['fg_secondary'])
            entry_frame.config(highlightbackground=self.theme_colors['border'], highlightthickness=1)
        self.entry.bind("<FocusIn>", _on_focus_in)
        self.entry.bind("<FocusOut>", _on_focus_out)
        self.entry.bind("<Return>", lambda e: self._verify_and_save_new())
        
        from gui.components.buttons import ModernButton
        self.save_btn = ModernButton(
            self.new_frame,
            text="Verify & Save New Email",
            command=self._verify_and_save_new,
            bg_color=self.theme_colors['button_bg'],
            hover_color=self.theme_colors['button_hover'],
            fg_color="#ffffff",
            width=280,
            height=45
        )
        self.save_btn.pack(pady=10)
        
        if not self.current_email:
            self.new_frame.pack(fill="x", pady=10)

        ttk.Separator(self.container, orient="horizontal").pack(fill="x", pady=20)
        
        from gui.components.buttons import ModernButton
        smtp_btn = ModernButton(
            self.container,
            text="⚙️ Configure SMTP Sender (Gmail)",
            command=self._open_smtp_config,
            bg_color="#333333" if self.theme_colors.get('bg') == "#121212" else "#e2e6ea",
            hover_color="#4d4d4d" if self.theme_colors.get('bg') == "#121212" else "#dae0e5",
            fg_color=self.theme_colors['fg'],
            width=320,
            height=45
        )
        smtp_btn.pack(pady=(10, 0))
        
        tk.Label(
            self.container,
            text="Used for sending security alerts and backups.",
            font=("Segoe UI", 9, "italic"),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg_secondary']
        ).pack(pady=(6, 20)) # Added bottom padding to prevent clipping

    def _start_old_email_verification(self):
        """Step 1: Verify ownership of OLD email"""
        if not self.current_email:
            return
            
        code = str(secrets.randbelow(1000000)).zfill(6)
        
        self.auth_btn.config(text="⏳ Sending OTP...", state="disabled")
        
        def send():
            try:
                send_verification_email(self.current_email, code, self.fernet)
                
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
                return 
                
            if user_code.strip() == real_code:
                if is_old:
                    show_info(self, "Verified", "Identity Verified! ✅\nYou can now enter the new email address.")
                    
                    self.new_frame.pack(fill="x", pady=10)
                    
                    self.auth_btn.pack_forget() 
                    self.curr_val_lbl.config(text=f"{self.current_email} (Verified)", fg="#27ae60")
                    self.entry.focus_set()
                else:
                    set_alert_email(new_email_val)
                    
                    try:
                        from core.backup import auto_export_backup
                        auto_export_backup(self.fernet)
                    except Exception:
                        pass
                        
                    show_info(self, "Success", f"Email Updated Successfully! 🎉\nNew alerts will go to: {new_email_val}")
                    self.destroy()
                return 
            else:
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
        self.save_btn.config_text("⏳ Sending Verification...")
        self.save_btn.set_state("disabled")
        
        def send():
            try:
                send_verification_email(new_val, code, self.fernet)
                self.after(0, lambda: self._prompt_otp_check(code, is_old=False, new_email_val=new_val))
            except Exception as e:
                self.after(0, lambda: show_error(self, "Error", f"Failed to send verification to new email: {e}"))
            finally:
                self.after(0, lambda: [self.save_btn.config_text("Verify & Save New Email"), self.save_btn.set_state("normal")])
                
        threading.Thread(target=send, daemon=True).start()
        
    def _open_smtp_config(self):
        otp_blob = load_security_value("otp_secret")
        
        if not otp_blob:
            show_error(
                self, 
                "Access Denied", 
                "⚠️ Two-Factor Authentication (2FA) must be enabled to access SMTP settings.\n\nPlease enable 2FA in the Security Dashboard first."
            )
            return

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
                return 
                
            try:
                data = decrypt_entry(self.fernet, otp_blob)
                otp_secret = data.get("otp_secret")
                if not otp_secret:
                    raise ValueError("Empty secret")
            except Exception as e:
                show_error(self, "Error", f"Failed to decrypt 2FA check: {e}")
                return

            if verify_otp(otp_secret, code):
                dlg = SmtpConfigDialog(self, self.fernet)
                self.wait_window(dlg)
                return 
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
        super().__init__(parent, "Configure Sender (SMTP)", width=600, height=520) # Increased height
        
        header_lbl = tk.Label(
            self.container,
            text="Setup Sender Account",
            font=font.Font(family="Segoe UI", size=14, weight="bold"),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg']
        )
        header_lbl.pack(anchor="w", pady=(0, 4))
        
        is_dark = self.theme_colors.get('bg') == "#121212"
        info_bg  = "#1a3a5a" if is_dark else "#e8f4fd"
        info_fg  = "#5dade2" if is_dark else "#2471a3"
        info_frame = tk.Frame(self.container, bg=info_bg, padx=10, pady=6)
        info_frame.pack(fill="x", pady=(0, 16))
        tk.Label(
            info_frame,
            text="ℹ  This account will be used to send security alert emails.\n    Requires a Gmail App Password — not your regular password.",
            font=font.Font(family="Segoe UI", size=9),
            bg=info_bg, fg=info_fg,
            justify="left", anchor="w"
        ).pack(fill="x")
        
        form_frame = tk.Frame(self.container, bg=self.theme_colors['bg_secondary'])
        form_frame.pack(fill="x", pady=(0, 20))
        
        tk.Label(
            form_frame, text="Gmail Address (Sender):", 
            font=("Segoe UI", 10, "bold"),
            bg=self.theme_colors['bg_secondary'], fg=self.theme_colors['fg']
        ).pack(anchor="w", pady=(0, 4))
        
        self.email_var = tk.StringVar()
        email_frame = tk.Frame(
            form_frame, bg=self.theme_colors['entry_bg'],
            highlightthickness=1, highlightbackground=self.theme_colors['border'], bd=0
        )
        email_frame.pack(fill="x", pady=(0, 12))
        self.email_entry = tk.Entry(
            email_frame, textvariable=self.email_var,
            font=("Segoe UI", 10),
            bg=self.theme_colors['entry_bg'], fg=self.theme_colors['fg'],
            insertbackground=self.theme_colors['fg'],
            relief="flat", highlightthickness=0
        )
        self.email_entry.pack(fill="x", padx=8, ipady=7)
        EMAIL_PH = "e.g. yourname@gmail.com"
        self.email_entry.insert(0, EMAIL_PH)
        self.email_entry.config(fg=self.theme_colors['fg_secondary'])
        def _email_fi(e):
            if self.email_var.get() == EMAIL_PH:
                self.email_entry.delete(0, "end")
                self.email_entry.config(fg=self.theme_colors['fg'])
            email_frame.config(highlightbackground=self.theme_colors.get('button_bg', '#00BCD4'), highlightthickness=2)
        def _email_fo(e):
            if not self.email_var.get():
                self.email_entry.insert(0, EMAIL_PH)
                self.email_entry.config(fg=self.theme_colors['fg_secondary'])
            email_frame.config(highlightbackground=self.theme_colors['border'], highlightthickness=1)
        self.email_entry.bind("<FocusIn>", _email_fi)
        self.email_entry.bind("<FocusOut>", _email_fo)
        
        tk.Label(
            form_frame, text="App Password (16 chars):", 
            font=("Segoe UI", 10, "bold"),
            bg=self.theme_colors['bg_secondary'], fg=self.theme_colors['fg']
        ).pack(anchor="w", pady=(0, 4))
        
        self.pwd_var = tk.StringVar()
        pwd_frame = ttk.Frame(form_frame)
        pwd_frame.pack(fill="x", pady=(0, 12))
        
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

        tk.Label(
            form_frame,
            text="🔒 App passwords are stored encrypted and never emailed.",
            font=("Segoe UI", 10),
            bg=self.theme_colors['bg_secondary'],
            fg="#5dade2",
            anchor="w"
        ).pack(fill="x", pady=(8, 0))

        curr_user, curr_pass = get_smtp_credentials(self.fernet)
        if curr_user:
            self.email_var.set(curr_user)
            self.email_entry.config(fg=self.theme_colors['fg'])
        if curr_pass: self.pwd_var.set(curr_pass)
        
        self.status_lbl = tk.Label(
            self.container, text="", font=("Segoe UI", 9),
            bg=self.theme_colors['bg_secondary'], fg=self.theme_colors['fg_secondary']
        )
        self.status_lbl.pack(pady=(0, 10))
        
        btn_frame = tk.Frame(self.container, bg=self.theme_colors['bg_secondary'])
        btn_frame.pack(side="bottom", fill="x")
        
        from gui.components.buttons import ModernButton
        self.test_btn = ModernButton(
            btn_frame,
            text="🔗 Test Connection",
            command=self._test_connection,
            bg_color="#333333" if self.theme_colors.get('bg') == "#121212" else "#e2e6ea",
            hover_color="#4d4d4d" if self.theme_colors.get('bg') == "#121212" else "#dae0e5",
            fg_color=self.theme_colors['fg'],
            width=180,
            height=45
        )
        self.test_btn.pack(side="left")
        
        self.save_btn = ModernButton(
            btn_frame,
            text="💾 Save Sender",
            command=self._save,
            bg_color=self.theme_colors['button_bg'],
            hover_color=self.theme_colors['button_hover'],
            width=160,
            height=45
        )
        self.save_btn.pack(side="right")
        
        cancel_btn = ModernButton(
            btn_frame,
            text="Close",
            command=self.destroy,
            bg_color="#333333" if self.theme_colors.get('bg') == "#121212" else "#e2e6ea",
            hover_color="#4d4d4d" if self.theme_colors.get('bg') == "#121212" else "#dae0e5",
            fg_color=self.theme_colors['fg'],
            width=100,
            height=45
        )
        cancel_btn.pack(side="right", padx=12)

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
        self.test_btn.set_state("disabled")
        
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
                self.after(0, lambda: self.test_btn.set_state("normal"))
                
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
        
        try:
            from core.backup import auto_export_backup
            auto_export_backup(self.fernet)
        except Exception as e:
            print(f"Backup trigger failed: {e}")
            
        show_info(self, "Saved", "Sender Account Saved!\nBackup updated.", ok_label="Done")
        self.destroy()
