import os
import ctypes
import math
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QFrame, QLineEdit, QPushButton, QGraphicsOpacityEffect)
from PyQt6.QtCore import (Qt, QTimer, QPropertyAnimation, QEasingCurve,
                          QPoint, QRectF, QPointF)
from PyQt6.QtGui import (QFont, QPixmap, QImage, QIcon, QCursor, QPainter, QColor,
                         QLinearGradient, QRadialGradient, QPen, QPainterPath,
                         QConicalGradient)

from gui.theme import get_theme, get_theme_colors, apply_title_bar_theme
from gui.components.buttons import ModernButton


class AnimatedLogoLabel(QLabel):
    """A QLabel that draws a pulsing glow ring around the logo icon."""

    def __init__(self, pixmap, parent=None, is_dark=True):
        super().__init__(parent)
        self._pixmap = pixmap
        self._pulse = 0.0
        self._direction = 1
        self._is_dark = is_dark
        
        # Even more compact height
        side = 280
        self.setFixedSize(side, 200)

        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet("background: transparent; border: none;")  # remove outer white box and any border

        self._pixmap = pixmap

        # FAST sampled content detection to trim empty side space without hanging
        self._content_ratio = self._detect_content_ratio_fast(self._pixmap)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(30)

    @staticmethod
    def _detect_content_ratio_fast(pixmap):
        """Sampled scan to find content bounds quickly."""
        if pixmap is None or pixmap.isNull():
            return (0.0, 0.0, 1.0, 1.0)
        img = pixmap.toImage().convertToFormat(QImage.Format.Format_RGBA8888)
        w, h = img.width(), img.height()
        
        # Sample every Nth pixel for speed on huge images
        step = max(1, w // 100)
        left, top, right, bottom = w, h, 0, 0
        
        has_content = False
        for y in range(0, h, step):
            for x in range(0, w, step):
                c = img.pixelColor(x, y)
                # Content is anything not transparent
                if c.alpha() > 10:
                    left = min(left, x)
                    top = min(top, y)
                    right = max(right, x)
                    bottom = max(bottom, y)
                    has_content = True
        
        if not has_content:
            return (0.0, 0.0, 1.0, 1.0)
            
        return (left/w, top/h, right/w, bottom/h)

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
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        # ── Step 1: compute icon geometry ─────────────────────────
        icon_x, icon_y, icon_w, icon_h = 0, 0, self.width(), self.height()

        if self._pixmap and not self._pixmap.isNull():
            dpr  = self.devicePixelRatioF()
            # Draw at 100% of widget size to maximize logo impact
            target_w = int(self.width() * dpr)
            target_h = int(self.height() * dpr)

            scaled = self._pixmap.scaled(
                target_w, target_h,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            )
            scaled.setDevicePixelRatio(dpr)

            lw = scaled.width()  / dpr
            lh = scaled.height() / dpr
            icon_x = int((self.width()  - lw) / 2)
            icon_y = int((self.height() - lh) / 2)
            icon_w = int(lw)
            icon_h = int(lh)

        # ── Step 2: (Removed ring/glow as requested) ─────────────
        pass

        # ── Step 3: draw icon ─────────────────────────────────────
        if self._pixmap and not self._pixmap.isNull():
            painter.drawPixmap(icon_x, icon_y, scaled)
        else:
            painter.setFont(QFont("Segoe UI Emoji", 48))
            painter.setPen(QColor("#6366f1" if not self._is_dark else "#00E5FF"))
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

    def __init__(self, root_window, on_success, on_cancel=None, is_fresh_install=False, has_backup=False):
        super().__init__(root_window)
        self.root_window = root_window
        self.on_success = on_success
        self.on_cancel = on_cancel
        self.is_fresh_install = is_fresh_install
        self.has_backup = has_backup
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
            # Use ONLY logo.png
            logo_path = get_resource_path("assets/logo.png")
            self.icon_logo = QPixmap(logo_path) if os.path.exists(logo_path) else None
        except Exception:
            self.icon_logo = None

        self._create_ui()
        self.lockout_timer = QTimer(self)
        self.lockout_timer.setInterval(1000)
        self.lockout_timer.timeout.connect(self.update_login_lockout)
        self._animate_fade_in()
        QTimer.singleShot(0, self.update_login_lockout)
        QTimer.singleShot(300, self.pw_entry.setFocus)

    def _create_ui(self):
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(0, 0, 0, 0)

        # ── Card ──────────────────────────────────────────────────
        if self.is_dark:
            card_bg = "rgba(22, 33, 62, 0.82)"
            card_border = "rgba(0, 229, 255, 0.18)"
        else:
            card_bg = "rgba(248, 247, 255, 0.90)"  # Very light purple tint
            card_border = "rgba(100, 100, 255, 0.25)"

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
        card_layout.setContentsMargins(60, 30, 60, 30)
        card_layout.setSpacing(0)

        # ── Animated Logo ─────────────────────────────────────────
        if self.icon_logo:
            logo_widget = AnimatedLogoLabel(self.icon_logo, is_dark=self.is_dark)
            card_layout.addWidget(logo_widget, alignment=Qt.AlignmentFlag.AlignCenter)
            card_layout.addSpacing(-20)  # Pull title upwards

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
        if self.is_fresh_install:
            sub_text = "Cloud Restore Mode" if self.has_backup else "Create Your Secure Vault"
        else:
            sub_text = "Secure Password Manager"
        self.sub_lbl = QLabel(sub_text)
        self.sub_lbl.setFont(QFont("Segoe UI", 11))
        self.sub_lbl.setStyleSheet(f"color: {sub_fg}; border: none; background: transparent;")
        self.sub_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(self.sub_lbl)
        card_layout.addSpacing(36)

        # ── Password Label ────────────────────────────────────────
        if self.is_fresh_install:
            pw_lbl_text = "Enter Backup Password" if self.has_backup else "Set New Master Password"
        else:
            pw_lbl_text = "Master Password"
        self.pw_lbl = QLabel(pw_lbl_text)
        self.pw_lbl.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        self.pw_lbl.setStyleSheet(f"color: {self.theme_colors['fg']}; border: none; background: transparent;")
        card_layout.addWidget(self.pw_lbl)
        card_layout.addSpacing(8)

        # ── Input Field (pill shape) ──────────────────────────────
        entry_bg = self.theme_colors['entry_bg']
        if not self.is_dark:
            entry_bg = "#ffffff"  # Solid white input over tinted card
            entry_border_normal = "rgba(100,100,200,0.5)"
        else:
            entry_border_normal = "rgba(0,229,255,0.2)"
        self._entry_bg = entry_bg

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

        self.confirm_entry = None
        self.confirm_frame = None
        self.confirm_toggle = None
        if self.is_fresh_install and not self.has_backup:
            card_layout.addSpacing(10)
            self.confirm_frame = QFrame()
            self.confirm_frame.setMinimumHeight(56)
            self.confirm_frame.setStyleSheet(f"""
                QFrame {{
                    background-color: {entry_bg};
                    border: 1.5px solid {entry_border_normal};
                    border-radius: 28px;
                }}
            """)
            confirm_layout = QHBoxLayout(self.confirm_frame)
            confirm_layout.setContentsMargins(20, 6, 12, 6)
            confirm_layout.setSpacing(8)

            self.confirm_entry = QLineEdit(self.confirm_frame)
            self.confirm_entry.setEchoMode(QLineEdit.EchoMode.Password)
            self.confirm_entry.setPlaceholderText("Confirm Master Password")
            self.confirm_entry.setFont(QFont("Segoe UI", 12))
            self.confirm_entry.setStyleSheet(f"""
                QLineEdit {{
                    background-color: transparent;
                    color: {self.theme_colors['entry_fg']};
                    border: none;
                    padding: 0;
                }}
            """)
            self.confirm_entry.installEventFilter(self)
            confirm_layout.addWidget(self.confirm_entry, 1)

            self._confirm_showing = False
            self.confirm_toggle = QPushButton("👁")
            self.confirm_toggle.setFont(QFont("Segoe UI Emoji", 15))
            self.confirm_toggle.setFixedSize(40, 40)
            self.confirm_toggle.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            self.confirm_toggle.setStyleSheet(
                f"background: transparent; color: {self.theme_colors['fg']}; border: none;"
            )
            self.confirm_toggle.clicked.connect(self._toggle_confirm_password)
            confirm_layout.addWidget(self.confirm_toggle)

            card_layout.addWidget(self.confirm_frame)
            self.confirm_entry.returnPressed.connect(self._handle_login)

        # ── Status / Caps warning ─────────────────────────────────
        self.status_label = QLabel("")
        self.status_label.setFont(QFont("Segoe UI", 9))
        self.status_label.setStyleSheet("color: #e74c3c; border: none; background: transparent;")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(self.status_label)

        self.lockout_label = QLabel("")
        self.lockout_label.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        self.lockout_label.setStyleSheet("color: #f59e0b; border: none; background: transparent;")
        self.lockout_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lockout_label.hide()
        card_layout.addWidget(self.lockout_label)

        self.caps_warning = QLabel("⚠️ CAPS LOCK IS ON")
        self.caps_warning.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        self.caps_warning.setStyleSheet("color: #f39c12; border: none; background: transparent;")
        self.caps_warning.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.caps_warning.hide()
        card_layout.addWidget(self.caps_warning)

        card_layout.addSpacing(22)

        # ── Gradient Unlock Button ────────────────────────────────
        if self.is_fresh_install:
            if self.has_backup:
                btn_text = "   Restore & Unlock"
            else:
                btn_text = "   Create New Vault"
        else:
            btn_text = "   Unlock Vault"
            
        self.login_btn = GradientUnlockButton(
            self,
            text=btn_text,
            command=self._handle_login,
            width=420,
            height=52
        )
        self._default_login_btn_text = btn_text
        try:
            from core.app_context import get_resource_path
            from PyQt6.QtCore import QSize
            self.login_btn.setIcon(QIcon(get_resource_path("assets/lock.svg")))
            self.login_btn.setIconSize(QSize(20, 20))
        except Exception:
            pass
            
        card_layout.addWidget(self.login_btn, alignment=Qt.AlignmentFlag.AlignCenter)

        card_layout.addSpacing(14)

        if not self.is_fresh_install:
            recovery_lbl = QLabel("Forgot password? Use Recovery Code")
            recovery_lbl.setFont(QFont("Segoe UI", 9))
            recovery_lbl.setStyleSheet("color: #00BCD4; border: none; background: transparent;")
            recovery_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            recovery_lbl.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            recovery_lbl.mousePressEvent = lambda e: self._handle_recovery()
            card_layout.addWidget(recovery_lbl)
            card_layout.addSpacing(8)

        # Sub-link: let the user browse for a backup file. Shown even when a
        # vault already exists (e.g. after a factory reset + new setup), so an
        # old backup can always be restored.
        restore_lbl = QLabel("Already have a backup? Click here to Browse & Restore")
        restore_lbl.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        restore_lbl.setStyleSheet("color: #2ecc71; border: none; background: transparent;")
        restore_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        restore_lbl.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        restore_lbl.mousePressEvent = lambda e: self._handle_manual_restore()
        card_layout.addWidget(restore_lbl)

        card_layout.addSpacing(28)

        # ── AES Badge ─────────────────────────────────────────────
        badge_frame = QFrame()
        if self.is_dark:
            badge_style = """
                QFrame {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                        stop:0 rgba(16,42,26,0.9), stop:1 rgba(20,40,60,0.9));
                    border: 1px solid #27ae60;
                    border-radius: 10px;
                }
            """
            badge_text_color = "#2ecc71"
        else:
            badge_style = """
                QFrame {
                    background: rgba(230, 255, 240, 0.9);
                    border: 1px solid #27ae60;
                    border-radius: 10px;
                }
            """
            badge_text_color = "#145c32"

        badge_frame.setStyleSheet(badge_style)
        badge_layout = QHBoxLayout(badge_frame)
        badge_layout.setContentsMargins(14, 6, 14, 6)
        badge_layout.setSpacing(6)

        lock_lbl = QLabel("🔒")
        lock_lbl.setFont(QFont("Segoe UI Emoji", 9))
        lock_lbl.setStyleSheet(f"border: none; background: transparent; color: {badge_text_color};")
        badge_layout.addWidget(lock_lbl)

        aes_lbl = QLabel("256-bit AES Encrypted  ·  Local Storage  ·  Zero Cloud")
        aes_lbl.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        aes_lbl.setStyleSheet(f"color: {badge_text_color}; border: none; background: transparent;")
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
        from core.config import APP_VERSION
        self.version_lbl = QLabel(f"v{APP_VERSION}", self)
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
        if obj == self.pw_entry or obj == self.confirm_entry:
            frame = self.entry_frame if obj == self.pw_entry else self.confirm_frame
            if event.type() == event.Type.FocusIn:
                frame.setStyleSheet(f"""
                    QFrame {{
                        background-color: {self._entry_bg};
                        border: 2px solid #00E5FF;
                        border-radius: 28px;
                    }}
                """)
                if obj == self.pw_entry:
                    self._check_caps_lock()
            elif event.type() == event.Type.FocusOut:
                frame.setStyleSheet(f"""
                    QFrame {{
                        background-color: {self._entry_bg};
                        border: 1.5px solid {self._entry_border_normal};
                        border-radius: 28px;
                    }}
                """)
                if obj == self.pw_entry:
                    self._check_caps_lock()
            elif obj == self.pw_entry and event.type() in (event.Type.KeyPress, event.Type.KeyRelease):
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

    def _toggle_confirm_password(self):
        if self.confirm_entry is None:
            return
        self._confirm_showing = not self._confirm_showing
        self.confirm_entry.setEchoMode(
            QLineEdit.EchoMode.Normal if self._confirm_showing else QLineEdit.EchoMode.Password
        )
        self.confirm_toggle.setText("🙈" if self._confirm_showing else "👁")
        self.confirm_toggle.setStyleSheet(
            f"background: transparent; color: {self.theme_colors['fg']}; border: none;"
        )

    def _animate_fade_in(self):
        self.fade_anim = QPropertyAnimation(self.card_effect, b"opacity")
        self.fade_anim.setDuration(500)
        self.fade_anim.setStartValue(0.0)
        self.fade_anim.setEndValue(1.0)
        self.fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.fade_anim.start()

    def update_login_lockout(self, remaining=None):
        """Show persistent login lockout time and re-enable the form at expiry."""
        from core.database import get_login_lockout_remaining

        was_locked = getattr(self, "_login_locked", False)
        seconds_left = get_login_lockout_remaining() if remaining is None else max(0, int(remaining))
        locked = seconds_left > 0
        self._login_locked = locked
        self.pw_entry.setEnabled(not locked)
        self.login_btn.setEnabled(not locked)
        if self.confirm_entry is not None:
            self.confirm_entry.setEnabled(not locked)
        if self.confirm_toggle is not None:
            self.confirm_toggle.setEnabled(not locked)

        if locked:
            if not was_locked:
                self.pw_entry.clear()
                if self.confirm_entry is not None:
                    self.confirm_entry.clear()
            minutes, seconds = divmod(seconds_left, 60)
            self.lockout_label.setText(
                f"Too many incorrect passwords. Try again in {minutes:02d}:{seconds:02d}."
            )
            self.lockout_label.show()
            self.login_btn.setText(f"Try again in {minutes:02d}:{seconds:02d}")
            if not self.lockout_timer.isActive():
                self.lockout_timer.start()
        else:
            if self.lockout_timer.isActive():
                self.lockout_timer.stop()
            self.lockout_label.clear()
            self.lockout_label.hide()
            self.login_btn.setText(self._default_login_btn_text)
            if was_locked:
                self.pw_entry.setFocus()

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
        if self.confirm_entry is not None:
            if password != self.confirm_entry.text():
                self.status_label.setText("Passwords do not match. Please enter the same password in both fields.")
                self.confirm_entry.setFocus()
                return
            from core.utils import is_master_password_acceptable
            if not is_master_password_acceptable(password):
                self.status_label.setText(
                    "Use a varied 12+ character password or a varied 20+ character passphrase."
                )
                return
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
        from core.crypto import SecretKeyRequired
        from gui.secret_key_ui import recover_with_secret_key
        from core.database import fetch_entries_for_backup
        from gui.modern_dialogs import show_info, show_error, ask_otp, ask_yesno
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
            
            # A restore over an existing vault replaces its entries (and its
            # salt), so make sure that is what the user actually wants.
            # Include Recycle Bin entries too: restore changes the salt, so
            # any existing encrypted row must be replaced or re-keyed.
            clear_existing = (
                not self.is_fresh_install
                or bool(fetch_entries_for_backup(fake=False))
            )
            if clear_existing:
                if not ask_yesno(
                    self, "Replace Current Vault?",
                    "Restoring this backup will permanently replace everything "
                    "currently in your vault — entries, Recycle Bin, settings "
                    "and history.\n\nContinue with the restore?",
                    yes_label="Yes, Restore", no_label="Cancel", accent_type="info"
                ):
                    return
            
            try:
                count = restore_from_vault(password, file_path, clear_existing=clear_existing)
                show_info(self, "Restore Successful", f"Successfully restored {count} entries! ✅", type="success")
                self.on_success(password)
            except ValueError:
                show_error(self, "Restore Failed", "Incorrect Master Password for this backup.")
            except SecretKeyRequired:
                sk = recover_with_secret_key(self, "This backup was protected with a Secret Key.")
                if sk:
                    try:
                        count = restore_from_vault(password, file_path, clear_existing=clear_existing, secret_key=sk)
                        show_info(self, "Restore Successful", f"Successfully restored {count} entries! ✅", type="success")
                        self.on_success(password)
                    except Exception as e:
                        show_error(self, "Restore Failed", str(e))
            except Requires2FAError:
                otp_code = ask_otp(self, "2FA Required", "This backup is protected by 2FA.\nEnter code:")
                if otp_code:
                    try:
                        count = restore_from_vault(password, file_path, clear_existing=clear_existing, otp_code=otp_code)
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
