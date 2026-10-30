from PyQt6.QtWidgets import QPushButton, QCheckBox
from PyQt6.QtGui import QCursor, QIcon, QColor, QFont
from PyQt6.QtCore import Qt, pyqtSignal
from gui.theme import get_theme_colors


def outline_button(parent, text, command, color, width=120, height=34,
                  hover_background="rgba(0,180,216,0.10)",
                  disabled_style=None):
    """Create the app's compact transparent, colored-outline action button."""
    button = QPushButton(text, parent)
    button.setFixedSize(width, height)
    button.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
    button.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
    button.setStyleSheet(f"""
        QPushButton {{
            background: transparent;
            color: {color};
            border: 1.5px solid {color};
            border-radius: 8px;
        }}
        QPushButton:hover {{ background: {hover_background}; }}
        {disabled_style or ""}
    """)
    if command:
        button.clicked.connect(command)
    return button

def get_contrast_color(bg_color):
    """
    Returns 'white' or 'black' based on the luminance of the hex_color.
    """
    if not bg_color or not isinstance(bg_color, str):
        return "white"
        
    try:
        if not bg_color.startswith("#"):
            if bg_color.lower() in ["white", "yellow", "cyan", "lightblue"]: return "black"
            return "white" 
        else:
            h = bg_color.lstrip("#")
            if len(h) == 3:
                h = "".join([c*2 for c in h])
            r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
            
        luminance = (0.299 * r + 0.587 * g + 0.114 * b)
        return "black" if luminance > 160 else "white"
    except Exception:
        return "white"

class StyledButton(QPushButton):
    def __init__(self, parent=None, text="", command=None, button_type="primary", width=None, icon=None, theme_colors=None, padx=16, pady=8):
        super().__init__(text, parent)
        self.theme_colors = theme_colors or get_theme_colors()
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        
        if command:
            self.clicked.connect(command)
            
        if width:
            self.setFixedWidth(width)
            
        colors = self._get_colors(button_type)
        
        self.setStyleSheet(f"""
            QPushButton {{
                background-color: {colors['bg']};
                color: {colors['fg']};
                border: none;
                padding: {pady}px {padx}px;
                font-family: 'Segoe UI';
                font-size: 10pt;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {colors['hover']};
            }}
        """)

    def _get_colors(self, btn_type):
        if btn_type == "primary":
            return {"bg": "#3498db", "fg": get_contrast_color("#3498db"), "hover": "#5dade2"}
        elif btn_type == "secondary":
            is_dark = self.theme_colors.get('bg') == "#121212"
            return {
                "bg": "#333333" if is_dark else "#ecf0f1", 
                "fg": "#e0e0e0" if is_dark else "#2c3e50",
                "hover": "#4d4d4d" if is_dark else "#bdc3c7" 
            }
        elif btn_type == "danger":
             return {"bg": "#e74c3c", "fg": get_contrast_color("#e74c3c"), "hover": "#ec7063"}
        elif btn_type == "success":
             return {"bg": "#2ecc71", "fg": get_contrast_color("#2ecc71"), "hover": "#58d68d"}
        elif btn_type == "warning":
             return {"bg": "#e67e22", "fg": get_contrast_color("#e67e22"), "hover": "#d35400"}
        else: 
            return {
                "bg": self.theme_colors['button_bg'],
                "fg": self.theme_colors['button_fg'],
                "hover": self.theme_colors['button_hover']
            }

class GradientButton(QPushButton):
    def __init__(self, parent=None, text="", command=None, width=200, height=50, color_start="#00E5FF", color_end="#2979FF", text_color="#FFFFFF"):
        super().__init__(text, parent)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setFixedSize(width, height)
        
        if command:
            self.clicked.connect(command)
            
        self.setStyleSheet(f"""
            QPushButton {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {color_start}, stop:1 {color_end});
                color: {text_color};
                border: none;
                font-family: 'Segoe UI';
                font-size: 11pt;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {color_end}, stop:1 {color_start});
            }}
        """)

