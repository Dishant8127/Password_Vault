"""
EmptyVaultWidget — Illustrated empty state with CTA for the vault screen.
Shows when no passwords exist or search returns nothing.
"""
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QLabel, QPushButton,
                             QGraphicsDropShadowEffect, QFrame)
from PyQt6.QtCore import Qt, QPropertyAnimation, QEasingCurve, QRectF, QPointF
from PyQt6.QtGui import (QFont, QColor, QPainter, QPen, QBrush, QPainterPath,
                          QLinearGradient, QRadialGradient)


class EmptyVaultIllustration(QWidget):
    """Custom painted illustration for empty vault state."""

    def __init__(self, parent=None, is_dark=True):
        super().__init__(parent)
        self.is_dark = is_dark
        self.setFixedSize(200, 180)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        cx, cy = w // 2, h // 2

        # Background glow
        glow = QRadialGradient(QPointF(cx, cy), 80)
        if self.is_dark:
            glow.setColorAt(0.0, QColor(0, 180, 216, 30))
            glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        else:
            glow.setColorAt(0.0, QColor(0, 180, 216, 20))
            glow.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(glow)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(cx, cy), 80, 80)

        # Shield body
        shield_color = QColor("#00b4d8") if not self.is_dark else QColor("#00e5ff")
        shield_pen = QPen(shield_color, 3)
        painter.setPen(shield_pen)
        painter.setBrush(QBrush(QColor(0, 180, 216, 20) if not self.is_dark else QColor(0, 229, 255, 15)))

        path = QPainterPath()
        path.moveTo(cx, cy - 50)
        path.lineTo(cx + 40, cy - 35)
        path.lineTo(cx + 40, cy + 10)
        path.quadTo(cx + 40, cy + 40, cx, cy + 55)
        path.quadTo(cx - 40, cy + 40, cx - 40, cy + 10)
        path.lineTo(cx - 40, cy - 35)
        path.closeSubpath()
        painter.drawPath(path)

        # Keyhole
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(shield_color)
        painter.drawEllipse(QPointF(cx, cy - 12), 8, 8)
        painter.drawRoundedRect(QRectF(cx - 4, cy - 8, 8, 22), 3, 3)

        # Plus icon
        plus_color = QColor("#22c55e")
        painter.setPen(QPen(plus_color, 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(int(cx + 50), int(cy - 8), int(cx + 50), int(cy + 8))
        painter.drawLine(int(cx + 42), int(cy), int(cx + 58), int(cy))

        painter.end()


class EmptyVaultWidget(QWidget):
    """Full empty state widget with illustration, title, subtitle, and CTA button."""

    def __init__(self, parent=None, is_dark=True, on_add_click=None):
        super().__init__(parent)
        self.is_dark = is_dark
        self.on_add_click = on_add_click
        self._create_ui()

    def _create_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 30, 40, 30)
        layout.setSpacing(12)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Illustration
        illustration = EmptyVaultIllustration(is_dark=self.is_dark)
        layout.addWidget(illustration, alignment=Qt.AlignmentFlag.AlignCenter)

        layout.addSpacing(10)

        # Title
        title = QLabel("Your Vault is Empty")
        title.setFont(QFont("Segoe UI", 20, QFont.Weight.Bold))
        fg = "#e0e0e0" if self.is_dark else "#2c3e50"
        title.setStyleSheet(f"color: {fg}; border: none; background: transparent;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        # Subtitle
        subtitle = QLabel("Start adding your passwords to keep them safe and organized.\nYour data is encrypted with AES-256 and never leaves your device.")
        sub_fg = "#888888" if self.is_dark else "#7f8c8d"
        subtitle.setFont(QFont("Segoe UI", 10))
        subtitle.setStyleSheet(f"color: {sub_fg}; border: none; background: transparent;")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        layout.addSpacing(20)

        # CTA Button
        if self.on_add_click:
            cta = QPushButton("🔐  Add Your First Password")
            cta.setFixedSize(280, 48)
            cta.setCursor(Qt.CursorShape.PointingHandCursor)
            cta.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
            cta.setStyleSheet("""
                QPushButton {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                        stop:0 #00b4d8, stop:1 #7b4fff);
                    color: #ffffff;
                    border: none;
                    border-radius: 24px;
                    font-size: 11pt;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                        stop:0 #00d4ff, stop:1 #9b6fff);
                }
                QPushButton:pressed {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                        stop:0 #0096c7, stop:1 #6d28d9);
                }
            """)
            cta.clicked.connect(self.on_add_click)
            layout.addWidget(cta, alignment=Qt.AlignmentFlag.AlignCenter)

        # Tips
        layout.addSpacing(24)
        tips = QLabel("💡 Tip: Press  Ctrl+N  to quickly add a new entry")
        tips.setFont(QFont("Segoe UI", 9))
        tips.setStyleSheet(f"color: {sub_fg}; border: none; background: transparent;")
        tips.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(tips)


class NoResultsWidget(QWidget):
    """Empty state for search returning no results."""

    def __init__(self, parent=None, is_dark=True, query=""):
        super().__init__(parent)
        self.is_dark = is_dark
        self.query = query
        self._create_ui()

    def _create_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 40, 40, 40)
        layout.setSpacing(12)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        icon = QLabel("🔍")
        icon.setFont(QFont("Segoe UI Emoji", 48))
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setStyleSheet("border: none; background: transparent;")
        layout.addWidget(icon)

        title = QLabel("No Passwords Found")
        fg = "#e0e0e0" if self.is_dark else "#2c3e50"
        title.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {fg}; border: none; background: transparent;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        sub_fg = "#888888" if self.is_dark else "#7f8c8d"
        if self.query:
            subtitle = QLabel(f"No results for \"{self.query}\"\nTry a different search term or filter.")
        else:
            subtitle = QLabel("Try adjusting your filters or add a new password.")
        subtitle.setFont(QFont("Segoe UI", 10))
        subtitle.setStyleSheet(f"color: {sub_fg}; border: none; background: transparent;")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)
