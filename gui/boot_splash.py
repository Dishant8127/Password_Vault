"""Brand-matched loading state shown inside the main application window."""

import os
import sys
import math

from PyQt6.QtCore import Qt, QTimer, QPointF
from PyQt6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget


class BootSplash(QWidget):
    """A loading card that shares the login screen's window and visual style."""

    def __init__(self, parent=None, is_dark=False, foreground="#2c3e50"):
        super().__init__(parent)
        self.is_dark = is_dark
        self.foreground = foreground
        self._angle = 0
        self.animation_frames = 0
        self._status = "Preparing your secure vault..."
        self._build_card()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._animate)
        self._timer.start(45)

    def _build_card(self):
        self.card = QFrame(self)
        self.card.setFixedWidth(560)
        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(60, 30, 60, 30)
        card_layout.setSpacing(0)

        base_path = getattr(
            sys,
            "_MEIPASS",
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        )
        logo_path = os.path.join(base_path, "assets", "logo.png")
        logo = QLabel(self.card)
        logo.setFixedSize(280, 200)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setStyleSheet("background: transparent; border: none;")
        pixmap = QPixmap(logo_path)
        if not pixmap.isNull():
            logo.setPixmap(
                pixmap.scaled(
                    logo.size(),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        card_layout.addWidget(logo, alignment=Qt.AlignmentFlag.AlignCenter)
        card_layout.addSpacing(-20)

        self.title = QLabel("Password Vault", self.card)
        self.title.setFont(QFont("Segoe UI", 34, QFont.Weight.Bold))
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(self.title)
        card_layout.addSpacing(6)

        self.subtitle = QLabel("Secure Password Manager", self.card)
        self.subtitle.setFont(QFont("Segoe UI", 11))
        self.subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(self.subtitle)
        card_layout.addSpacing(14)

        self.spinner = _SecurityAnimation(self.card, self.is_dark)
        card_layout.addWidget(self.spinner, alignment=Qt.AlignmentFlag.AlignCenter)
        card_layout.addSpacing(8)
        self.status_label = QLabel(self._status, self.card)
        self.status_label.setFont(QFont("Segoe UI", 9))
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setStyleSheet(
            f"color: {self.foreground}; border: none; background: transparent;"
        )
        card_layout.addWidget(self.status_label)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addStretch(1)
        root.addWidget(self.card)
        root.addStretch(1)
        root.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        self._apply_theme()

    def set_theme(self, is_dark, foreground):
        self.is_dark = is_dark
        self.foreground = foreground
        self._apply_theme()
        self.update()

    def _apply_theme(self):
        if self.is_dark:
            card_bg = "rgba(22, 33, 62, 0.82)"
            card_border = "rgba(0, 229, 255, 0.18)"
            subtitle_color = "#a78bfa"
        else:
            card_bg = "rgba(248, 247, 255, 0.90)"
            card_border = "rgba(100, 100, 255, 0.25)"
            subtitle_color = "#6366f1"
        self.card.setStyleSheet(
            f"QFrame {{ background-color: {card_bg}; border: 1.5px solid {card_border}; "
            "border-radius: 24px; }"
        )
        self.title.setStyleSheet(
            f"color: {self.foreground}; border: none; background: transparent; "
            "letter-spacing: 2px;"
        )
        self.subtitle.setStyleSheet(
            f"color: {subtitle_color}; border: none; background: transparent;"
        )
        self.status_label.setStyleSheet(
            f"color: {self.foreground}; border: none; background: transparent;"
        )
        self.spinner.set_theme(self.is_dark)

    def set_status(self, text):
        self._status = text
        self.status_label.setText(text)

    def _animate(self):
        self._angle = (self._angle + 9) % 360
        self.animation_frames += 1
        self.spinner.angle = self._angle
        self.spinner.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        gradient = QLinearGradient(0, 0, self.width(), self.height())
        if self.is_dark:
            gradient.setColorAt(0.0, QColor("#0f0c29"))
            gradient.setColorAt(0.5, QColor("#302b63"))
            gradient.setColorAt(1.0, QColor("#24243e"))
            dot_color = QColor(180, 180, 255, 20)
            glow_color = QColor(100, 80, 255, 40)
        else:
            gradient.setColorAt(0.0, QColor("#e0eafc"))
            gradient.setColorAt(0.5, QColor("#d6d4f0"))
            gradient.setColorAt(1.0, QColor("#cfdef3"))
            dot_color = QColor(100, 100, 200, 15)
            glow_color = QColor(150, 130, 255, 25)
        painter.fillRect(self.rect(), gradient)

        painter.setPen(dot_color)
        for x in range(40, self.width(), 40):
            for y in range(40, self.height(), 40):
                painter.drawPoint(x, y)

        glow = QRadialGradient(QPointF(self.width() * 0.15, self.height() * 0.5), self.width() * 0.55)
        glow.setColorAt(0.0, glow_color)
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawRect(self.rect())
        painter.end()


class _SecurityAnimation(QWidget):
    """A scanning shield with a moving lock pulse, drawn without extra assets."""

    def __init__(self, parent=None, is_dark=False):
        super().__init__(parent)
        self.setFixedSize(112, 112)
        self.angle = 0
        self.is_dark = is_dark

    def set_theme(self, is_dark):
        self.is_dark = is_dark
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        scale = self.width() / 64
        painter.translate(self.width() / 2, self.height() / 2)
        painter.scale(scale, scale)
        painter.translate(-32, -32)
        cx = 32
        cy = 32
        accent = QColor("#55d6be" if self.is_dark else "#6554f0")
        pulse = 0.5 + 0.5 * math.sin(math.radians(self.angle * 2))

        halo = QColor(accent)
        halo.setAlpha(18 + int(24 * pulse))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(halo)
        painter.drawEllipse(8, 8, 48, 48)

        faint = QColor(accent)
        faint.setAlpha(70)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(faint, 1.2))
        painter.drawEllipse(7, 7, 50, 50)
        painter.setPen(QPen(accent, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawArc(7, 7, 50, 50, self.angle * 16, 105 * 16)

        # Three small data points orbit the shield to suggest an active scan.
        painter.setPen(Qt.PenStyle.NoPen)
        for index in range(3):
            orbit_angle = math.radians(self.angle + index * 120)
            point_x = cx + math.cos(orbit_angle) * 28
            point_y = cy + math.sin(orbit_angle) * 28
            dot = QColor(accent)
            dot.setAlpha(115 + int(140 * pulse))
            painter.setBrush(dot)
            painter.drawEllipse(int(point_x - 1.5), int(point_y - 1.5), 3, 3)

        shield = QPainterPath()
        shield.moveTo(cx, 14)
        shield.lineTo(46, 21)
        shield.lineTo(44, 37)
        shield.quadTo(42, 48, cx, 53)
        shield.quadTo(22, 48, 20, 37)
        shield.lineTo(18, 21)
        shield.closeSubpath()

        fill = QColor(accent)
        fill.setAlpha(22)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(fill)
        painter.drawPath(shield)

        # A bright scan line travels through the shield once per ring rotation.
        scan_y = 22 + int((self.angle % 360) / 360 * 23)
        painter.save()
        painter.setClipPath(shield)
        scan = QLinearGradient(17, scan_y, 47, scan_y)
        line_color = QColor(accent)
        line_color.setAlpha(0)
        scan.setColorAt(0.0, line_color)
        line_color = QColor(accent)
        line_color.setAlpha(210)
        scan.setColorAt(0.5, line_color)
        line_color = QColor(accent)
        line_color.setAlpha(0)
        scan.setColorAt(1.0, line_color)
        painter.fillRect(17, scan_y - 1, 30, 2, scan)
        painter.restore()

        outline = QColor(accent)
        outline.setAlpha(190 + int(65 * pulse))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(outline, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawPath(shield)

        # Padlock shackle, body, and keyhole.
        painter.setPen(QPen(outline, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawArc(27, 29, 10, 12, 0, 180 * 16)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(outline)
        painter.drawRoundedRect(25, 34, 14, 11, 2, 2)
        painter.setBrush(QColor("#0f0c29" if self.is_dark else "#ffffff"))
        painter.drawEllipse(31, 37, 3, 3)
        painter.setPen(QPen(QColor("#0f0c29" if self.is_dark else "#ffffff"), 1.5))
        painter.drawLine(32, 39, 32, 42)
        painter.end()
