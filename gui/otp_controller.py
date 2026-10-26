import sys
from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, 
                             QFrame, QPushButton, QFileDialog, QApplication)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QPixmap, QImage

from gui.modern_dialogs import show_info, show_error, show_warning, ask_yesno, ask_string, ask_otp
from gui.modern_dialogs import ModernDialog
from gui.components.buttons import ModernButton

from core.otp import (
    generate_otp_secret,
    verify_otp,
    generate_qr_png,
    generate_recovery_codes,
)

from core.crypto import encrypt_entry, decrypt_entry
from core.database import (
    save_security_value,
    load_security_value,
    delete_security_key,
    save_recovery_codes,
    get_user_name,
    verify_and_track_otp,
    clear_otp_last_step,
    increment_failed_otp_attempts,
    clear_failed_otp_attempts,
)

from core.recovery_pdf import export_recovery_codes_pdf
from gui.theme import get_theme, get_theme_colors


class OTPSetupDialog(QDialog):
    def __init__(self, parent, secret, controller=None):
        super().__init__(parent)
        self.secret = secret
        self.controller = controller
        self.result = False
        
        self.theme = get_theme()
        self.colors = get_theme_colors(self.theme)
        
        self.setWindowTitle("Enable Two-Factor Authentication")
        self.setFixedSize(850, 600)
        self.setStyleSheet(f"background-color: {self.colors['bg_secondary']};")
        
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        
        from gui.theme import apply_title_bar_theme
        apply_title_bar_theme(self, self.theme == "dark")
        
        self._create_ui()

    def _create_ui(self):
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(15, 15, 15, 15)
        main_layout.setSpacing(15)
        
        # Left side - QR Code
        left_layout = QVBoxLayout()
        left_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        
        lbl1 = QLabel("Step 1 of 2 – Scan QR")
        lbl1.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        lbl1.setStyleSheet("color: #00BCD4; border: none; background: transparent;")
        left_layout.addWidget(lbl1)
        left_layout.addSpacing(12)
        
        # Use the same name logic as the dashboard for consistency
        from gui.dashboard import get_username
        _display_name = get_username()
        
        qr_png = generate_qr_png(
            _display_name, 
            "Password_Vault", 
            self.secret, 
            fg=self.colors['fg'], 
            bg=self.colors['bg_secondary']
        )
        
        # QR Code Card (White background for better scanning in dark mode)
        qr_card = QFrame()
        qr_card.setStyleSheet("""
            QFrame {
                background-color: white;
                border-radius: 12px;
                padding: 10px;
            }
        """)
        qr_card_layout = QVBoxLayout(qr_card)
        
        qr_lbl = QLabel()
        image = QImage.fromData(qr_png)
        pixmap = QPixmap.fromImage(image)
        qr_lbl.setPixmap(pixmap)
        qr_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qr_card_layout.addWidget(qr_lbl)
        
        left_layout.addWidget(qr_card)
        
        desc = QLabel("Scan this QR in your Authenticator app")
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc.setStyleSheet(f"color: {self.colors['fg']}; border: none; background: transparent;")
        left_layout.addWidget(desc)
        
        # Right side - OTP Input
        right_layout = QVBoxLayout()
        right_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        
        lbl2 = QLabel("Step 2 of 2 – Verify code")
        lbl2.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        lbl2.setStyleSheet("color: #00BCD4; border: none; background: transparent;")
        right_layout.addWidget(lbl2)
        right_layout.addSpacing(12)
        
        lbl3 = QLabel("Enter 6-digit OTP")
        lbl3.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        lbl3.setStyleSheet(f"color: {self.colors['fg']}; border: none; background: transparent;")
        right_layout.addWidget(lbl3)
        right_layout.addSpacing(8)
        
        from gui.modern_dialogs import OTPFrame
        self.otp_frame = OTPFrame(self)
        right_layout.addWidget(self.otp_frame)
        self.otp_frame.otpCompleted.connect(self._verify_and_finish)
        
        right_layout.addSpacing(10)
        
        desc2 = QLabel("Open Google / Microsoft Authenticator\nand enter the code shown")
        desc2.setStyleSheet(f"color: {self.colors['fg_secondary']}; border: none; background: transparent;")
        right_layout.addWidget(desc2)
        right_layout.addSpacing(15)
        
        self.verify_btn = ModernButton(
            self,
            text="Verify OTP",
            command=self._verify_and_finish,
            bg_color="#95a5a6",
            hover_color=self.colors['button_hover'],
            fg_color="#ffffff",
            width=200, height=45
        )
        self.verify_btn.setEnabled(False)
        right_layout.addWidget(self.verify_btn)
        
        self.otp_frame.otpChanged.connect(self._on_otp_change)
        
        main_layout.addLayout(left_layout, 1)
        main_layout.addLayout(right_layout, 1)

    def _on_otp_change(self, code):
        if len(code) == 6:
            self.verify_btn.setEnabled(True)
            self.verify_btn.set_colors(self.colors['button_bg'])
        else:
            self.verify_btn.setEnabled(False)
            self.verify_btn.set_colors("#95a5a6")

    def _verify_and_finish(self):
        otp = self.otp_frame.get_otp()
        if len(otp) != 6:
            return
            
        if not verify_otp(self.secret, otp):
            self.otp_frame.clear()
            from gui.toast import show_toast
            show_toast(self, "❌ Invalid OTP. Please try again.", "warning", duration=3000)
            return
            
        self.result = True
        self.accept()

