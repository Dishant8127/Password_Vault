import sys
from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, 
                             QFrame, QPushButton, QCheckBox, QFileDialog, QApplication)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QCursor

from gui.modern_dialogs import show_warning, show_info, show_error, ask_yesno, ask_string
from core.otp import generate_recovery_codes
from core.database import save_recovery_codes, load_security_value
from core.recovery_pdf import export_recovery_codes_pdf
from gui.theme import get_theme, get_theme_colors
from gui.components.buttons import ModernButton


def regenerate_recovery_codes(controller):
    """
    Regenerate OTP recovery codes securely.
    Old codes are INVALIDATED immediately.
    """
    if getattr(controller, 'fake_mode', False):
        show_warning(
            controller.root_window if hasattr(controller, 'root_window') else controller.root,
            "Not allowed",
            "Recovery codes are not available in decoy vault."
        )
        return

    enc_otp = load_security_value("otp_secret")
    if not enc_otp:
        show_error(
            controller.root_window if hasattr(controller, 'root_window') else controller.root,
            "2FA Required",
            "Enable Two-Factor Authentication (OTP) first."
        )
        return

    pw = ask_string(
        controller.root_window if hasattr(controller, 'root_window') else controller.root,
        "Master Password Verify",
        "Enter master password to continue:",
        password=True,
        ok_label="Verify Password",
        step="Security Check",
        step_color="#00BCD4"
    )

    if pw is None:
        return  

    if pw != getattr(controller, 'master_password', None):
        show_error(
            controller.root_window if hasattr(controller, 'root_window') else controller.root,
            "Denied",
            "Incorrect master password."
        )
        return

    confirm = ask_yesno(
        controller.root_window if hasattr(controller, 'root_window') else controller.root,
        "Warning",
        "This will INVALIDATE all existing recovery codes.\n\n"
        "Do you want to continue?",
        yes_label="Continue Anyway",
        no_label="Cancel",
        accent_type="warning" 
    )

    if not confirm:
        return

    codes = generate_recovery_codes()
    save_recovery_codes(codes)  

    prompt_save_recovery_codes(controller, codes)


def auto_regenerate_recovery_codes(controller):
    """
    Called when last recovery code is used.
    Automatically generates new codes and prompts user to save them.
    """
    codes = generate_recovery_codes()
    save_recovery_codes(codes)

    show_info(
        controller.root_window if hasattr(controller, 'root_window') else controller.root,
        "New Recovery Codes",
        "Your last recovery code was used.\n\n"
        "New codes have been automatically generated for your security.\n"
        "Please save them now."
    )

    prompt_save_recovery_codes(controller, codes)


