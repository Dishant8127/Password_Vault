import smtplib
import ssl
import threading
import secrets
from PyQt6.QtWidgets import (QVBoxLayout, QHBoxLayout, QLabel, 
                             QPushButton, QLineEdit, QWidget, QFrame)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFont, QCursor

from gui.modern_dialogs import ModernDialog, show_error, show_info, ask_string, ask_otp
from core.database import (
    get_smtp_credentials, set_smtp_credentials, 
    get_alert_email, set_alert_email,
    load_security_value
)
from core.database import (verify_and_track_otp, get_otp_lockout_remaining,
                           increment_failed_otp_attempts, clear_failed_otp_attempts)
from core.crypto import decrypt_entry
from core.mailer import send_verification_email
from gui.components.buttons import ModernButton

class NotificationConfigDialog(ModernDialog):
    """
    Primary Dialog: Configure where to send alerts.
    Implements 2-Step Verification for changes.
    """
    error_signal = pyqtSignal(str, str)
    old_otp_sent_signal = pyqtSignal(str)
    new_otp_sent_signal = pyqtSignal(str, str)
    auth_btn_reset_signal = pyqtSignal()
    save_btn_reset_signal = pyqtSignal()

    def __init__(self, parent, fernet):
        super().__init__(parent, "Notification Settings", width=550, height=480)
        self.fernet = fernet
        
        self.current_email = get_alert_email()
        self.is_authorized = False if self.current_email else True
        
        self.error_signal.connect(lambda title, msg: show_error(self, title, msg))
        self.old_otp_sent_signal.connect(lambda code: self._prompt_otp_check(code, is_old=True))
        self.new_otp_sent_signal.connect(lambda code, email: self._prompt_otp_check(code, is_old=False, new_email_val=email))
        
        def reset_auth():
            self.auth_btn.setText("🔄 Change Email (Requires Verification)")
            self.auth_btn.setEnabled(True)
        self.auth_btn_reset_signal.connect(reset_auth)
        
        def reset_save():
            self.save_btn.setText("Verify & Save New Email")
            self.save_btn.setEnabled(True)
        self.save_btn_reset_signal.connect(reset_save)
        
        self._create_ui()

    def _create_ui(self):
        title_lbl = QLabel("Email Alerts Configuration")
        title_lbl.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        title_lbl.setStyleSheet(f"color: {self.theme_colors['fg']}; background: transparent;")
        self.container_layout.addWidget(title_lbl)
        
        status_lbl = QLabel("Current Recipient:")
        status_lbl.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        status_lbl.setStyleSheet(f"color: {self.theme_colors['fg']}; background: transparent;")
        self.container_layout.addWidget(status_lbl)
        
        is_configured = bool(self.current_email)
        status_text = f"● {self.current_email}" if is_configured else "● Not Configured"
        status_color = "#27ae60" if is_configured else "#e74c3c"
        
        self.curr_val_lbl = QLabel(status_text)
        self.curr_val_lbl.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        self.curr_val_lbl.setStyleSheet(f"color: {status_color}; background: transparent;")
        self.container_layout.addWidget(self.curr_val_lbl)
        
        if self.current_email:
            self.auth_btn = ModernButton(self, text="🔄 Change Email (Requires Verification)", 
                                         command=self._start_old_email_verification,
                                         bg_color=self.theme_colors['bg_card'],
                                         hover_color=self.theme_colors['bg_secondary'],
                                         fg_color=self.theme_colors['fg'],
                                         width=300, height=40)
            self.auth_btn.setStyleSheet(self.auth_btn.styleSheet() + f"border: 1px solid {self.theme_colors['border']};")
            self.container_layout.addWidget(self.auth_btn)
            
        self.new_frame = QWidget()
        self.new_frame.setStyleSheet("background: transparent;")
        new_layout = QVBoxLayout(self.new_frame)
        new_layout.setContentsMargins(0, 0, 0, 0)
        
        new_lbl = QLabel("New Recipient Email:")
        new_lbl.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        new_lbl.setStyleSheet(f"color: {self.theme_colors['fg']};")
        new_layout.addWidget(new_lbl)
        
        self.entry = QLineEdit()
        self.entry.setPlaceholderText("e.g. user@gmail.com")
        self.entry.setFont(QFont("Segoe UI", 11))
        self.entry.setStyleSheet(f"""
            QLineEdit {{
                background-color: {self.theme_colors['entry_bg']};
                color: {self.theme_colors['fg']};
                border: 1px solid {self.theme_colors['border']};
                padding: 8px;
            }}
            QLineEdit:focus {{
                border: 1px solid {self.theme_colors.get('button_bg', '#00BCD4')};
            }}
        """)
        self.entry.returnPressed.connect(self._verify_and_save_new)
        new_layout.addWidget(self.entry)
        
        self.save_btn = ModernButton(self, text="Verify & Save New Email", 
                                     command=self._verify_and_save_new,
                                     bg_color=self.theme_colors['button_bg'],
                                     hover_color=self.theme_colors['button_hover'],
                                     width=280, height=45)
        new_layout.addWidget(self.save_btn, 0, Qt.AlignmentFlag.AlignHCenter)
        
        if not self.current_email:
            self.container_layout.addWidget(self.new_frame)
            
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setFrameShadow(QFrame.Shadow.Sunken)
        sep.setStyleSheet(f"background-color: {self.theme_colors['border']};")
        self.container_layout.addWidget(sep)
        
        smtp_btn = ModernButton(self, text="⚙️ Configure SMTP Sender (Gmail)",
                                command=self._open_smtp_config,
                                bg_color=self.theme_colors['button_bg'],
                                hover_color=self.theme_colors['button_hover'],
                                fg_color="#ffffff",
                                width=320, height=45)
        self.container_layout.addWidget(smtp_btn, 0, Qt.AlignmentFlag.AlignHCenter)
        
        help_lbl = QLabel("Used for sending security alerts and backups.")
        help_lbl.setFont(QFont("Segoe UI", 9))
        help_lbl.setStyleSheet(f"color: {self.theme_colors['fg_secondary']}; font-style: italic; background: transparent;")
        help_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.container_layout.addWidget(help_lbl)
        self.container_layout.addStretch()

    def _start_old_email_verification(self):
        if not self.current_email:
            return
            
        code = str(secrets.randbelow(1000000)).zfill(6)
        self.auth_btn.setText("⏳ Sending OTP...")
        self.auth_btn.setEnabled(False)
        
        def send():
            try:
                send_verification_email(self.current_email, code, self.fernet)
                self.old_otp_sent_signal.emit(code)
            except Exception as e:
                self.error_signal.emit("Error", f"Failed to send OTP: {e}")
                self.auth_btn_reset_signal.emit()
                
        threading.Thread(target=send, daemon=True).start()

    def _prompt_otp_check(self, real_code, is_old=True, new_email_val=None):
        if hasattr(self, 'auth_btn'):
            self.auth_btn.setText("🔄 Change Email (Requires Verification)")
            self.auth_btn.setEnabled(True)
            
        target = self.current_email if is_old else new_email_val
        msg = f"We sent a 6-digit code to:\n{target}\n\nEnter it below to verify."
        
        max_attempts = 3
        attempts = 0
        
        while attempts < max_attempts:
            user_code = ask_otp(self, "Verify Email", msg, ok_label="Verify Code",
                                hint="Enter the code sent to your email",
                                expiry_text="Code expires in 10 minutes")
            
            if not user_code:
                return 
                
            if user_code.strip() == real_code:
                if is_old:
                    show_info(self, "Verified", "Identity Verified! ✅\nYou can now enter the new email address.", type="success")
                    self.container_layout.insertWidget(4, self.new_frame)
                    self.auth_btn.hide() 
                    self.curr_val_lbl.setText(f"{self.current_email} (Verified)")
                    self.curr_val_lbl.setStyleSheet("color: #27ae60; background: transparent;")
                    self.entry.setFocus()
                else:
                    set_alert_email(new_email_val)
                    try:
                        from core.backup import auto_export_backup
                        auto_export_backup(self.fernet)
                    except Exception:
                        pass
                    show_info(self, "Success", f"Email Updated Successfully! 🎉\nNew alerts will go to: {new_email_val}", type="success")
                    self.accept()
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
        new_val = self.entry.text().strip()
        if not new_val:
            show_error(self, "Required", "Please enter valid email.")
            return
            
        code = str(secrets.randbelow(1000000)).zfill(6)
        self.save_btn.setText("⏳ Sending Verification...")
        self.save_btn.setEnabled(False)
        
        def send():
            try:
                send_verification_email(new_val, code, self.fernet)
                self.new_otp_sent_signal.emit(code, new_val)
            except Exception as e:
                self.error_signal.emit("Error", f"Failed to send verification to new email: {e}")
            finally:
                self.save_btn_reset_signal.emit()
                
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

        if get_otp_lockout_remaining():
            show_error(self, "Temporarily locked", "Too many wrong two-factor codes. Try again later.")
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

            if verify_and_track_otp(otp_secret, code):
                clear_failed_otp_attempts()
                dlg = SmtpConfigDialog(self, self.fernet)
                dlg.exec()
                return 
            else:
                increment_failed_otp_attempts()          # shared lockout, not a per-dialog counter
                attempts += 1
                if get_otp_lockout_remaining():
                    show_error(self, "Access Denied", "❌ Too many failed codes. Two-factor entry is temporarily locked.")
                    return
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
    verification_status_signal = pyqtSignal(str, str)
    verification_finished_signal = pyqtSignal()

    def __init__(self, parent, fernet):
        super().__init__(parent, "Configure Sender (SMTP)", width=600, height=520)
        self.fernet = fernet
        
        self.verification_status_signal.connect(self._update_status)
        self.verification_finished_signal.connect(lambda: self.test_btn.setEnabled(True))
        
        header_lbl = QLabel("Setup Sender Account")
        header_lbl.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        header_lbl.setStyleSheet(f"color: {self.theme_colors['fg']}; background: transparent;")
        self.container_layout.addWidget(header_lbl)
        
        is_dark = self.theme_colors.get('bg') == "#121212"
        info_bg = "#1a3a5a" if is_dark else "#e8f4fd"
        info_fg = "#5dade2" if is_dark else "#2471a3"
        
        info_lbl = QLabel("ℹ  This account will be used to send security alert emails.\n    Requires a Gmail App Password — not your regular password.")
        info_lbl.setFont(QFont("Segoe UI", 9))
        info_lbl.setStyleSheet(f"background-color: {info_bg}; color: {info_fg}; padding: 10px; border-radius: 4px;")
        info_lbl.setWordWrap(True)
        self.container_layout.addWidget(info_lbl)
        
        lbl1 = QLabel("Gmail Address (Sender):")
        lbl1.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        lbl1.setStyleSheet(f"color: {self.theme_colors['fg']}; background: transparent;")
        self.container_layout.addWidget(lbl1)
        
        self.email_entry = QLineEdit()
        self.email_entry.setPlaceholderText("e.g. yourname@gmail.com")
        self.email_entry.setFont(QFont("Segoe UI", 10))
        self.email_entry.setStyleSheet(f"""
            QLineEdit {{
                background-color: {self.theme_colors['entry_bg']};
                color: {self.theme_colors['fg']};
                border: 1px solid {self.theme_colors['border']};
                padding: 7px;
            }}
            QLineEdit:focus {{
                border: 1px solid {self.theme_colors.get('button_bg', '#00BCD4')};
            }}
        """)
        self.container_layout.addWidget(self.email_entry)
        
        lbl2 = QLabel("App Password (16 chars):")
        lbl2.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        lbl2.setStyleSheet(f"color: {self.theme_colors['fg']}; background: transparent;")
        self.container_layout.addWidget(lbl2)
        
        pwd_container = QFrame()
        pwd_container.setStyleSheet(f"""
            QFrame {{
                background-color: {self.theme_colors['entry_bg']};
                border: 1px solid {self.theme_colors['border']};
                border-radius: 6px;
            }}
            QFrame:focus-within {{
                border: 1px solid {self.theme_colors.get('button_bg', '#00BCD4')};
            }}
        """)
        pwd_layout = QHBoxLayout(pwd_container)
        pwd_layout.setContentsMargins(10, 0, 4, 0)
        pwd_layout.setSpacing(4)
        
        self.pwd_entry = QLineEdit()
        self.pwd_entry.setEchoMode(QLineEdit.EchoMode.Password)
        self.pwd_entry.setFont(QFont("Segoe UI", 10))
        self.pwd_entry.setStyleSheet(f"""
            QLineEdit {{
                background: transparent;
                color: {self.theme_colors['fg']};
                border: none;
                padding: 7px 0;
            }}
        """)
        pwd_layout.addWidget(self.pwd_entry, 1)
        
        self.show_pwd = False
        self.toggle_btn = QPushButton("👁")
        self.toggle_btn.setFixedSize(30, 30)
        self.toggle_btn.setFont(QFont("Segoe UI", 12))
        self.toggle_btn.setStyleSheet(f"background: transparent; border: none; color: {self.theme_colors['fg']};")
        self.toggle_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.toggle_btn.clicked.connect(self._toggle_password)
        pwd_layout.addWidget(self.toggle_btn)
        
        self.container_layout.addWidget(pwd_container)
        
        sec_lbl = QLabel("🔒 App passwords are stored encrypted and never emailed.")
        sec_lbl.setFont(QFont("Segoe UI", 10))
        sec_lbl.setStyleSheet(f"color: #5dade2; background: transparent;")
        self.container_layout.addWidget(sec_lbl)
        
        curr_user, curr_pass = get_smtp_credentials(self.fernet)
        if curr_user: self.email_entry.setText(curr_user)
        if curr_pass: self.pwd_entry.setText(curr_pass)
        
        self.status_lbl = QLabel("")
        self.status_lbl.setFont(QFont("Segoe UI", 9))
        self.status_lbl.setStyleSheet(f"color: {self.theme_colors['fg_secondary']}; background: transparent;")
        self.status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.container_layout.addWidget(self.status_lbl)
        
        self.container_layout.addStretch()
        
        btn_layout = QHBoxLayout()
        self.test_btn = ModernButton(self, text="🔗 Test Connection", command=self._test_connection,
                                     bg_color="#333333" if self.theme_colors.get('bg') == "#121212" else "#e2e6ea",
                                     hover_color="#4d4d4d" if self.theme_colors.get('bg') == "#121212" else "#dae0e5",
                                     fg_color=self.theme_colors['fg'], width=180, height=45)
        btn_layout.addWidget(self.test_btn)
        btn_layout.addStretch()
        
        self.save_btn = ModernButton(self, text="💾 Save Sender", command=self._save,
                                     bg_color=self.theme_colors['button_bg'],
                                     hover_color=self.theme_colors['button_hover'],
                                     width=160, height=45)
        btn_layout.addWidget(self.save_btn)
        
        cancel_btn = ModernButton(self, text="Close", command=self.reject,
                                  bg_color="#333333" if self.theme_colors.get('bg') == "#121212" else "#e2e6ea",
                                  hover_color="#4d4d4d" if self.theme_colors.get('bg') == "#121212" else "#dae0e5",
                                  fg_color=self.theme_colors['fg'], width=100, height=45)
        btn_layout.addWidget(cancel_btn)
        
        self.container_layout.addLayout(btn_layout)

    def _toggle_password(self):
        self.show_pwd = not self.show_pwd
        if self.show_pwd:
            self.pwd_entry.setEchoMode(QLineEdit.EchoMode.Normal)
            self.toggle_btn.setText("🙈")
            self.toggle_btn.setStyleSheet(f"background: transparent; border: none; color: {self.theme_colors['button_bg']};")
        else:
            self.pwd_entry.setEchoMode(QLineEdit.EchoMode.Password)
            self.toggle_btn.setText("👁")
            self.toggle_btn.setStyleSheet(f"background: transparent; border: none; color: {self.theme_colors['fg']};")

    def _test_connection(self):
        email = self.email_entry.text().strip()
        pwd = self.pwd_entry.text().strip().replace(" ", "")
        
        if not email or not pwd:
            self.status_lbl.setText("⚠️ Enter credentials first")
            self.status_lbl.setStyleSheet("color: #f39c12; background: transparent;")
            return
            
        self.status_lbl.setText("⏳ Verifying Login...")
        self.status_lbl.setStyleSheet(f"color: {self.theme_colors['fg']}; background: transparent;")
        self.test_btn.setEnabled(False)
        
        def run_test():
            try:
                from core.mailer import open_verified_smtp_connection
                server = open_verified_smtp_connection()      # certificate + hostname verified
                try:
                    server.login(email, pwd)
                finally:
                    try:
                        server.quit()
                    except Exception:
                        pass
                self.verification_status_signal.emit("✓ Login Successful! Account is ready.", "#27ae60")
            except ssl.SSLError:
                self.verification_status_signal.emit(
                    "❌ Secure connection could not be verified. Do not continue on this network.", "#e74c3c")
            except Exception as e:
                err_msg = str(e)
                if "535" in err_msg:
                     self.verification_status_signal.emit("❌ Auth Failed! Check App Password.", "#e74c3c")
                else:
                     self.verification_status_signal.emit(f"❌ Failed: {err_msg[:30]}...", "#e74c3c")
            finally:
                self.verification_finished_signal.emit()
                
        threading.Thread(target=run_test, daemon=True).start()
        
    def _update_status(self, text, color):
        self.status_lbl.setText(text)
        self.status_lbl.setStyleSheet(f"color: {color}; background: transparent;")

    def _save(self):
        email = self.email_entry.text().strip()
        pwd = self.pwd_entry.text().strip().replace(" ", "")
        
        if not email or not pwd:
            show_error(self, "Required", "Email & Password required")
            return
            
        set_smtp_credentials(email, pwd, self.fernet)
        
        try:
            from core.backup import auto_export_backup
            auto_export_backup(self.fernet)
        except Exception as e:
            print(f"Backup trigger failed: {e}")
            
        show_info(self, "Saved", "Sender Account Saved!\nBackup updated.", ok_label="Done", type="success")
        self.accept()