# =====================================================
# ENABLE OTP (2FA) — FIXED UI (QR + OTP SIDE BY SIDE)
# =====================================================
def enable_otp(root_window, fernet, controller=None):

    if getattr(controller, 'fake_mode', False):
        show_warning(
            root_window,
            "Not allowed",
            "OTP cannot be enabled in decoy vault."
        )
        return

    if load_security_value("otp_secret"):
        show_info(
            root_window,
            "OTP",
            "OTP already enabled."
        )
        return

    secret = generate_otp_secret()

    dlg = OTPSetupDialog(root_window, secret, controller)
    dlg.exec()
    
    if not dlg.result:
        return

    enc = encrypt_entry(fernet, {"otp_secret": secret})
    save_security_value("otp_secret", enc)
    clear_otp_last_step()                      # fresh secret -> fresh replay window
    if controller:
        controller.otp_enabled = True

    codes = generate_recovery_codes()
    save_recovery_codes(codes)
    
    try:
        from core.backup import auto_export_backup
        auto_export_backup(fernet)
    except Exception as e:
        print(f"Backup trigger failed: {e}")

    # Show recovery codes
    from gui.recovery_ui import prompt_save_recovery_codes
    from gui.toast import show_toast
    
    prompt_save_recovery_codes(controller if controller else root_window, codes)
    show_toast(root_window, "✅ Two-factor authentication enabled", "success", duration=3000)

    # 2FA is an access gate; only the Secret Key stops a stolen database from being opened.
    if controller is not None:
        try:
            from gui.secret_key_ui import maybe_suggest_secret_key
            maybe_suggest_secret_key(controller, force=True)
        except Exception:
            pass


# =====================================================
# DISABLE OTP (UNCHANGED LOGIC)
# =====================================================

def disable_otp(root_window, fernet=None, controller=None):
    if getattr(controller, 'fake_mode', False):
        show_warning(
            root_window,
            "Not allowed",
            "Security settings disabled in decoy vault."
        )
        return

    # =================================================
    # 1. CONFIRMATION ("DISABLE")
    # =================================================
    confirm_text = ask_string(
        root_window,
        "Disable OTP",
        "Type DISABLE to confirm:",
        step="Step 1/3",
        step_color="#00BCD4", 
        ok_label="Confirm Disable",
        danger=True,
        warning="⚠️ Disabling two-factor authentication reduces your account security.\nYou can re-enable OTP at any time."
    )

    if confirm_text is None:
        return  

    if confirm_text != "DISABLE":
        show_error(
            root_window,
            "Denied",
            "Confirmation text mismatch."
        )
        return

    # =================================================
    # 2. MASTER PASSWORD CHECK
    # =================================================
    mp_input = ask_string(
        root_window,
        "Master Password",
        "Re-enter master password:",
        password=True,
        step="Step 2/3",
        step_color="#00BCD4", 
        ok_label="Verify Password"
    )

    if mp_input is None:
        return  

    from gui.auth_controller import _verify_entered_master_password
    if not _verify_entered_master_password(mp_input):
        show_error(
            root_window,
            "Denied",
            "Wrong master password."
        )
        return

    # =================================================
    # 3. VERIFY OTP (SECURITY REQUIREMENT)
    # =================================================
    enc_secret = load_security_value("otp_secret")
    if not enc_secret:
        show_error(
            root_window,
            "Error",
            "OTP is not enabled."
        )
        return

    is_recovery_login = getattr(controller, 'used_recovery_login', False)

    if not is_recovery_login:
        secret = None
        try:
            data = decrypt_entry(fernet, enc_secret)
            secret = data.get("otp_secret")
        except Exception:
            from gui.toast import show_toast
            show_toast(root_window, "⚠️ OTP Data Corrupted - Force Disabling", "warning", duration=4000)

        if secret:
            otp_input = ask_otp(
                root_window,
                "OTP Verification",
                "Enter 6-digit OTP:"
            )

            if otp_input is None:
                return  

            if not verify_and_track_otp(secret, otp_input):
                increment_failed_otp_attempts()          # same throttle as the login prompt
                show_error(
                    root_window,
                    "Denied",
                    "Invalid OTP. Please try again."
                )
                return
            clear_failed_otp_attempts()

    # =================================================
    # 4. DISABLE OTP
    # =================================================
    delete_security_key("otp_secret")
    clear_otp_last_step()
    save_recovery_codes([])                  # unused recovery codes die with 2FA
    if controller:
        controller.used_recovery_login = False
        controller.otp_enabled = False

    try:
        from core.backup import auto_export_backup
        auto_export_backup(fernet)
    except Exception as e:
        print(f"Backup trigger failed: {e}")

    show_info(
        root_window,
        "OTP Disabled",
        "Two-factor authentication disabled.\n\n"
        "We recommend enabling OTP again for maximum security.",
        ok_label="Done",
        type="warning"
    )
