from PyQt6.QtWidgets import QCheckBox
from PyQt6.QtGui import QPainter, QColor, QPen, QBrush
from PyQt6.QtCore import Qt, QRectF, QPropertyAnimation, pyqtProperty, pyqtSignal, QTimer
import math

class ToggleSwitch(QCheckBox):
    # Custom signal if needed, but stateChanged works
    def __init__(self, parent=None, width=60, height=30,
                 bg_on="#3ddc84", bg_off="#555555",
                 command=None, initial_state=False, show_icon=True, **kwargs):
        super().__init__(parent)
        self.setFixedSize(width, height)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        
        self._bg_on = QColor(bg_on)
        self._bg_off = QColor(bg_off)
        self.show_icon = show_icon
        self.command = command
        
        self._position = height - 4 if initial_state else 0
        
        self.setChecked(initial_state)
        self.stateChanged.connect(self.on_state_changed)
        
        # Animation
        self.animation = QPropertyAnimation(self, b"position")
        self.animation.setDuration(250)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    @pyqtProperty(float)
    def position(self):
        return self._position

    @position.setter
    def position(self, pos):
        self._position = pos
        self.update()

    def on_state_changed(self, state):
        if self.isChecked():
            self.animation.setStartValue(0)
            self.animation.setEndValue(self.height() - 4)
        else:
            self.animation.setStartValue(self.height() - 4)
            self.animation.setEndValue(0)
        self.animation.start()
        
        if self.command:
            # Delay theme/command slightly to let animation breathe
            QTimer.singleShot(150, lambda: self.command(self.isChecked()))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        w = self.width()
        h = self.height()
        
        pad = 2
        knob_size = h - pad * 2
        
        # Draw background
        bg_color = self._bg_on if self.isChecked() else self._bg_off
        painter.setBrush(QBrush(bg_color))
        painter.setPen(Qt.PenStyle.NoPen)
        
        painter.drawRoundedRect(0, 0, w, h, h/2, h/2)
        
        # Knob position based on animation (or checked state)
        max_pos = w - knob_size - pad * 2
        ratio = self._position / float(h - 4) if (h - 4) > 0 else 0
        kx = pad + ratio * max_pos
        ky = pad
        
        # Draw knob
        painter.setBrush(QBrush(Qt.GlobalColor.white))
        painter.drawEllipse(QRectF(kx, ky, knob_size, knob_size))
        
        if self.show_icon:
            kcx = kx + knob_size / 2
            kcy = ky + knob_size / 2
            icon_r = knob_size * 0.30
            
            if self.isChecked():
                self._draw_moon(painter, kcx, kcy, icon_r)
            else:
                self._draw_sun(painter, kcx, kcy, icon_r)

    def _draw_sun(self, painter, cx, cy, r):
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(245, 166, 35)))
        cr = r * 0.55
        painter.drawEllipse(QRectF(cx - cr, cy - cr, cr * 2, cr * 2))
        
        ray_inner = r * 0.70
        ray_outer = r * 1.10
        ray_width = max(2.0, r * 0.18)
        
        pen = QPen(QColor(245, 166, 35))
        pen.setWidthF(ray_width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        
        for angle_deg in range(0, 360, 45):
            angle = math.radians(angle_deg)
            x1 = cx + math.cos(angle) * ray_inner
            y1 = cy + math.sin(angle) * ray_inner
            x2 = cx + math.cos(angle) * ray_outer
            y2 = cy + math.sin(angle) * ray_outer
            painter.drawLine(int(x1), int(y1), int(x2), int(y2))

    def _draw_moon(self, painter, cx, cy, r):
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(60, 60, 70)))
        painter.drawEllipse(QRectF(cx - r, cy - r, r * 2, r * 2))
        
        offset = r * 0.38
        cr = r * 0.82
        painter.setBrush(QBrush(Qt.GlobalColor.white))
        painter.drawEllipse(QRectF(cx - cr + offset, cy - cr, cr * 2, cr * 2))

    def set_state(self, state, trigger_command=False):
        # Temporarily block signals if we don't want to trigger the command
        if not trigger_command:
            self.blockSignals(True)
        self.setChecked(state)
        if not trigger_command:
            self.blockSignals(False)