class RecoveryCodesDialog(QDialog):
    """
    Strict dialog to force user to acknowledge saving recovery codes.
    """
    def __init__(self, parent, codes):
        super().__init__(parent)
        self.codes = codes
        self.result = False
        
        self.theme = get_theme()
        self.colors = get_theme_colors(self.theme)
        
        self.setWindowTitle("Backup Recovery Codes")
        self.setFixedSize(600, 680)
        self.setStyleSheet(f"background-color: {self.colors['bg_secondary']};")
        
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        
        # Apply theme-aware title bar
        try:
            from gui.theme import apply_title_bar_theme
            apply_title_bar_theme(self, self.theme == "dark")
        except Exception:
            pass

        
        self._create_ui()

        
    def _create_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # Header
        header = QFrame()
        header.setStyleSheet(f"background-color: {self.colors['bg_card']};")
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(20, 20, 20, 20)
        
        title_lbl = QLabel("⚠️ IMPORTANT")
        title_lbl.setFont(QFont("Segoe UI", 24, QFont.Weight.Bold))
        title_lbl.setStyleSheet("color: #EF4444; border: none; background: transparent;")
        header_layout.addWidget(title_lbl)
        
        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setFixedHeight(4)
        divider.setStyleSheet("background-color: #EF4444;")
        header_layout.addWidget(divider)
        
        desc_lbl = QLabel("These codes are shown ONLY ONCE.\nSave them now to avoid losing access.")
        desc_lbl.setFont(QFont("Segoe UI", 10))
        desc_lbl.setStyleSheet(f"color: {self.colors['fg_secondary']}; border: none; background: transparent;")
        header_layout.addWidget(desc_lbl)
        
        main_layout.addWidget(header)
        
        # Content
        content = QFrame()
        content.setStyleSheet(f"background-color: {self.colors['bg_secondary']};")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(30, 20, 30, 20)
        
        is_dark = self.colors.get('bg') == "#121212"
        code_frame = QFrame()
        # Subtle teal border in dark mode
        border_color = "#00BCD4" if is_dark else self.colors['border']
        code_frame.setStyleSheet(f"""
            QFrame {{
                background-color: {self.colors['bg_card']};
                border: 1px solid {border_color};
                border-radius: 8px;
            }}
        """)
        code_layout = QVBoxLayout(code_frame)
        code_layout.setContentsMargins(20, 20, 20, 20)
        code_layout.setSpacing(8)
        
        for i, code in enumerate(self.codes):
            row = QHBoxLayout()
            
            num_lbl = QLabel(f"{i+1}.")
            num_lbl.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
            num_lbl.setStyleSheet("color: #00BCD4; border: none; background: transparent;")
            num_lbl.setFixedWidth(30)
            num_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            row.addWidget(num_lbl)
            
            row.addSpacing(15)
            
            code_lbl = QLabel(code)
            code_lbl.setFont(QFont("Consolas", 14, QFont.Weight.Bold))
            code_lbl.setStyleSheet(f"color: {self.colors['fg']}; border: none; background: transparent;")
            row.addWidget(code_lbl)
            
            row.addStretch()
            code_layout.addLayout(row)
            
        content_layout.addWidget(code_frame)
        main_layout.addWidget(content, 1)
        
        # Footer
        footer = QFrame()
        footer.setStyleSheet(f"background-color: {self.colors['bg_card']};")
        footer_layout = QVBoxLayout(footer)
        footer_layout.setContentsMargins(20, 20, 20, 20)
        
        actions_row = QHBoxLayout()
        actions_row.setSpacing(12)
        
        is_dark = self.colors.get('bg') == "#121212"
        self.btn_copy = ModernButton(
            self,
            text="📋 Copy All Codes",
            command=self._copy_all,
            bg_color="#333333" if is_dark else "#e2e6ea",
            hover_color="#4d4d4d" if is_dark else "#dae0e5",
            fg_color="#ffffff" if is_dark else "#2c3e50",
            width=200,
            height=45
        )
        actions_row.addWidget(self.btn_copy)
        
        self.btn_save = ModernButton(
            self,
            text="📥 Download PDF",
            command=self._save_pdf,
            bg_color=self.colors['button_bg'],
            hover_color=self.colors['button_hover'],
            width=200,
            height=45
        )
        actions_row.addWidget(self.btn_save)
        
        footer_layout.addLayout(actions_row)
        footer_layout.addSpacing(15)
        
        self.chk_confirm = QCheckBox("I have printed or saved these codes securely.")
        self.chk_confirm.setFont(QFont("Segoe UI", 10))
        self.chk_confirm.setStyleSheet(f"""
            QCheckBox {{
                color: {self.colors['fg']};
                background: transparent;
            }}
            QCheckBox::indicator {{
                width: 18px;
                height: 18px;
            }}
        """)
        self.chk_confirm.toggled.connect(self._check_status)
        footer_layout.addWidget(self.chk_confirm)
        footer_layout.addSpacing(15)
        
        self.btn_done = ModernButton(
            self,
            text="I'm Done",
            command=self.accept,
            bg_color="#2c3e50" if is_dark else "#ced4da", # Muted teal/grey when disabled
            hover_color="#34495e" if is_dark else "#adb5bd",
            fg_color="#7f8c8d" if is_dark else "#6c757d",
            width=400,
            height=50
        )
        self.btn_done.setEnabled(False)
        footer_layout.addWidget(self.btn_done)

        
        main_layout.addWidget(footer)

    def _check_status(self, checked):
        is_dark = self.colors.get('bg') == "#121212"
        if checked:
            self.btn_done.setEnabled(True)
            self.btn_done.bg_color = self.colors['button_bg']
            self.btn_done.hover_color = self.colors['button_hover']
            self.btn_done.fg_color = "#ffffff"
            self.btn_done._update_style()
        else:
            self.btn_done.setEnabled(False)
            self.btn_done.bg_color = "#2c3e50" if is_dark else "#ced4da"
            self.btn_done.fg_color = "#7f8c8d" if is_dark else "#6c757d"
            self.btn_done._update_style()


    def _copy_all(self):
        codes_text = "\n".join(self.codes)
        try:
            from gui.toast import show_toast
            QApplication.clipboard().setText(codes_text)
            show_toast(self, "✅ Copied", "success", duration=2000)
        except Exception as e:
            show_error(self, "Error", f"Failed to copy: {e}")

    def _save_pdf(self):
        out, _ = QFileDialog.getSaveFileName(
            self,
            "Save Recovery Codes PDF",
            "",
            "PDF file (*.pdf)"
        )
        if out:
            if not out.endswith(".pdf"):
                out += ".pdf"
            pdf_pwd = ask_string(
                self,
                "Protect Your PDF",
                "Set a password to encrypt this document:",
                password=True,
                ok_label="Encrypt & Download",
                placeholder="Choose a strong password"
            )
            if pdf_pwd:
                try:
                    export_recovery_codes_pdf(self.codes, out, pdf_pwd)
                    # Show file path in success dialog
                    filename = out.split("/")[-1].split("\\")[-1]
                    show_info(self, "Saved", f"PDF Saved Securely.\n\nSaved to: {filename}", ok_label="Done", type="success")
                    self.chk_confirm.setChecked(True) 
                except Exception as e:
                    show_error(self, "Error", str(e))


def prompt_save_recovery_codes(controller, codes):
    """
    Show Strict Recovery Dialog
    """
    parent = controller.root_window if hasattr(controller, 'root_window') else controller.root
    dlg = RecoveryCodesDialog(parent, codes)
    dlg.exec()
