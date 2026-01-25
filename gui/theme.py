# gui/theme.py
"""
Theme Manager for Password_Vault
- Dark/Light mode support
- Theme preference persistence
"""

import json
import os
import ctypes  # For Windows Title Bar
from pathlib import Path
from core.config import APP_DIR
import winreg # 🪟 Windows Registry Access

THEME_CONFIG_FILE = os.path.join(APP_DIR, "theme.json")

# Default theme
DEFAULT_THEME = "light"

# Theme definitions
THEMES = {
    "light": {
        "name": "Light",
        "icon": "☀️",
        "bg": "#ffffff",
        "fg": "#2c3e50",
        "bg_secondary": "#f5f7fa",
        "fg_secondary": "#7f8c8d",
        "bg_card": "#ffffff",
        "border": "#e0e0e0",
        "entry_bg": "#ffffff",
        "entry_fg": "#2c3e50",
        "entry_border": "#d0d0d0",
        "button_bg": "#00BCD4", # Cyan
        "button_fg": "#ffffff",
        "button_hover": "#00ACC1",
        "tree_bg": "#ffffff",
        "tree_fg": "#2c3e50",
        "tree_select": "#E0F7FA", # Light Cyan
        "bg_gradient_top": "#e3f2fd", # Subtle Blue White
    },
    "dark": {
        "name": "Dark",
        "icon": "🌙",
        "bg": "#121212", # Darker bg
        "fg": "#e0e0e0",
        "bg_secondary": "#1e1e1e",
        "fg_secondary": "#b0b0b0",
        "bg_card": "#1e1e1e",
        "border": "#333333",
        "entry_bg": "#1e1e1e",
        "entry_fg": "#e0e0e0",
        "entry_border": "#333333",
        "button_bg": "#00E5FF", # Neon Blue
        "button_fg": "#000000", # Black text on neon
        "button_hover": "#00B8CC",
        "tree_bg": "#1e1e1e",
        "tree_fg": "#e0e0e0",
        "tree_select": "#004D40", # Dark Teal
        "bg_gradient_top": "#2c3e50", # Subtle Blue Grey
    }
}



def get_system_theme():
    """
    Detect Windows System Theme (Dark/Light).
    Returns "dark" or "light".
    """
    try:
        registry = winreg.ConnectRegistry(None, winreg.HKEY_CURRENT_USER)
        key = winreg.OpenKey(registry, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
        value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
        return "light" if value == 1 else "dark"
    except Exception:
        return DEFAULT_THEME # Fallback if registry fails

def load_theme_preference():
    """Load theme preference from config file"""
    try:
        if os.path.exists(THEME_CONFIG_FILE):
            with open(THEME_CONFIG_FILE, 'r') as f:
                config = json.load(f)
                theme = config.get("theme", None)
                if theme in THEMES:
                    return theme
    except Exception:
        pass
    
    # 🎨 Fallback to System Default (Auto-Detect)
    return get_system_theme()



def save_theme_preference(theme):
    """Save theme preference to config file"""
    try:
        config = {"theme": theme}
        with open(THEME_CONFIG_FILE, 'w') as f:
            json.dump(config, f)
        return True
    except Exception:
        return False


def get_theme():
    """Get current theme"""
    return load_theme_preference()


def get_theme_colors(theme=None):
    """Get color scheme for specified theme"""
    if theme is None:
        theme = get_theme()
    return THEMES.get(theme, THEMES[DEFAULT_THEME])


def toggle_theme():
    """Toggle between light and dark theme"""
    current = get_theme()
    new_theme = "dark" if current == "light" else "light"
    save_theme_preference(new_theme)
    return new_theme


def apply_title_bar_theme(window, is_dark=False):
    """
    Apply Windows Title Bar Theme (Dark/Light).
    Args:
        window: Tkinter window (root or Toplevel)
        is_dark: Boolean, True for Dark Mode
    """
    try:
        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        # DWMWA_USE_IMMERSIVE_DARK_MODE = 20
        value = ctypes.c_int(1 if is_dark else 0)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass
