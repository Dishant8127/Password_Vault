import os
from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, 
                             QPushButton, QLineEdit, QWidget, QApplication, QFrame, QProgressBar)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer, QEvent, QSize, QPropertyAnimation, QEasingCurve
from PyQt6.QtGui import QFont, QColor, QKeyEvent, QIcon, QClipboard, QCursor

from gui.theme import get_theme, get_theme_colors, apply_title_bar_theme

from core.utils import set_app_icon
from gui.components.buttons import ModernButton
from gui.components.entries import NativePlaceholderEntry

class ModernDialog(QDialog):
    def __init__(self, parent=None, title="Dialog", width=400, height=200, step=None, step_color=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        
        screen = QApplication.primaryScreen().geometry()
        width = min(width, int(screen.width() * 0.9))
        height = min(height, int(screen.height() * 0.9))
        
        self.resize(width, height)
        # We don't fix size so it can grow if needed, but we set min size
        self.setMinimumSize(width, height)
        
        set_app_icon(self)
        
        self.current_theme = get_theme()
        self.theme_colors = get_theme_colors(self.current_theme)
        apply_title_bar_theme(self, self.current_theme == "dark")
        
        self.setStyleSheet(f"QDialog {{ background-color: {self.theme_colors['bg_secondary']}; }}")

        
        self.container_layout = QVBoxLayout(self)
        self.container_layout.setContentsMargins(24, 16, 24, 20)
        self.container_layout.setSpacing(8)
        
        if step:
            fg_color = step_color if step_color else "#00BCD4"
            step_lbl = QLabel(step)
            step_lbl.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
            step_lbl.setStyleSheet(f"color: {fg_color}; background: transparent;")
            self.container_layout.addWidget(step_lbl)


class ModernConfirmDialog(ModernDialog):
    def __init__(self, parent, title, message, width=480, height=240, icon="⚠", icon_color="#f39c12", yes_label="Yes", no_label="No", accent_type="primary"):
        super().__init__(parent, title, width, height)
        self.result = False
        
        icon_label = QLabel(icon)
        icon_label.setFont(QFont("Segoe UI", 36))
        icon_label.setStyleSheet(f"color: {icon_color}; background: transparent; margin-bottom: -5px;")
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.container_layout.addWidget(icon_label)
        
        msg_label = QLabel(message)
        msg_label.setFont(QFont("Segoe UI", 11))
        msg_label.setStyleSheet(f"color: {self.theme_colors['fg']}; background: transparent;")
        msg_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        msg_label.setWordWrap(True)
        self.container_layout.addWidget(msg_label, 1)
        
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        cancel_bg = "#333333" if self.theme_colors.get('bg') == "#121212" else "#e2e6ea"
        cancel_hover = "#555555" if self.theme_colors.get('bg') == "#121212" else "#dae0e5"
        cancel_fg = "white" if self.theme_colors.get('bg') == "#121212" else "#2c3e50"
        
        self.no_btn = ModernButton(self, text=no_label, command=self.reject, 
                                   bg_color=cancel_bg, hover_color=cancel_hover, fg_color=cancel_fg,
                                   width=120, height=45)
        
        if accent_type == "primary":
            yes_bg = self.theme_colors['button_bg']
            yes_hover = self.theme_colors['button_hover']
        elif accent_type == "warning":
            yes_bg = "#f39c12"  # Orange
            yes_hover = "#e67e22"
        else: # "danger" / default
            yes_bg = "#e74c3c"  # Red
            yes_hover = "#c0392b"

        self.yes_btn = ModernButton(self, text=yes_label, command=self.accept,
                                    bg_color=yes_bg, hover_color=yes_hover,
                                    width=160, height=45)
        
        btn_layout.addWidget(self.no_btn)
        btn_layout.addWidget(self.yes_btn)
        self.yes_btn.setDefault(True)
        self.container_layout.addLayout(btn_layout)
        
    def accept(self):
        self.result = True
        super().accept()
        
    def reject(self):
        self.result = False
        super().reject()


class ModernInputDialog(ModernDialog):
    def __init__(self, parent, title, prompt, password=False, width=450, height=None, allow_empty=True, ok_label="OK", danger=False, warning=None, validation_match=None, placeholder=None, show_strength=False, confirm_password=False, step=None, step_color=None):
        if height is None:
            prompt_lines = prompt.count('\n') + 1
            height = 140 + (prompt_lines * 28)
        if not allow_empty or validation_match: height += 40
        if show_strength: height += 70
        if confirm_password: height += 70
        if warning: height += 40 + (warning.count('\n') + 1) * 20
        if step: height += 30
            
        super().__init__(parent, title, width, height, step, step_color)
        self.result = None
        self.allow_empty = allow_empty
        self.validation_match = validation_match
        self.confirm_password = confirm_password
        self.show_strength = show_strength
        
        if danger:
            self.setWindowTitle(title)
            self.setStyleSheet(f"QDialog {{ background-color: #e74c3c; }}")
            self.container_layout.setContentsMargins(2, 2, 2, 2)
            inner = QWidget()
            inner.setStyleSheet(f"QWidget {{ background-color: {self.theme_colors['bg_secondary']}; }}")
            inner_layout = QVBoxLayout(inner)
            inner_layout.setContentsMargins(22, 22, 22, 22)
            self.container_layout.addWidget(inner)
            self.main_layout = inner_layout
        else:
            self.main_layout = self.container_layout
            
        title_lbl = QLabel(title)
        title_lbl.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        title_lbl.setStyleSheet(f"color: {self.theme_colors['fg']}; background: transparent;")
        self.main_layout.addWidget(title_lbl)
        
        if warning:
            warn_lbl = QLabel(warning)
            warn_lbl.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
            warn_lbl.setStyleSheet("color: #f59e0b; background: transparent;")
            warn_lbl.setWordWrap(True)
            self.main_layout.addWidget(warn_lbl)
            
        prompt_lbl = QLabel(prompt)
        prompt_lbl.setFont(QFont("Segoe UI", 10))
        prompt_lbl.setStyleSheet(f"color: {self.theme_colors['fg_secondary']}; background: transparent;")
        prompt_lbl.setWordWrap(True)
        self.main_layout.addWidget(prompt_lbl)
        
        input_container = QFrame()
        input_container.setStyleSheet(f"""
            QFrame {{
                background-color: {self.theme_colors['entry_bg']};
                border: 1px solid {self.theme_colors['border']};
                border-radius: 6px;
            }}
            QFrame:focus-within {{
                border: 1px solid {self.theme_colors.get('button_bg', '#00BCD4')};
            }}
        """)
        input_layout = QHBoxLayout(input_container)
        input_layout.setContentsMargins(10, 0, 4, 0)
        input_layout.setSpacing(4)
        
        self.input_entry = NativePlaceholderEntry(self, placeholder=placeholder or "")
        self.input_entry.setFont(QFont("Segoe UI", 11))
        if password:
            self.input_entry.setEchoMode(QLineEdit.EchoMode.Password)
            
        self.input_entry.setStyleSheet(f"background: transparent; color: {self.theme_colors['fg']}; border: none; padding: 6px 0;")
        input_layout.addWidget(self.input_entry, 1)

        if password:
            self._input_showing = False
            self.input_toggle = QPushButton("👁")
            self.input_toggle.setFixedSize(30, 30)
            self.input_toggle.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            self.input_toggle.setStyleSheet(f"background: transparent; border: none; color: {self.theme_colors['button_bg']};")
            def toggle_main():
                self._input_showing = not self._input_showing
                self.input_entry.setEchoMode(QLineEdit.EchoMode.Normal if self._input_showing else QLineEdit.EchoMode.Password)
                self.input_toggle.setText("🙈" if self._input_showing else "👁")
                self.input_toggle.setStyleSheet(f"background: transparent; border: none; color: {self.theme_colors['fg_secondary'] if self._input_showing else self.theme_colors['button_bg']};")
            self.input_toggle.clicked.connect(toggle_main)
            input_layout.addWidget(self.input_toggle)
        
        self.main_layout.addWidget(input_container)

        if show_strength:
            self.strength_bar = QProgressBar()
            self.strength_bar.setFixedHeight(8)
            self.strength_bar.setTextVisible(False)
            self.strength_bar.setRange(0, 100)

            # Smooth animated fill
            self._strength_anim = QPropertyAnimation(self.strength_bar, b"value")
            self._strength_anim.setDuration(300)
            self._strength_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            
            self.strength_lbl = QLabel("Strength: Weak (0%)")
            self.strength_lbl.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
            self.strength_lbl.setStyleSheet("color: #e74c3c; background: transparent;")
            
            self.main_layout.addWidget(self.strength_lbl)
            self.main_layout.addWidget(self.strength_bar)
        
        self.error_label = QLabel()
        self.error_label.setFont(QFont("Segoe UI", 9))
        self.error_label.setStyleSheet("color: #e74c3c; background: transparent;")
        self.error_label.hide()
        self.main_layout.addWidget(self.error_label)
        
        if confirm_password:
            lbl = QLabel("Confirm Password:")
            lbl.setFont(QFont("Segoe UI", 10))
            lbl.setStyleSheet(f"color: {self.theme_colors['fg_secondary']}; background: transparent;")
            self.main_layout.addWidget(lbl)
            
            conf_container = QFrame()
            conf_container.setStyleSheet(f"""
                QFrame {{
                    background-color: {self.theme_colors['entry_bg']};
                    border: 1px solid {self.theme_colors['border']};
                    border-radius: 6px;
                }}
                QFrame:focus-within {{
                    border: 1px solid {self.theme_colors.get('button_bg', '#00BCD4')};
                }}
            """)
            conf_layout = QHBoxLayout(conf_container)
            conf_layout.setContentsMargins(10, 0, 4, 0)
            conf_layout.setSpacing(4)
            
            self.conf_entry = QLineEdit()
            self.conf_entry.setEchoMode(QLineEdit.EchoMode.Password)
            self.conf_entry.setFont(QFont("Segoe UI", 11))
            self.conf_entry.setStyleSheet(f"background: transparent; color: {self.theme_colors['fg']}; border: none; padding: 6px 0;")
            conf_layout.addWidget(self.conf_entry, 1)

            self._conf_showing = False
            self.conf_toggle = QPushButton("👁")
            self.conf_toggle.setFixedSize(30, 30)
            self.conf_toggle.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            self.conf_toggle.setStyleSheet(f"background: transparent; border: none; color: {self.theme_colors['button_bg']};")
            def toggle_conf():
                self._conf_showing = not self._conf_showing
                self.conf_entry.setEchoMode(QLineEdit.EchoMode.Normal if self._conf_showing else QLineEdit.EchoMode.Password)
                self.conf_toggle.setText("🙈" if self._conf_showing else "👁")
                self.conf_toggle.setStyleSheet(f"background: transparent; border: none; color: {self.theme_colors['fg_secondary'] if self._conf_showing else self.theme_colors['button_bg']};")
            self.conf_toggle.clicked.connect(toggle_conf)
            conf_layout.addWidget(self.conf_toggle)
            
            self.main_layout.addWidget(conf_container)
            
            self.conf_error_lbl = QLabel()
            self.conf_error_lbl.setFont(QFont("Segoe UI", 9))
            self.conf_error_lbl.setStyleSheet("color: #e74c3c; background: transparent;")
            self.main_layout.addWidget(self.conf_error_lbl)
            
            self.conf_entry.textChanged.connect(self._validate)
        
        self.main_layout.addStretch()
        
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        cancel_bg = "#333333" if self.theme_colors.get('bg') == "#121212" else "#e2e6ea"
        cancel_hover = "#555555" if self.theme_colors.get('bg') == "#121212" else "#dae0e5"
        cancel_fg = "white" if self.theme_colors.get('bg') == "#121212" else "#2c3e50"
        
        self.cancel_btn = ModernButton(self, text="Cancel", command=self.reject, 
                                       bg_color=cancel_bg, hover_color=cancel_hover, fg_color=cancel_fg,
                                       width=120, height=45)
        self.cancel_btn.setAutoDefault(False)
        
        ok_bg = "#e74c3c" if danger else self.theme_colors['button_bg']
        ok_hover = "#c0392b" if danger else self.theme_colors['button_hover']
        self.ok_btn = ModernButton(self, text=ok_label, command=self.accept,
                                   bg_color=ok_bg, hover_color=ok_hover,
                                   width=200, height=45)
        self.ok_btn.setAutoDefault(False)
        
        btn_layout.addWidget(self.cancel_btn)
        btn_layout.addWidget(self.ok_btn)
        self.main_layout.addLayout(btn_layout)
        
        self.input_entry.textChanged.connect(self._validate)
        if self.confirm_password:
            self.input_entry.returnPressed.connect(self.conf_entry.setFocus)
            self.conf_entry.returnPressed.connect(self.accept)
        else:
            self.input_entry.returnPressed.connect(self.accept)
            
        self._validate()

    def _strength_bar_style(self, color):
        bg = "#2a2a3a" if self.theme_colors.get('bg') == "#121212" else "#e5e7eb"
        return f"""
            QProgressBar {{
                background-color: {bg};
                border: none;
                border-radius: 4px;
            }}
            QProgressBar::chunk {{
                background-color: {color};
                border-radius: 4px;
            }}
        """

    def _validate(self):
        val = self.input_entry.text()
        
        is_valid = True
        
        if not self.allow_empty and not val:
            is_valid = False
            
        if self.validation_match and val != self.validation_match:
            is_valid = False

        if getattr(self, "show_strength", False):
            from core.utils import password_strength_score, is_master_password_acceptable
            def _on_strength_change(val):
                score = password_strength_score(val) if val else 0
                # Hide everything when field is empty
                if not val:
                    self.strength_bar.setValue(0)
                    self.strength_lbl.hide()
                    self.strength_bar.hide()
                    return
                self.strength_bar.show()
                self.strength_lbl.show()
                self._strength_anim.stop()
                self._strength_anim.setStartValue(self.strength_bar.value())
                self._strength_anim.setEndValue(score)
                self._strength_anim.start()
                if score < 50:
                    self.strength_lbl.setText(f"Strength: Weak ({score}%)")
                    self.strength_lbl.setStyleSheet("color: #ef4444; background: transparent;")
                    self.strength_bar.setStyleSheet("QProgressBar::chunk { background: #ef4444; border-radius: 4px; }")
                elif score < 80:
                    self.strength_lbl.setText(f"Strength: Medium ({score}%)")
                    self.strength_lbl.setStyleSheet("color: #f59e0b; background: transparent;")
                    self.strength_bar.setStyleSheet("QProgressBar::chunk { background: #f59e0b; border-radius: 4px; }")
                else:
                    self.strength_lbl.setText(f"Strength: Strong ({score}%)")
                    self.strength_lbl.setStyleSheet("color: #22c55e; background: transparent;")
                    self.strength_bar.setStyleSheet("QProgressBar::chunk { background: #22c55e; border-radius: 4px; }")
            _on_strength_change(val)
                
            if not is_master_password_acceptable(val):
                is_valid = False
                self.error_label.setText(
                    "Use varied 12+ characters, or a varied 20+ character passphrase."
                )
                self.error_label.show()
            else:
                self.error_label.hide()
            
        if self.confirm_password:
            conf = self.conf_entry.text()
            if val and conf:
                if val == conf:
                    self.conf_error_lbl.setText("✓ Passwords match")
                    self.conf_error_lbl.setStyleSheet("color: #27ae60; background: transparent;")
                    self.conf_error_lbl.show()
                else:
                    is_valid = False
                    self.conf_error_lbl.setText("✕ Passwords do not match")
                    self.conf_error_lbl.setStyleSheet("color: #e74c3c; background: transparent;")
                    self.conf_error_lbl.show()
            else:
                is_valid = False
                self.conf_error_lbl.hide()

        self.ok_btn.setEnabled(is_valid)
        # PyQt6 doesn't have set_state natively for our ModernButton unless we implemented it, 
        # but setEnabled handles standard button disabling if implemented properly.
        # Ensure ModernButton handles setEnabled(False).

    def accept(self):
        if self.ok_btn.isEnabled():
            self.result = self.input_entry.text()
            super().accept()
            
    def reject(self):
        self.result = None
        super().reject()


class OTPFrame(QWidget):
    changed = pyqtSignal()
    otpChanged = pyqtSignal(str)
    otpCompleted = pyqtSignal()
    
    def __init__(self, parent=None, bg=None, fg=None, entry_bg=None, border_color=None, focus_color=None):
        super().__init__(parent)
        self.digit_entries = []
        
        layout = QHBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(0, 0, 0, 0)
        
        self.entry_bg = entry_bg or "#ffffff"
        self.theme_fg = fg or "#000000"
        self.border_color = border_color or "#cccccc"
        self.focus_color = focus_color or "#00BCD4"
        
        is_dark = self.theme_fg == "#ffffff" or self.theme_fg == "#e0e0e0"
        
        for i in range(6):
            entry = QLineEdit()
            entry.setMaxLength(1)
            entry.setAlignment(Qt.AlignmentFlag.AlignCenter)
            entry.setFont(QFont("Segoe UI", 22, QFont.Weight.Bold))
            entry.setFixedSize(45, 60)
            
            # Use deep navy/dark bg for boxes in dark mode
            actual_entry_bg = "#1e1e2e" if is_dark else self.entry_bg
            border_style = f"1px solid {self.focus_color}" if is_dark else f"1px solid {self.border_color}"
            
            entry.setStyleSheet(f"""
                QLineEdit {{
                    background-color: {actual_entry_bg};
                    color: {self.theme_fg};
                    border: {border_style};
                    border-radius: 6px;
                }}
                QLineEdit:focus {{
                    border: 2px solid {self.focus_color};
                    background-color: {actual_entry_bg};
                }}
            """)
            
            entry.textChanged.connect(lambda text, idx=i: self._on_text_changed(text, idx))
            
            # Subclass or install event filter to handle backspace when empty
            entry.installEventFilter(self)
            
            self.digit_entries.append(entry)
            layout.addWidget(entry)
            
    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.KeyPress:
            if event.key() == Qt.Key.Key_Backspace:
                if obj in self.digit_entries:
                    idx = self.digit_entries.index(obj)
                    if obj.text() == "" and idx > 0:
                        self.digit_entries[idx - 1].setFocus()
                        self.digit_entries[idx - 1].setText("")
                        return True
            elif event.key() == Qt.Key.Key_V and (event.modifiers() & Qt.KeyboardModifier.ControlModifier):
                self._on_paste()
                return True
        return super().eventFilter(obj, event)

    def _on_text_changed(self, text, idx):
        if text.isdigit():
            if len(text) == 1 and idx < 5:
                self.digit_entries[idx + 1].setFocus()
        elif text:
            self.digit_entries[idx].clear()
            
        self.changed.emit()
        otp = self.get_otp()
        self.otpChanged.emit(otp)
        if len(otp) == 6:
            self.otpCompleted.emit()

    def _on_paste(self):
        clipboard = QApplication.clipboard()
        text = clipboard.text().strip()
        if text.isdigit() and len(text) == 6:
            for i, char in enumerate(text):
                self.digit_entries[i].setText(char)
            self.digit_entries[5].setFocus()

    def get_otp(self):
        return "".join([e.text() for e in self.digit_entries])
        
    def focus_first(self):
        if self.digit_entries:
            self.digit_entries[0].setFocus()

    def clear(self):
        for entry in self.digit_entries:
            entry.clear()
        self.focus_first()


class ModernOTPDialog(ModernDialog):
    def __init__(self, parent=None, title="Authentication Required", prompt="Enter 6-digit OTP:", ok_label="Verify & Continue", 
                 error_message=None, step=None, step_color=None, hint=None, expiry_text=None):
        super().__init__(parent, title, 450, 330, step, step_color)
        self.result = None
        self._otp_locked = False
        
        title_lbl = QLabel(title)
        title_lbl.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        title_lbl.setStyleSheet(f"color: {self.theme_colors['fg']}; background: transparent;")
        self.container_layout.addWidget(title_lbl)
        
        prompt_lbl = QLabel(prompt)
        prompt_lbl.setFont(QFont("Segoe UI", 10))
        prompt_lbl.setStyleSheet(f"color: {self.theme_colors['fg_secondary']}; background: transparent;")
        prompt_lbl.setWordWrap(True)
        self.container_layout.addWidget(prompt_lbl)
        
        self.otp_frame = OTPFrame(
            self,
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg'],
            entry_bg=self.theme_colors['entry_bg'],
            border_color=self.theme_colors['border'],
            focus_color=self.theme_colors['button_bg']
        )
        self.container_layout.addWidget(self.otp_frame, 0, Qt.AlignmentFlag.AlignHCenter)
        
        hint_text = hint or "Enter the code from your authenticator app"
        expiry_val = expiry_text or "Code refreshes every 30 seconds."
        
        hint_lbl = QLabel(f"{hint_text}\n{expiry_val}")
        hint_lbl.setFont(QFont("Segoe UI", 9))
        hint_lbl.setStyleSheet(f"color: {self.theme_colors['fg_secondary']}; background: transparent;")
        hint_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.container_layout.addWidget(hint_lbl)

        self.lockout_label = QLabel("")
        self.lockout_label.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        self.lockout_label.setStyleSheet("color: #f59e0b; background: transparent;")
        self.lockout_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lockout_label.hide()
        self.container_layout.addWidget(self.lockout_label)
        
        self.recovery_lbl = QLabel('<a href="#recovery" style="color:' + self.theme_colors['button_bg'] + ';">Or paste a recovery code</a>')
        self.recovery_lbl.setFont(QFont("Segoe UI", 9))
        self.recovery_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.recovery_lbl.linkActivated.connect(self._show_recovery_input)
        self.container_layout.addWidget(self.recovery_lbl)
        
        self.container_layout.addStretch()
        
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        cancel_bg = "#333333" if self.theme_colors.get('bg') == "#121212" else "#e2e6ea"
        cancel_hover = "#555555" if self.theme_colors.get('bg') == "#121212" else "#dae0e5"
        cancel_fg = "white" if self.theme_colors.get('bg') == "#121212" else "#2c3e50"
        
        self.cancel_btn = ModernButton(self, text="Cancel", command=self.reject, 
                                       bg_color=cancel_bg, hover_color=cancel_hover, fg_color=cancel_fg,
                                       width=120, height=45)
                                       
        self.ok_btn = ModernButton(self, text=ok_label, command=self.accept,
                                   bg_color=self.theme_colors['button_bg'], hover_color=self.theme_colors['button_hover'],
                                   width=220, height=45)
        self.ok_btn.setEnabled(False)
        
        btn_layout.addWidget(self.cancel_btn)
        btn_layout.addWidget(self.ok_btn)
        self.container_layout.addLayout(btn_layout)
        
        self.otp_frame.changed.connect(self._on_otp_change)
        self.otp_frame.otpCompleted.connect(self.accept)

        self.lockout_timer = QTimer(self)
        self.lockout_timer.setInterval(1000)
        self.lockout_timer.timeout.connect(self._update_lockout)
        QTimer.singleShot(0, self._update_lockout)
        
        QTimer.singleShot(100, self.otp_frame.focus_first)

    def _on_otp_change(self):
        otp = self.otp_frame.get_otp()
        self.ok_btn.setEnabled(not self._otp_locked and len(otp) == 6)

    def _update_lockout(self):
        from core.database import get_otp_lockout_remaining

        remaining = get_otp_lockout_remaining()
        self._otp_locked = remaining > 0
        self.otp_frame.setEnabled(not self._otp_locked)
        self.recovery_lbl.setEnabled(not self._otp_locked)
        self.ok_btn.setEnabled(not self._otp_locked and len(self.otp_frame.get_otp()) == 6)

        if self._otp_locked:
            minutes, seconds = divmod(remaining, 60)
            self.lockout_label.setText(
                f"Too many incorrect codes. Try again in {minutes:02d}:{seconds:02d}."
            )
            self.lockout_label.show()
            if not self.lockout_timer.isActive():
                self.lockout_timer.start()
        else:
            if self.lockout_timer.isActive():
                self.lockout_timer.stop()
            self.lockout_label.clear()
            self.lockout_label.hide()
            self.otp_frame.focus_first()

    def _show_recovery_input(self, link=""):
        recovery = ask_string(
            self, 
            "Use Recovery Code", 
            "Enter your 16-character recovery code:", 
            placeholder="XXXX-XXXX-XXXX-XXXX",
            ok_label="Recover & Continue"
        )
        if recovery:
            self.result = recovery
            super().accept()

    def accept(self):
        if self._otp_locked:
            return
        otp = self.otp_frame.get_otp()
        if len(otp) == 6:
            self.result = otp
            super().accept()
            
    def reject(self):
        self.result = None
        super().reject()


class ModernMessageDialog(ModernDialog):
    def __init__(self, parent, title, message, type="info", width=420, height=240, ok_label="OK"):
        super().__init__(parent, title, width, height)
        
        self.container_layout.setContentsMargins(24, 16, 24, 20)
        self.container_layout.setSpacing(10)
        
        icon_text = "\u2139\ufe0f"  # ℹ️  proper info emoji
        icon_color = self.theme_colors['button_bg']
        if type == "error":
            icon_text = "\u274c"  # ❌
            icon_color = "#e74c3c"
        elif type == "warning":
            icon_text = "\u26a0\ufe0f"  # ⚠️
            icon_color = "#f39c12"
        elif type == "success":
            icon_text = "\u2705"  # ✅  green checkmark
            icon_color = "#27ae60"
        elif type == "security":
            icon_text = "\U0001f6e1\ufe0f"  # 🛡️
            icon_color = "#3498db" 
            
        icon_lbl = QLabel(icon_text)
        icon_lbl.setFont(QFont("Segoe UI", 36))
        icon_lbl.setStyleSheet(f"color: {icon_color}; background: transparent; margin-bottom: -5px;")
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.container_layout.addWidget(icon_lbl)
        
        msg_lbl = QLabel(message)
        msg_lbl.setFont(QFont("Segoe UI", 11))
        msg_lbl.setStyleSheet(f"color: {self.theme_colors['fg']}; background: transparent;")
        msg_lbl.setWordWrap(True)
        msg_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.container_layout.addWidget(msg_lbl) # No stretch to keep it compact
        
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        btn_bg = "#00A0B4" if type == "success" else self.theme_colors['button_bg']
        btn_hover = "#008C9E" if type == "success" else self.theme_colors['button_hover']
        
        ok_btn = ModernButton(self, text=ok_label, command=self.accept,
                              bg_color=btn_bg, hover_color=btn_hover,
                              width=140, height=45)
        
        btn_layout.addWidget(ok_btn)
        btn_layout.addStretch()
        self.container_layout.addLayout(btn_layout)


class ModernGeneratedPasswordDialog(ModernDialog):
    def __init__(self, parent, password, icon="🔐", icon_color="#3498db"):
        super().__init__(parent, "Generated Password", width=500, height=420)
        self.result = False
        self.password = password
        
        icon_label = QLabel(icon)
        icon_label.setFont(QFont("Segoe UI", 32))
        icon_label.setStyleSheet(f"color: {icon_color}; background: transparent;")
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.container_layout.addWidget(icon_label)
        
        pwd_container = QWidget()
        pwd_container.setStyleSheet(f"""
            QWidget {{
                background-color: {self.theme_colors['entry_bg']};
                border: 1px solid {self.theme_colors['border']};
            }}
        """)
        pwd_layout = QHBoxLayout(pwd_container)
        pwd_layout.setContentsMargins(12, 8, 12, 8)
        
        self.pwd_entry = QLineEdit(password)
        self.pwd_entry.setEchoMode(QLineEdit.EchoMode.Password)
        self.pwd_entry.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        self.pwd_entry.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pwd_entry.setReadOnly(True)
        self.pwd_entry.setStyleSheet(f"background: transparent; color: {self.theme_colors['fg']}; border: none;")
        pwd_layout.addWidget(self.pwd_entry, 1)
        
        self.show_pwd = False
        self.toggle_btn = QPushButton("👁")
        self.toggle_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.toggle_btn.setFont(QFont("Segoe UI", 12))
        self.toggle_btn.setStyleSheet(f"background: transparent; color: {self.theme_colors['button_bg']}; border: none;")
        self.toggle_btn.clicked.connect(self._toggle_password)
        pwd_layout.addWidget(self.toggle_btn)
        
        self.container_layout.addWidget(pwd_container)
        
        msg_lbl = QLabel("Copy password to clipboard?\nThe clipboard will be cleared automatically after 15 seconds.")
        msg_lbl.setFont(QFont("Segoe UI", 11))
        msg_lbl.setStyleSheet(f"color: {self.theme_colors['fg']}; background: transparent;")
        msg_lbl.setWordWrap(True)
        msg_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.container_layout.addWidget(msg_lbl, 1)
        
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        cancel_bg = "#333333" if self.theme_colors.get('bg') == "#121212" else "#e2e6ea"
        cancel_hover = "#555555" if self.theme_colors.get('bg') == "#121212" else "#dae0e5"
        cancel_fg = "white" if self.theme_colors.get('bg') == "#121212" else "#2c3e50"
        
        self.no_btn = ModernButton(self, text="Cancel", command=self.reject, 
                                   bg_color=cancel_bg, hover_color=cancel_hover, fg_color=cancel_fg,
                                   width=120, height=45)
                                   
        self.yes_btn = ModernButton(self, text="Copy & Auto-Clear", command=self.accept,
                                    bg_color=self.theme_colors['button_bg'], hover_color=self.theme_colors['button_hover'],
                                    width=200, height=45)
                                    
        btn_layout.addWidget(self.no_btn)
        btn_layout.addWidget(self.yes_btn)
        self.container_layout.addLayout(btn_layout)

    def _toggle_password(self):
        self.show_pwd = not self.show_pwd
        if self.show_pwd:
            self.pwd_entry.setEchoMode(QLineEdit.EchoMode.Normal)
            self.toggle_btn.setText("🙈")
            self.toggle_btn.setStyleSheet(f"background: transparent; color: {self.theme_colors['fg_secondary']}; border: none;")
        else:
            self.pwd_entry.setEchoMode(QLineEdit.EchoMode.Password)
            self.toggle_btn.setText("👁")
            self.toggle_btn.setStyleSheet(f"background: transparent; color: {self.theme_colors['button_bg']}; border: none;")

    def accept(self):
        self.result = True
        super().accept()
        
    def reject(self):
        self.result = False
        super().reject()


# API functions mapping

def ask_string(parent, title, prompt, password=False, allow_empty=True, ok_label="OK", danger=False, warning=None, validation_match=None, placeholder=None, step=None, step_color=None):
    dialog = ModernInputDialog(parent, title, prompt, password, allow_empty=allow_empty, ok_label=ok_label, danger=danger, warning=warning, validation_match=validation_match, placeholder=placeholder, step=step, step_color=step_color)
    dialog.exec()
    return dialog.result

def ask_yesno(parent, title, message, icon="⚠", icon_color="#f39c12", yes_label="Yes", no_label="No", accent_type="primary"):
    lines = message.count('\n') + 1
    height = max(240, 200 + (lines * 22))
    dialog = ModernConfirmDialog(parent, title, message, height=height, icon=icon, icon_color=icon_color, yes_label=yes_label, no_label=no_label, accent_type=accent_type)
    dialog.exec()
    return dialog.result

def show_error(parent, title, message, ok_label="OK"):
    lines = message.count('\n') + 1
    height = max(220, 180 + (lines * 22))
    dialog = ModernMessageDialog(parent, title, message, type="error", height=height, ok_label=ok_label)
    dialog.exec()

def show_generated_password_dialog(parent, password):
    dialog = ModernGeneratedPasswordDialog(parent, password)
    dialog.exec()
    return dialog.result

def show_info(parent, title, message, ok_label="OK", type="info"):
    lines = message.count('\n') + 1
    height = max(220, 180 + (lines * 22))
    dialog = ModernMessageDialog(parent, title, message, type=type, height=height, ok_label=ok_label)
    dialog.exec()

def show_warning(parent, title, message, ok_label="OK"):
    lines = message.count('\n') + 1
    height = max(360, 240 + (lines * 25))
    dialog = ModernMessageDialog(parent, title, message, type="warning", height=height, ok_label=ok_label)
    dialog.exec()

def ask_otp(parent, title, prompt, ok_label="Verify Code", step=None, step_color=None, hint=None, expiry_text=None):
    dlg = ModernOTPDialog(parent, title, prompt, ok_label, step=step, step_color=step_color, hint=hint, expiry_text=expiry_text)
    return dlg.result if dlg.exec() else None
