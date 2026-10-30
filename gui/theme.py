# gui/theme.py
import json
import os
import ctypes
import ctypes.wintypes
from pathlib import Path
from core.config import APP_DIR
import winreg

THEME_CONFIG_FILE = os.path.join(APP_DIR, "theme.json")
DEFAULT_THEME = "light"

THEMES = {
    "light": {
        "name": "Light",
        "icon": "☀️",
        "bg": "#ffffff",
        "fg": "#2c3e50",
        "bg_secondary": "#f5f7fa",
        "fg_secondary": "#7f8c8d",
        "bg_card": "#ffffff",
        "border": "#cccccc",
        "entry_bg": "#ffffff",
        "entry_fg": "#2c3e50",
        "entry_border": "#d0d0d0",
        "button_bg": "#00BCD4",
        "button_fg": "#000000",
        "button_hover": "#00ACC1",
        "tree_bg": "#ffffff",
        "tree_fg": "#2c3e50",
        "tree_select": "#E0F7FA",
        "bg_gradient_top": "#e3f2fd",
        "sidebar_bg": "#1a2c42",
        "sidebar_hover": "#243d58",
        "sidebar_active": "#2e5080",
    },
    "dark": {
        "name": "Dark",
        "icon": "🌙",
        "bg": "#121212",
        "fg": "#e0e0e0",
        "bg_secondary": "#1e1e1e",
        "fg_secondary": "#b0b0b0",
        "bg_card": "#1e1e1e",
        "border": "#333333",
        "entry_bg": "#1e1e1e",
        "entry_fg": "#e0e0e0",
        "entry_border": "#333333",
        "button_bg": "#00E5FF",
        "button_fg": "#000000",
        "button_hover": "#00B8CC",
        "tree_bg": "#1e1e1e",
        "tree_fg": "#e0e0e0",
        "tree_select": "#004D40",
        "bg_gradient_top": "#2c3e50",
        "sidebar_bg": "#0d1117",
        "sidebar_hover": "#161b22",
        "sidebar_active": "#1f2937",
    }
}

def get_system_theme():
    try:
        registry = winreg.ConnectRegistry(None, winreg.HKEY_CURRENT_USER)
        key = winreg.OpenKey(registry, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
        value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
        return "light" if value == 1 else "dark"
    except Exception:
        return DEFAULT_THEME

def load_theme_preference():
    try:
        if os.path.exists(THEME_CONFIG_FILE):
            with open(THEME_CONFIG_FILE, 'r') as f:
                config = json.load(f)
                theme = config.get("theme", None)
                if theme in THEMES:
                    return theme
    except Exception:
        pass
    return get_system_theme()

def save_theme_preference(theme):
    try:
        config = {"theme": theme}
        with open(THEME_CONFIG_FILE, 'w') as f:
            json.dump(config, f)
        return True
    except Exception:
        return False

def get_theme():
    return load_theme_preference()

def get_theme_colors(theme=None):
    if theme is None:
        theme = get_theme()
    return THEMES.get(theme, THEMES[DEFAULT_THEME])

def toggle_theme():
    current = get_theme()
    new_theme = "dark" if current == "light" else "light"
    save_theme_preference(new_theme)
    return new_theme

def apply_title_bar_theme(window, is_dark=False):
    """
    Apply Windows titlebar dark/light theme WITHOUT hiding or minimizing window.
    Uses SetWindowPos(SWP_FRAMECHANGED) to force titlebar redraw in-place.
    """
    try:
        # In PyQt6, we use winId() to get the window handle
        hwnd = int(window.winId())

        if not hwnd:
            return

        value = ctypes.c_int(1 if is_dark else 0)
        # Immersive Dark Mode
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), 4)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(value), 4)

        # Windows 11 specific: Force Caption Color to match theme
        # Attribute 34 = DWMWA_CAPTION_COLOR (expects 0x00RRGGBB in BGR format: 0x00BBGGRR)
        if is_dark:
            # Dark: #121212 (B:12, G:12, R:12) -> 0x00121212
            color = ctypes.c_int(0x00121212)
        else:
            # Light: #FFFFFF (B:FF, G:FF, R:FF) -> 0x00FFFFFF
            color = ctypes.c_int(0x00FFFFFF)
        
        try:
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(color), 4)
        except Exception:
            pass

        SWP_NOMOVE       = 0x0002
        SWP_NOSIZE       = 0x0001
        SWP_NOZORDER     = 0x0004
        SWP_FRAMECHANGED = 0x0020

        ctypes.windll.user32.SetWindowPos(
            hwnd, 0, 0, 0, 0, 0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED
        )

    except Exception:
        pass