class ModernButton(QPushButton):
    def __init__(self, parent=None, text="", command=None, image=None, bg_color="#3498db", hover_color="#2980b9", fg_color="auto", width=220, height=50, font_size=11, parent_bg=None, shape="rounded", radius=8):
        super().__init__(text, parent)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setFixedSize(width, height)
        self.bg_color = bg_color
        self.hover_color = hover_color
        self._command = command
        
        if command:
            self.clicked.connect(command)
            
        actual_fg = get_contrast_color(bg_color) if fg_color == "auto" else fg_color
        self.fg_color = actual_fg
        
        if shape == "pill":
            rad = height // 2
        else:
            rad = radius
            
        self._radius = rad
        self._font_size = font_size
        self._update_style()
        
    def _update_style(self):
        self.setStyleSheet(f"""
            QPushButton {{
                background-color: {self.bg_color};
                color: {self.fg_color};
                border-radius: {self._radius}px;
                border: none;
                font-family: 'Segoe UI';
                font-size: {self._font_size}pt;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {self.hover_color};
            }}
            QPushButton:pressed {{
                background-color: {self.hover_color};
                padding-top: 3px;
                padding-left: 3px;
                padding-bottom: 0px;
                padding-right: 0px;
            }}
            QPushButton:disabled {{
                background-color: rgba(128, 128, 128, 0.2);
                color: rgba(128, 128, 128, 0.5);
            }}
        """)
        
    def setEnabled(self, enabled):
        super().setEnabled(enabled)
        # Update cursor in Python because QSS doesn't support 'cursor' property
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor if enabled else Qt.CursorShape.ArrowCursor))
        
    def set_state(self, state):
        self.setEnabled(state != "disabled")

    def set_colors(self, bg_color, hover_color=None):
        self.bg_color = bg_color
        if hover_color:
            self.hover_color = hover_color
        self._update_style()
        
    def config_fg(self, color):
        self.fg_color = color
        self._update_style()
        
    def config_text(self, text):
        self.setText(text)

class ModernCheckbutton(QCheckBox):
    returnPressed = pyqtSignal()
    
    def __init__(self, parent=None, text="", variable=None, bg_color=None, fg_color=None, select_color="#00E5FF", font=("Segoe UI", 10), command=None):
        super().__init__(text, parent)
        from gui.theme import get_theme, get_theme_colors
        theme_colors = get_theme_colors(get_theme())
        
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.variable = variable
        self._command = command
        
        if command:
            self.stateChanged.connect(lambda _: command())
            
        if variable is not None:
            try:
                self.setChecked(variable.get())
                variable.trace_add("write", lambda *args: self.setChecked(variable.get()))
                self.stateChanged.connect(lambda state: variable.set(state == Qt.CheckState.Checked.value))
            except AttributeError:
                pass

        actual_bg = bg_color or "transparent"
        actual_fg = fg_color or theme_colors.get('fg', "white")
        
        font_str = font[0] if isinstance(font, tuple) else font
        font_sz = font[1] if isinstance(font, tuple) and len(font) > 1 else 10
        
        from core.app_context import get_resource_path
        check_icon_path = get_resource_path("assets/check.svg").replace("\\", "/")
        
        is_dark = theme_colors.get('bg') == "#121212"
        # Light mode needs a visible border; dark mode uses translucent white
        unchecked_border = "rgba(255,255,255,0.35)" if is_dark else "#adb5bd"
        unchecked_bg     = "transparent" if is_dark else "#f8f9fa"

        self.setStyleSheet(f"""
            QCheckBox {{
                color: {actual_fg};
                background-color: {actual_bg};
                font-family: '{font_str}';
                font-size: {font_sz}pt;
                spacing: 10px;
            }}
            QCheckBox::indicator {{
                width: 20px;
                height: 20px;
                border: 2px solid {unchecked_border};
                border-radius: 5px;
                background-color: {unchecked_bg};
            }}
            QCheckBox::indicator:hover {{
                border: 2px solid {select_color};
                background-color: rgba(0, 188, 212, 0.10);
            }}
            QCheckBox::indicator:checked {{
                background-color: {select_color};
                border: 2px solid {select_color};
                image: url('{check_icon_path}');
            }}
            QCheckBox::indicator:checked:hover {{
                background-color: {select_color};
                border: 2px solid {'white' if is_dark else '#0097a7'};
                image: url('{check_icon_path}');
            }}
        """)

    def keyPressEvent(self, event):
        if event.key() in [Qt.Key.Key_Enter, Qt.Key.Key_Return]:
            self.returnPressed.emit()
            self.toggle()
        else:
            super().keyPressEvent(event)
