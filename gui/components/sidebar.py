import os
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QLabel, QFrame
from PyQt6.QtCore import Qt, pyqtSignal, QSize, QPropertyAnimation, QEasingCurve, pyqtProperty
from PyQt6.QtGui import QFont, QColor, QPixmap, QPainter, QCursor
from gui.theme import get_theme_colors, get_theme

class SidebarButton(QWidget):
    clicked = pyqtSignal(str)

    def __init__(self, parent=None, btn_id="", text="", image=None, is_active=False,
                 width=108, height=84, bg_normal=None, bg_hover=None, bg_active=None):
        super().__init__(parent)
        self.btn_id = btn_id
        self.text = text
        self.image = image
        self.is_active = is_active
        self.is_hovering = False
        self._bar_h = 0  # animated indicator bar height
        
        self.setFixedSize(width, height)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        
        colors = get_theme_colors()
        self.bg_normal = bg_normal or colors.get('sidebar_bg', "#13233A")
        self.bg_hover  = bg_hover  or colors.get('sidebar_hover', "#1c314e")
        self.bg_active = bg_active or colors.get('sidebar_active', "#29467d")
        self.fg_normal = "#a0a0a0"
        self.fg_active = "#ffffff"
        self.accent_color = colors.get('button_bg', "#3498db")
        
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(10, 15, 10, 10)
        self.main_layout.setSpacing(5)
        self.main_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        if image:
            self.icon_lbl = QLabel()
            self.icon_lbl.setPixmap(image)
            self.icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.main_layout.addWidget(self.icon_lbl)
            
        self.text_lbl = QLabel(text)
        self.text_lbl.setFont(QFont("Segoe UI", 8, QFont.Weight.Medium))
        self.text_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.main_layout.addWidget(self.text_lbl)

        # Setup bar slide-in animation
        self._bar_anim = QPropertyAnimation(self, b"bar_h")
        self._bar_anim.setDuration(250)
        self._bar_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        
        self._update_appearance()

    @pyqtProperty(int)
    def bar_h(self):
        return self._bar_h

    @bar_h.setter
    def bar_h(self, value):
        self._bar_h = value
        self.update()

    def set_active(self, active):
        prev = self.is_active
        self.is_active = active
        self._update_appearance()
        if active and not prev:
            # Slide the bar in from 0 to full
            self._bar_anim.stop()
            self._bar_anim.setStartValue(0)
            self._bar_anim.setEndValue(self.height() - 16)
            self._bar_anim.start()
        elif not active:
            self._bar_anim.stop()
            self._bar_h = 0
            self.update()
        
    def _update_appearance(self):
        bg = self.bg_active if self.is_active else (self.bg_hover if self.is_hovering else self.bg_normal)
        fg = self.fg_active if (self.is_active or self.is_hovering) else self.fg_normal
        self.text_lbl.setStyleSheet(f"color: {fg}; background: transparent;")
        self.update() # trigger paintEvent

    def apply_theme(self, colors):
        self.bg_normal = colors.get('sidebar_bg', "#13233A")
        self.bg_hover  = colors.get('sidebar_hover', "#1c314e")
        self.bg_active = colors.get('sidebar_active', "#29467d")
        self.accent_color = colors.get('button_bg', "#3498db")
        self._update_appearance()

        
    def enterEvent(self, event):
        self.is_hovering = True
        self._update_appearance()
        super().enterEvent(event)
        
    def leaveEvent(self, event):
        self.is_hovering = False
        self._update_appearance()
        super().leaveEvent(event)
        
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.btn_id)
        super().mousePressEvent(event)
        
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg = self.bg_active if self.is_active else (self.bg_hover if self.is_hovering else self.bg_normal)
        painter.fillRect(self.rect(), QColor(bg))

        # Subtle hover glow overlay
        if self.is_hovering and not self.is_active:
            from PyQt6.QtGui import QLinearGradient
            glow = QLinearGradient(0, 0, self.width(), 0)
            glow.setColorAt(0, QColor(0, 229, 255, 18))
            glow.setColorAt(1, QColor(0, 229, 255, 0))
            painter.fillRect(self.rect(), glow)

        if self.is_active:
            # Draw animated indicator bar
            bar_top = (self.height() - self._bar_h) // 2
            painter.fillRect(0, bar_top, 4, self._bar_h, QColor(self.accent_color))
            # Subtle glow behind active indicator
            from PyQt6.QtGui import QLinearGradient
            glow = QLinearGradient(0, 0, self.width(), 0)
            glow.setColorAt(0, QColor(0, 229, 255, 30))
            glow.setColorAt(0.6, QColor(0, 229, 255, 0))
            painter.fillRect(self.rect(), glow)


class Sidebar(QFrame):
    btnClicked = pyqtSignal(str)

    def __init__(self, parent=None, width=90, theme=None):
        super().__init__(parent)
        self._theme = theme or get_theme()
        colors = get_theme_colors(self._theme)
        self.sidebar_bg = colors.get('sidebar_bg', "#13233A")
        self.theme_colors = colors
        
        self.setFixedWidth(width)
        self.setStyleSheet(f"background-color: {self.sidebar_bg}; border: none;")
        
        self.buttons = {}
        self.active_id = None
        
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(0, 20, 0, 30)
        self.main_layout.setSpacing(0)
        
        self.top_frame = QWidget()
        self.top_frame.setStyleSheet("background: transparent;")
        self.top_layout = QVBoxLayout(self.top_frame)
        self.top_layout.setContentsMargins(0, 0, 0, 20)
        self.main_layout.addWidget(self.top_frame)
        
        self.nav_frame = QWidget()
        self.nav_frame.setStyleSheet("background: transparent;")
        self.nav_layout = QVBoxLayout(self.nav_frame)
        self.nav_layout.setContentsMargins(0, 0, 0, 0)
        self.nav_layout.setSpacing(2)
        self.main_layout.addWidget(self.nav_frame, 1, Qt.AlignmentFlag.AlignTop)
        
        self.bottom_frame = QWidget()
        self.bottom_frame.setStyleSheet("background: transparent;")
        self.bottom_layout = QVBoxLayout(self.bottom_frame)
        self.bottom_layout.setContentsMargins(0, 0, 0, 0)
        self.bottom_layout.setSpacing(2)
        self.main_layout.addWidget(self.bottom_frame)

    def add_logo(self, title="Password_Vault", subtitle="Secure Storage"):
        from core.app_context import get_resource_path
        asset_dir = get_resource_path("assets")
        # Prefer the sharp PNG, then ico, then fallback text
        for fname in ("app_icon_sharp.png", "app_icon.ico", "icon.png", "icon.ico"):
            candidate = os.path.join(asset_dir, fname)
            if os.path.exists(candidate):
                icon_path = candidate
                break
        else:
            icon_path = ""

        self.logo_img = None
        if icon_path:
            size = 56 if self.width() < 100 else 48
            pixmap = QPixmap(icon_path).scaled(
                size, size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            )
            if not pixmap.isNull():
                self.logo_img = pixmap

        if self.logo_img:
            lbl = QLabel()
            lbl.setPixmap(self.logo_img)
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.top_layout.addWidget(lbl)
        else:
            lbl = QLabel("PV")
            lbl.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
            lbl.setStyleSheet(f"color: {self.theme_colors['fg']};")
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.top_layout.addWidget(lbl)


    def add_nav_btn(self, btn_id, text, command=None, image=None, bottom=False):
        parent_layout = self.bottom_layout if bottom else self.nav_layout
        
        btn = SidebarButton(
            btn_id=btn_id,
            text=text,
            image=image,
            width=self.width(),
            is_active=(btn_id == self.active_id),
            bg_normal=self.theme_colors.get('sidebar_bg', "#13233A"),
            bg_hover=self.theme_colors.get('sidebar_hover', "#1c314e"),
            bg_active=self.theme_colors.get('sidebar_active', "#29467d"),
        )
        
        # Backward compatibility for 'command'
        if command:
            btn.clicked.connect(lambda _, c=command: [self.set_active(btn_id), c()])
        else:
            btn.clicked.connect(self._on_btn_clicked)
            
        parent_layout.addWidget(btn)
        self.buttons[btn_id] = btn

    def _on_btn_clicked(self, btn_id):
        self.set_active(btn_id)
        self.btnClicked.emit(btn_id)

    def set_active(self, btn_id):
        if self.active_id and self.active_id in self.buttons:
            self.buttons[self.active_id].set_active(False)
        self.active_id = btn_id
        if btn_id in self.buttons:
            self.buttons[btn_id].set_active(True)

    def apply_theme(self, theme):
        colors = get_theme_colors(theme)
        self.theme_colors = colors
        self.sidebar_bg = colors.get('sidebar_bg', "#13233A")
        self.setStyleSheet(f"background-color: {self.sidebar_bg}; border: none;")
        
        for btn in self.buttons.values():
            btn.apply_theme(colors)