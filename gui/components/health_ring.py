"""
SecurityHealthRing — Animated circular progress indicator
Displays vault security health as a glowing ring with percentage.
"""
from PyQt6.QtWidgets import QWidget
from PyQt6.QtCore import Qt, QTimer, QPropertyAnimation, QEasingCurve, pyqtProperty
from PyQt6.QtGui import QFont, QColor, QPainter, QPen, QConicalGradient, QPainterPath


class SecurityHealthRing(QWidget):
    """Animated circular progress ring showing security health percentage."""

    def __init__(self, parent=None, size=160):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._value = 0
        self._target = 0
        self._anim_id = 0

        # Colors
        self._bg_color = QColor(40, 40, 60)
        self._ring_bg = QColor(60, 60, 80)
        self._ring_color = QColor("#22c55e")
        self._text_color = QColor("#ffffff")

    def set_value(self, target, animate=True):
        """Set health percentage (0-100). Animate from current to target."""
        self._target = max(0, min(100, target))
        # Pick color based on health
        if self._target >= 80:
            self._ring_color = QColor("#22c55e")
        elif self._target >= 50:
            self._ring_color = QColor("#f59e0b")
        else:
            self._ring_color = QColor("#ef4444")

        if animate:
            self._anim_id += 1
            self._animate_to(self._target, self._anim_id, 0, 800)
        else:
            self._value = self._target
            self.update()

    def _animate_to(self, target, anim_id, elapsed, duration):
        if anim_id != self._anim_id:
            return
        t = min(1.0, elapsed / duration)
        eased = 1.0 - (1.0 - t) ** 3  # cubic ease-out
        self._value = int(eased * target)
        self.update()
        if t < 1.0:
            QTimer.singleShot(16, lambda: self._animate_to(target, anim_id, elapsed + 16, duration))
        else:
            self._value = target
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        margin = 8
        pen_width = 12
        rect_size = min(w, h) - margin * 2
        x = (w - rect_size) / 2
        y = (h - rect_size) / 2

        # Background circle
        bg_pen = QPen(self._ring_bg, pen_width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(bg_pen)
        painter.drawEllipse(int(x), int(y), int(rect_size), int(rect_size))

        # Progress arc
        if self._value > 0:
            span = int(self._value * 3.6 * 16)  # 360 degrees = 360 * 16
            start_angle = 90 * 16  # Start from top

            ring_pen = QPen(self._ring_color, pen_width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(ring_pen)
            painter.drawArc(int(x), int(y), int(rect_size), int(rect_size), start_angle, -span)

        painter.end()
