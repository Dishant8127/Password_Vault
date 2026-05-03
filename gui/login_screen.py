import os
import ctypes
import math
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QFrame, QLineEdit, QPushButton, QGraphicsOpacityEffect)
from PyQt6.QtCore import (Qt, QTimer, QPropertyAnimation, QEasingCurve,
                          QPoint, QRectF, QPointF)
from PyQt6.QtGui import (QFont, QPixmap, QIcon, QCursor, QPainter, QColor,
                         QLinearGradient, QRadialGradient, QPen, QPainterPath,
                         QConicalGradient)

from gui.theme import get_theme, get_theme_colors, apply_title_bar_theme
from gui.components.buttons import ModernButton


class AnimatedLogoLabel(QLabel):
    """A QLabel that draws a pulsing glow ring around the logo icon."""

    def __init__(self, pixmap, parent=None):
        super().__init__(parent)
        self._pixmap = pixmap
        self._pulse = 0.0
        self._direction = 1
        self.setFixedSize(140, 140)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(30)

    def _tick(self):
        self._pulse += 0.04 * self._direction
        if self._pulse >= 1.0:
            self._direction = -1
        elif self._pulse <= 0.0:
            self._direction = 1
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Pulsing outer glow ring
        alpha = int(30 + 70 * self._pulse)
        glow_radius = 60 + 8 * self._pulse
        gradient = QRadialGradient(QPointF(70, 70), glow_radius)
        gradient.setColorAt(0.0, QColor(0, 229, 255, alpha))
        gradient.setColorAt(0.6, QColor(100, 80, 255, alpha // 2))
        gradient.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setBrush(gradient)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QRectF(70 - glow_radius, 70 - glow_radius,
                                   glow_radius * 2, glow_radius * 2))

        # Draw icon centered
        if self._pixmap and not self._pixmap.isNull():
            scaled = self._pixmap.scaled(96, 96, Qt.AspectRatioMode.KeepAspectRatio,
                                         Qt.TransformationMode.SmoothTransformation)
            x = (self.width() - scaled.width()) // 2
            y = (self.height() - scaled.height()) // 2
            painter.drawPixmap(x, y, scaled)
        else:
            painter.setFont(QFont("Segoe UI Emoji", 48))
            painter.setPen(QColor("#00E5FF"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "🔐")

        painter.end()


class GradientUnlockButton(QPushButton):
    """Premium gradient button with glow on hover."""

    def __init__(self, parent=None, text="Unlock Vault", command=None, width=360, height=52):
        super().__init__(text, parent)
        self.setFixedSize(width, height)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._hovered = False
        if command:
            self.clicked.connect(command)
        self._apply_style(False)

    def _apply_style(self, hovered):
        if hovered:
            self.setStyleSheet("""
                QPushButton {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                        stop:0 #00d4ff, stop:1 #7b4fff);
                    color: #ffffff;
                    border-radius: 26px;
                    border: none;
                    font-family: 'Segoe UI';
                    font-size: 13pt;
                    font-weight: bold;
                    letter-spacing: 1px;
                }
            """)
        else:
            self.setStyleSheet("""
                QPushButton {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                        stop:0 #00b4d8, stop:1 #5a3ff5);
                    color: #ffffff;
                    border-radius: 26px;
                    border: none;
                    font-family: 'Segoe UI';
                    font-size: 13pt;
                    font-weight: bold;
                    letter-spacing: 1px;
                }
            """)

    def enterEvent(self, event):
        self._hovered = True
        self._apply_style(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self._apply_style(False)
        super().leaveEvent(event)


class ModernLoginScreen(QWidget):
    """Premium glassmorphism login screen."""

    def __init__(self, root_window, on_success, on_cancel=None, is_fresh_install=False):
        super().__init__(root_window)
        self.root_window = root_window
        self.on_success = on_success
        self.on_cancel = on_cancel
        self.is_fresh_install = is_fresh_install
        self._showing = False

        self.current_theme = get_theme()
        self.theme_colors = get_theme_colors(self.current_theme)
        self.is_dark = self.current_theme == "dark"

        apply_title_bar_theme(self.root_window, is_dark=self.is_dark)
        self.root_window.setWindowTitle("Password Vault")

        if hasattr(self.root_window, 'setCentralWidget'):
            self.root_window.setCentralWidget(self)

        try:
            from core.app_context import get_resource_path
            asset_dir = get_resource_path("assets")
            logo_path = os.path.join(asset_dir, "icon.png")
            if not os.path.exists(logo_path):
                logo_path = os.path.join(asset_dir, "icon.ico")
            self.icon_logo = QPixmap(logo_path)
        except Exception:
            self.icon_logo = None

        self._create_ui()
        self._animate_fade_in()
        QTimer.singleShot(300, self.pw_entry.setFocus)

    def _create_ui(self):
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(0, 0, 0, 0)

        # ── Card ──────────────────────────────────────────────────
        if self.is_dark:
            card_bg = "rgba(22, 33, 62, 0.82)"
            card_border = "rgba(0, 229, 255, 0.18)"
        else:
            card_bg = "rgba(255, 255, 255, 0.78)"
            card_border = "rgba(100, 100, 255, 0.18)"

        self.card = QFrame()
        self.card.setFixedWidth(560)
        self.card.setStyleSheet(f"""
            QFrame {{
                background-color: {card_bg};
                border: 1.5px solid {card_border};
                border-radius: 24px;
            }}
        """)

        self.card_effect = QGraphicsOpacityEffect()
        self.card.setGraphicsEffect(self.card_effect)
        self.card_effect.setOpacity(0.0)

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(60, 44, 60, 44)
        card_layout.setSpacing(0)

        # ── Animated Logo ─────────────────────────────────────────
        logo_widget = AnimatedLogoLabel(self.icon_logo)
        card_layout.addWidget(logo_widget, alignment=Qt.AlignmentFlag.AlignCenter)
        card_layout.addSpacing(18)

        # ── Title ─────────────────────────────────────────────────
        title_lbl = QLabel("Password Vault")
        title_lbl.setFont(QFont("Segoe UI", 34, QFont.Weight.Bold))
        title_lbl.setStyleSheet(f"""
            color: {self.theme_colors['fg']};
            border: none;
            background: transparent;
            letter-spacing: 2px;
        """)
        title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(title_lbl)
        card_layout.addSpacing(6)

        # ── Subtitle ──────────────────────────────────────────────
        sub_fg = "#a78bfa" if self.is_dark else "#6366f1"
        sub_text = "Restore or Setup New Vault" if self.is_fresh_install else "Secure Password Manager"
        self.sub_lbl = QLabel(sub_text)
        self.sub_lbl.setFont(QFont("Segoe UI", 11))
        self.sub_lbl.setStyleSheet(f"color: {sub_fg}; border: none; background: transparent;")
        self.sub_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(self.sub_lbl)
        card_layout.addSpacing(36)

        # ── Password Label ────────────────────────────────────────
        self.pw_lbl = QLabel("Master Password")
        self.pw_lbl.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        self.pw_lbl.setStyleSheet(f"color: {self.theme_colors['fg']}; border: none; background: transparent;")
        card_layout.addWidget(self.pw_lbl)
        card_layout.addSpacing(8)

        # ── Input Field (pill shape) ──────────────────────────────
        entry_bg = self.theme_colors['entry_bg']
        entry_border_normal = "rgba(100,100,255,0.25)" if not self.is_dark else "rgba(0,229,255,0.2)"

        self.entry_frame = QFrame()
        self.entry_frame.setMinimumHeight(56)
        self.entry_frame.setStyleSheet(f"""
            QFrame {{
                background-color: {entry_bg};
                border: 1.5px solid {entry_border_normal};
                border-radius: 28px;
            }}
        """)
        self._entry_border_normal = entry_border_normal
        entry_layout = QHBoxLayout(self.entry_frame)
        entry_layout.setContentsMargins(20, 6, 12, 6)
        entry_layout.setSpacing(8)

        self.pw_entry = QLineEdit()
        self.pw_entry.setEchoMode(QLineEdit.EchoMode.Password)
        self.pw_entry.setFont(QFont("Segoe UI", 12))
        self.pw_entry.setStyleSheet(f"""
            QLineEdit {{
                background-color: transparent;
                color: {self.theme_colors['entry_fg']};
                border: none;
            }}
        """)
        self.pw_entry.setMinimumWidth(280)
        self.pw_entry.returnPressed.connect(self._handle_login)
        entry_layout.addWidget(self.pw_entry)

        self.toggle_btn = QPushButton("👁")
        self.toggle_btn.setFont(QFont("Segoe UI Emoji", 15))
        self.toggle_btn.setFixedSize(40, 40)
        self.toggle_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.toggle_btn.setStyleSheet(
            f"background: transparent; color: {self.theme_colors['fg']}; border: none;"
        )
        self.toggle_btn.clicked.connect(self._toggle_password)
        entry_layout.addWidget(self.toggle_btn)

        card_layout.addWidget(self.entry_frame)
        self.pw_entry.installEventFilter(self)

        # ── Status / Caps warning ─────────────────────────────────
        self.status_label = QLabel("")
        self.status_label.setFont(QFont("Segoe UI", 9))
        self.status_label.setStyleSheet("color: #e74c3c; border: none; background: transparent;")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(self.status_label)

        self.caps_warning = QLabel("⚠️ CAPS LOCK IS ON")
        self.caps_warning.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        self.caps_warning.setStyleSheet("color: #f39c12; border: none; background: transparent;")
        self.caps_warning.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.caps_warning.hide()
        card_layout.addWidget(self.caps_warning)

        card_layout.addSpacing(22)

        # ── Gradient Unlock Button ────────────────────────────────
        btn_text = "  🔄  Restore & Unlock" if self.is_fresh_install else "  🔓  Unlock Vault"
        self.login_btn = GradientUnlockButton(
            self,
            text=btn_text,
            command=self._handle_login,
            width=420,
            height=52
        )
        card_layout.addWidget(self.login_btn, alignment=Qt.AlignmentFlag.AlignCenter)

        card_layout.addSpacing(14)

        if self.is_fresh_install:
            restore_lbl = QLabel("Already have a backup? Browse to Restore")
            restore_lbl.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
            restore_lbl.setStyleSheet("color: #2ecc71; border: none; background: transparent;")
            restore_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            restore_lbl.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            restore_lbl.mousePressEvent = lambda e: self._handle_manual_restore()
            card_layout.addWidget(restore_lbl)
        else:
            recovery_lbl = QLabel("Forgot password? Use Recovery Code")
            recovery_lbl.setFont(QFont("Segoe UI", 9))
            recovery_lbl.setStyleSheet("color: #00BCD4; border: none; background: transparent;")
            recovery_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            recovery_lbl.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            recovery_lbl.mousePressEvent = lambda e: self._handle_recovery()
            card_layout.addWidget(recovery_lbl)

        card_layout.addSpacing(28)

        # ── AES Badge ─────────────────────────────────────────────
        badge_frame = QFrame()
        badge_frame.setStyleSheet("""
            QFrame {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 rgba(16,42,26,0.9), stop:1 rgba(20,40,60,0.9));
                border: 1px solid #27ae60;
                border-radius: 10px;
            }
        """)
        badge_layout = QHBoxLayout(badge_frame)
        badge_layout.setContentsMargins(14, 6, 14, 6)
        badge_layout.setSpacing(6)

        lock_lbl = QLabel("🔒")
        lock_lbl.setFont(QFont("Segoe UI Emoji", 9))
        lock_lbl.setStyleSheet("border: none; background: transparent; color: #2ecc71;")
        badge_layout.addWidget(lock_lbl)

        aes_lbl = QLabel("256-bit AES Encrypted  ·  Local Storage  ·  Zero Cloud")
        aes_lbl.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        aes_lbl.setStyleSheet("color: #2ecc71; border: none; background: transparent;")
        badge_layout.addWidget(aes_lbl)

        card_layout.addWidget(badge_frame, alignment=Qt.AlignmentFlag.AlignCenter)

        # ── Center card in window ─────────────────────────────────
        self.main_layout.addStretch(1)
        h_layout = QHBoxLayout()
        h_layout.addStretch(1)
        h_layout.addWidget(self.card)
        h_layout.addStretch(1)
        self.main_layout.addLayout(h_layout)
        self.main_layout.addStretch(1)

        # ── Corner labels ─────────────────────────────────────────
        self.version_lbl = QLabel("v1.0.0", self)
        self.version_lbl.setFont(QFont("Segoe UI", 8))
        self.version_lbl.setStyleSheet("color: rgba(128,128,128,0.6); background: transparent;")

        try:
            from core.prefs import get_last_login
            last_login = get_last_login()
            if last_login:
                self.last_login_lbl = QLabel(f"Last login: {last_login}", self)
                self.last_login_lbl.setFont(QFont("Segoe UI", 8))
                self.last_login_lbl.setStyleSheet(
                    "color: rgba(128,128,128,0.7); background: transparent;"
                )
            else:
                self.last_login_lbl = None
        except Exception:
            self.last_login_lbl = None

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'version_lbl') and self.version_lbl:
            self.version_lbl.adjustSize()
            self.version_lbl.move(self.width() - self.version_lbl.width() - 20,
                                  self.height() - self.version_lbl.height() - 20)
        if hasattr(self, 'last_login_lbl') and self.last_login_lbl:
            self.last_login_lbl.adjustSize()
            self.last_login_lbl.move(20, self.height() - self.last_login_lbl.height() - 20)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        if self.is_dark:
            # Deep navy-to-purple-to-dark gradient
            gradient = QLinearGradient(0, 0, self.width(), self.height())
            gradient.setColorAt(0.0, QColor("#0f0c29"))
            gradient.setColorAt(0.5, QColor("#302b63"))
            gradient.setColorAt(1.0, QColor("#24243e"))
        else:
            # Soft blue-to-lavender gradient
            gradient = QLinearGradient(0, 0, self.width(), self.height())
            gradient.setColorAt(0.0, QColor("#e0eafc"))
            gradient.setColorAt(0.5, QColor("#d6d4f0"))
            gradient.setColorAt(1.0, QColor("#cfdef3"))

        painter.fillRect(self.rect(), gradient)

        # Subtle dot grid (much lighter than old line grid)
        dot_color = QColor(180, 180, 255, 20) if self.is_dark else QColor(100, 100, 200, 15)
        painter.setPen(dot_color)
        step = 40
        for x in range(step, self.width(), step):
            for y in range(step, self.height(), step):
                painter.drawPoint(x, y)

        # Subtle radial glow center-left for depth
        glow = QRadialGradient(QPointF(self.width() * 0.15, self.height() * 0.5),
                               self.width() * 0.55)
        if self.is_dark:
            glow.setColorAt(0.0, QColor(100, 80, 255, 40))
        else:
            glow.setColorAt(0.0, QColor(150, 130, 255, 25))
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setBrush(glow)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRect(self.rect())

        painter.end()

    def eventFilter(self, obj, event):
        if obj == self.pw_entry:
            if event.type() == event.Type.FocusIn:
                self.entry_frame.setStyleSheet(f"""
                    QFrame {{
                        background-color: {self.theme_colors['entry_bg']};
                        border: 2px solid #00E5FF;
                        border-radius: 28px;
                    }}
                """)
                self._check_caps_lock()
            elif event.type() == event.Type.FocusOut:
                self.entry_frame.setStyleSheet(f"""
                    QFrame {{
                        background-color: {self.theme_colors['entry_bg']};
                        border: 1.5px solid {self._entry_border_normal};
                        border-radius: 28px;
                    }}
                """)
                self._check_caps_lock()
            elif event.type() in (event.Type.KeyPress, event.Type.KeyRelease):
                self._check_caps_lock()
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self._handle_cancel()
        super().keyPressEvent(event)

    def _check_caps_lock(self):
        try:
            hllDll = ctypes.WinDLL("User32.dll")
            VK_CAPITAL = 0x14
            is_on = hllDll.GetKeyState(VK_CAPITAL) & 1
            if is_on:
                self.caps_warning.show()
            else:
                self.caps_warning.hide()
        except Exception:
            pass

    def _toggle_password(self):
        if self._showing:
            self.pw_entry.setEchoMode(QLineEdit.EchoMode.Password)
            self.toggle_btn.setText("👁")
        else:
            self.pw_entry.setEchoMode(QLineEdit.EchoMode.Normal)
            self.toggle_btn.setText("🙈")
        self._showing = not self._showing

    def _animate_fade_in(self):
        self.fade_anim = QPropertyAnimation(self.card_effect, b"opacity")
        self.fade_anim.setDuration(500)
        self.fade_anim.setStartValue(0.0)
        self.fade_anim.setEndValue(1.0)
        self.fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.fade_anim.start()

    def shake_error(self):
        self.entry_frame.setStyleSheet(f"""
            QFrame {{
                background-color: {self.theme_colors['entry_bg']};
                border: 2px solid #e74c3c;
                border-radius: 28px;
            }}
        """)
        self.shake_anim = QPropertyAnimation(self.card, b"pos")
        self.shake_anim.setDuration(400)
        base_pos = self.card.pos()
        self.shake_anim.setKeyValueAt(0.0, base_pos)
        self.shake_anim.setKeyValueAt(0.1, base_pos + QPoint(10, 0))
        self.shake_anim.setKeyValueAt(0.3, base_pos - QPoint(10, 0))
        self.shake_anim.setKeyValueAt(0.5, base_pos + QPoint(8, 0))
        self.shake_anim.setKeyValueAt(0.7, base_pos - QPoint(8, 0))
        self.shake_anim.setKeyValueAt(0.9, base_pos + QPoint(4, 0))
        self.shake_anim.setKeyValueAt(1.0, base_pos)
        self.shake_anim.start()

    def _handle_login(self):
        password = self.pw_entry.text()
        if password:
            self.on_success(password)

    def _handle_recovery(self):
        from gui.modern_dialogs import show_info
        show_info(
            self.root_window, "Recovery Instructions",
            "To use a Recovery Code, please close the application and place your backup `.vault` or `.pdf` securely, then relaunch.",
            ok_label="Understood"
        )

    def _handle_manual_restore(self):
        from PyQt6.QtWidgets import QFileDialog
        from core.backup import restore_from_vault, Requires2FAError
        from gui.modern_dialogs import show_info, show_error, ask_otp
        from core.config import BACKUP_DIR
        
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select Vault Backup", BACKUP_DIR, "Vault Files (*.vault);;All Files (*)"
        )
        
        if file_path:
            password = self.pw_entry.text()
            if not password:
                show_error(self, "Password Required", "Please enter your previous Master Password first.")
                self.pw_entry.setFocus()
                return
            
            try:
                count = restore_from_vault(password, file_path)
                show_info(self, "Restore Successful", f"Successfully restored {count} entries! ✅", type="success")
                self.on_success(password)
            except ValueError:
                show_error(self, "Restore Failed", "Incorrect Master Password for this backup.")
            except Requires2FAError:
                otp_code = ask_otp(self, "2FA Required", "This backup is protected by 2FA.\nEnter code:")
                if otp_code:
                    try:
                        count = restore_from_vault(password, file_path, otp_code=otp_code)
                        show_info(self, "Restore Successful", f"Successfully restored {count} entries! ✅", type="success")
                        self.on_success(password)
                    except Exception as e:
                        show_error(self, "Restore Failed", str(e))
            except Exception as e:
                show_error(self, "Error", f"Could not restore: {e}")

    def _handle_cancel(self):
        if self.on_cancel:
            self.on_cancel()
        else:
            from PyQt6.QtWidgets import QApplication
            QApplication.quit()