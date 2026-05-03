# gui/toast.py
import os
from PyQt6.QtWidgets import QWidget, QLabel, QHBoxLayout, QApplication
from PyQt6.QtCore import Qt, QTimer, QPropertyAnimation
from PyQt6.QtGui import QFont, QPixmap

ASSET_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")

# Maximum number of toasts to display at one time
_MAX_TOASTS = 3

class ToastNotification(QWidget):
    _active_toasts = []
    _image_cache = {}

    def __init__(self, parent, message, toast_type="info", duration=3000, icon=None, image=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)

        self.message = message
        self.toast_type = toast_type
        self.duration = duration
        self.icon_emoji = icon
        self.image = image
        self._closing = False

        if not self.image and not self.icon_emoji:
            msg_lower = self.message.lower()
            if "backup" in msg_lower or "onedrive" in msg_lower:
                self.image = "icon_backup.png"
            elif "copy" in msg_lower or "clipboard" in msg_lower:
                self.image = "icon_clipboard.png"
            elif "lock" in msg_lower:
                self.image = "icon_lock.png"
            elif self.toast_type == "success":
                self.image = "dot_green.png"
            elif self.toast_type == "warning":
                self.image = "dot_yellow.png"
            elif self.toast_type == "error":
                self.image = "dot_red.png"
            elif self.toast_type == "info":
                self.image = "icon.png"

        self._create_ui()
        
        # Enforce max toast limit — dismiss oldest if over limit
        while len(ToastNotification._active_toasts) >= _MAX_TOASTS:
            oldest = ToastNotification._active_toasts[0]
            oldest._force_close()
        
        ToastNotification._active_toasts.append(self)
        self._position_toast()
        self.show()
        self._animate_in()
        QTimer.singleShot(self.duration, self._animate_out)

    def _create_ui(self):
        bg_color = self._get_bg_color()
        self.setStyleSheet(f"""
            QWidget#ToastContainer {{
                background-color: {bg_color};
                border: 1px solid #d0d0d0;
                border-radius: 8px;
            }}
        """)

        container = QWidget(self)
        container.setObjectName("ToastContainer")
        layout = QHBoxLayout(container)
        layout.setContentsMargins(16, 12, 16, 12)

        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(4, 4, 4, 4)
        main_layout.addWidget(container)

        self.icon_label = QLabel()
        if self.image:
            if isinstance(self.image, str):
                full_path = os.path.join(ASSET_DIR, self.image)
                if os.path.exists(full_path):
                    if self.image not in ToastNotification._image_cache:
                        ToastNotification._image_cache[self.image] = QPixmap(full_path).scaled(
                            32, 32, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                        )
                    self.icon_label.setPixmap(ToastNotification._image_cache[self.image])
        else:
            self.icon_label.setText(self._get_icon())
            self.icon_label.setFont(QFont("Segoe UI", 18))
            self.icon_label.setStyleSheet(f"color: {self._get_icon_color()};")

        layout.addWidget(self.icon_label)

        msg_label = QLabel(self.message)
        msg_label.setFont(QFont("Segoe UI", 11))
        msg_label.setStyleSheet("color: #2c3e50; background: transparent;")
        msg_label.setWordWrap(True)
        layout.addWidget(msg_label, 1)

        self.setFixedSize(400, 100)

    def _get_bg_color(self):
        colors = {"success": "#d4edda", "info": "#d1ecf1", "warning": "#fff3cd", "error": "#fadbd8"}
        return colors.get(self.toast_type, "#f8f9fa")

    def _get_icon(self):
        if self.icon_emoji:
            return self.icon_emoji
        return {"success": "✅", "cloud": "⛅", "warning": "⚠", "error": "❌"}.get(self.toast_type, "ℹ")

    def _get_icon_color(self):
        return {"success": "#27ae60", "info": "#3498db", "warning": "#f39c12", "error": "#c0392b"}.get(self.toast_type, "#7f8c8d")

    def _position_toast(self):
        try:
            screen = QApplication.primaryScreen().geometry()
            margin = 20
            # Determine current index in active list (no lock needed, all on main thread)
            idx = ToastNotification._active_toasts.index(self) if self in ToastNotification._active_toasts else len(ToastNotification._active_toasts)
            stack_offset = idx * (self.height() + 10)
            x = screen.width() - self.width() - margin
            y = screen.height() - self.height() - margin - stack_offset
            self.move(x, y)
        except Exception:
            pass

    def _animate_in(self):
        self.setWindowOpacity(0.0)
        self.anim = QPropertyAnimation(self, b"windowOpacity")
        self.anim.setDuration(200)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.start()

    def _animate_out(self):
        if self._closing:
            return
        self._closing = True
        self.anim = QPropertyAnimation(self, b"windowOpacity")
        self.anim.setDuration(300)
        self.anim.setStartValue(1.0)
        self.anim.setEndValue(0.0)
        self.anim.finished.connect(self._remove_toast)
        self.anim.start()

    def _force_close(self):
        """Immediately remove without animation."""
        if self in ToastNotification._active_toasts:
            ToastNotification._active_toasts.remove(self)
        try:
            self.hide()
            self.deleteLater()
        except Exception:
            pass

    def _remove_toast(self):
        """Remove this toast and reposition remaining — all on the main thread, no locks."""
        if self in ToastNotification._active_toasts:
            ToastNotification._active_toasts.remove(self)
        # Reposition remaining toasts
        for toast in list(ToastNotification._active_toasts):
            try:
                toast._position_toast()
            except Exception:
                pass
        try:
            self.deleteLater()
        except Exception:
            pass


def show_toast(parent, message, toast_type="info", duration=3000, icon=None, image=None):
    try:
        ToastNotification(parent, message, toast_type, duration, icon, image)
    except Exception:
        pass
