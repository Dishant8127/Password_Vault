# gui/dashboard.py
"""
Modern Dashboard Screen for Password_Vault
- Shows key statistics and security health
- Premium design with cards and progress bar
- Greeting with username
"""

import tkinter as tk
from tkinter import ttk, font
import os
import sqlite3
from datetime import datetime
from pathlib import Path

from core.database import DB_FILE, fetch_all_entries
from core.crypto import decrypt_entry
from core.utils import password_strength_score
from core.config import BACKUP_DIR
from core.backup import find_latest_backup
from gui.theme import get_theme, get_theme_colors
from gui.auth_controller import change_master_password, open_decoy_settings
from gui.otp_controller import enable_otp, disable_otp
from gui.recovery_ui import regenerate_recovery_codes
from gui.backup_ui import manual_backup, gui_export, gui_import



def get_username():
    """Get system username for greeting"""
    username = os.getenv("USERNAME") or os.getenv("USER") or "User"
    # Capitalize first letter
    return username.capitalize() if username else "User"


def get_dashboard_stats(fernet, fake_mode=False):
    """Calculate dashboard statistics"""
    rows = fetch_all_entries(fake=fake_mode)
    
    total_passwords = len(rows)
    weak_passwords = 0
    favorites = 0
    
    # Decrypt and analyze passwords
    for _, _, blob in rows:
        try:
            payload = decrypt_entry(fernet, blob)
            password = payload.get("password", "")
            
            # Check if weak (score < 70)
            if password:
                strength = password_strength_score(password)
                if strength < 70:
                    weak_passwords += 1
            
            # Check if favorite (if favorite field exists)
            if payload.get("favorite", False):
                favorites += 1
        except Exception:
            continue
    
    # Get last backup time
    last_backup = get_last_backup_time()
    
    return {
        "total_passwords": total_passwords,
        "weak_passwords": weak_passwords,
        "favorites": favorites,
        "last_backup": last_backup
    }


def get_last_backup_time():
    """Get time since last backup"""
    try:
        backup_path = find_latest_backup(BACKUP_DIR)
        if backup_path and os.path.exists(backup_path):
            mtime = os.path.getmtime(backup_path)
            now = datetime.now().timestamp()
            diff_seconds = int(now - mtime)
            
            if diff_seconds < 60:
                return f"{diff_seconds} sec ago"
            elif diff_seconds < 3600:
                minutes = diff_seconds // 60
                return f"{minutes} min ago"
            elif diff_seconds < 86400:
                hours = diff_seconds // 3600
                return f"{hours} hour{'s' if hours > 1 else ''} ago"
            else:
                days = diff_seconds // 86400
                return f"{days} day{'s' if days > 1 else ''} ago"
        return "Never"
    except Exception:
        return "Never"


def calculate_security_health(total, weak):
    """Calculate security health percentage"""
    if total == 0:
        return 100
    
    strong = total - weak
    health = int((strong / total) * 100)
    return max(0, min(100, health))


class DashboardScreen:
    """
    Modern dashboard screen showing vault statistics
    """
    
    def __init__(self, root, fernet, controller=None, fake_mode=False, on_enter_vault=None, on_security_health=None, on_theme_toggle=None):
        self.root = root
        self.fernet = fernet
        self.controller = controller
        self.fake_mode = fake_mode
        self.on_enter_vault = on_enter_vault
        self.on_security_health = on_security_health
        self.on_theme_toggle = on_theme_toggle
        
        # Load theme
        self.current_theme = get_theme()
        self.theme_colors = get_theme_colors(self.current_theme)
        
        # Load Icons (Colorful)
        asset_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")
        try:
            self.icon_key = tk.PhotoImage(file=os.path.join(asset_dir, "icon_key.png"))
            self.icon_weak = tk.PhotoImage(file=os.path.join(asset_dir, "icon_weak.png"))
            self.icon_fav = tk.PhotoImage(file=os.path.join(asset_dir, "icon_favorite.png"))
            self.icon_backup = tk.PhotoImage(file=os.path.join(asset_dir, "icon_backup.png"))
            self.icon_hand = tk.PhotoImage(file=os.path.join(asset_dir, "icon_hand.png"))
            
            # Small icons for buttons
            self.icon_key_small = self.icon_key.subsample(2, 2)
            self.icon_weak_small = self.icon_weak.subsample(2, 2)
            self.icon_fav_small = self.icon_fav.subsample(2, 2)
            self.icon_backup_small = self.icon_backup.subsample(2, 2)
            # icon_hand is already 48x48
            
        except Exception:
            # Fallback if valid PNGs missing
            self.icon_key = None
            self.icon_weak = None
            self.icon_fav = None
            self.icon_backup = None
            self.icon_hand = None
            self.icon_key_small = None
            self.icon_weak_small = None
            self.icon_fav_small = None
            self.icon_backup_small = None
            # self.icon_hand_small = None (Removed)
        
        # Configure root
        self.root.title("Password_Vault - Dashboard")
        self.root.state("zoomed")
        self.root.configure(bg=self.theme_colors['bg_secondary'])
        
        # Get stats
        self.stats = get_dashboard_stats(fernet, fake_mode)
        self.security_health = calculate_security_health(
            self.stats["total_passwords"],
            self.stats["weak_passwords"]
        )
        
        # Create UI
        self._create_ui()
    
    def _create_ui(self):
        """Create the dashboard UI"""
        # -----------------------------------------------
        # STICKY FOOTER (Created first to reserve space)
        # -----------------------------------------------
        actions_container = tk.Frame(self.root, bg=self.theme_colors['bg_secondary'])
        actions_container.pack(side="bottom", fill="x", pady=20)
        
        # Button Container (Split Left/Right)
        # Left Side: Primary Navigation
        left_actions = tk.Frame(actions_container, bg=self.theme_colors['bg_secondary'])
        left_actions.pack(anchor="center")
        
        # Enter Vault button
        enter_btn = self._create_action_button(
            left_actions,
            "Enter Vault",
            self._enter_vault,
            primary=True,
            image=self.icon_key_small
        )
        enter_btn.pack(side="left", padx=(0, 10))
        
        # Security Health button
        security_btn = self._create_action_button(
            left_actions,
            " Security Health",
            self._show_security_health,
            primary=True,
            image=self.icon_weak_small
        )
        security_btn.pack(side="left", padx=0)
        
        # -----------------------------------------------
        # MAIN CONTENT (Fills remaining space)
        # -----------------------------------------------
        # Main container
        main_frame = tk.Frame(self.root, bg=self.theme_colors['bg_secondary'])
        main_frame.pack(fill="both", expand=True, padx=40, pady=(40, 0)) # Remove bottom padding since we have footer
        
        # Header with greeting and theme toggle
        header_frame = tk.Frame(main_frame, bg=self.theme_colors['bg_secondary'])
        header_frame.pack(fill="x", pady=(0, 30))
        
        # Logout Button
        logout_btn = tk.Button(
            header_frame,
            text="⏻ Logout",
            font=("Segoe UI", 10, "bold"),
            bg=self.theme_colors['button_bg'],
            fg="#e74c3c",  # Red color for logout
            relief="flat",
            bd=0,
            activebackground="#c0392b",
            activeforeground="#ffffff",
            cursor="hand2",
            command=self.controller.logout if self.controller else None,
            padx=16,
            pady=6
        )
        logout_btn.pack(side="right", anchor="n", padx=(10, 0))

        # Theme Toggle (Right aligned)
        if self.on_theme_toggle:
            theme_btn = tk.Button(
                header_frame,
                text=f"{self.theme_colors['icon']} {self.theme_colors['name']}",
                font=("Segoe UI", 10, "bold"),
                bg=self.theme_colors['button_bg'],
                fg=self.theme_colors['button_fg'],
                relief="flat",
                bd=0,
                activebackground=self.theme_colors['button_hover'],
                activeforeground=self.theme_colors['button_fg'],
                cursor="hand2",
                command=self.on_theme_toggle,
                padx=16,
                pady=6
            )
            theme_btn.pack(side="right", anchor="n")
        
        # Greeting
        greeting_text_frame = tk.Frame(header_frame, bg=self.theme_colors['bg_secondary'])
        greeting_text_frame.pack(side="left", fill="x", expand=True)

        username = get_username()
        greeting_font = font.Font(family="Segoe UI", size=28, weight="bold")
        if self.icon_hand:
            greeting_label = tk.Label(
                greeting_text_frame,
                text=f"Welcome back, {username} ",
                image=self.icon_hand,
                compound="right",
                font=greeting_font,
                bg=self.theme_colors['bg_secondary'],
                fg=self.theme_colors['fg']
            )
        else:
            greeting_label = tk.Label(
                greeting_text_frame,
                text=f"Welcome back, {username} 👋",
                font=greeting_font,
                bg=self.theme_colors['bg_secondary'],
                fg=self.theme_colors['fg']
            )
        greeting_label.pack(anchor="w")
        
        subtitle_font = font.Font(family="Segoe UI", size=12)
        subtitle_label = tk.Label(
            greeting_text_frame,
            text="Your vault is protected.",
            font=subtitle_font,
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg_secondary']
        )
        subtitle_label.pack(anchor="w", pady=(4, 0))
        
        # Security Health Progress Bar
        health_frame = tk.Frame(main_frame, bg=self.theme_colors['bg_card'], relief="flat", bd=1)
        health_frame.pack(fill="x", pady=(0, 30), padx=0)
        
        health_inner = tk.Frame(health_frame, bg=self.theme_colors['bg_card'], padx=24, pady=20)
        health_inner.pack(fill="both", expand=True)
        
        health_label_font = font.Font(family="Segoe UI", size=11, weight="bold")
        health_label = tk.Label(
            health_inner,
            text=f"Security Health: {self.security_health}%",
            font=health_label_font,
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg']
        )
        health_label.pack(anchor="w", pady=(0, 12))
        
        # Custom progress bar container
        progress_container = tk.Frame(health_inner, bg="#ffffff", height=16)
        progress_container.pack(fill="x", anchor="w")
        progress_container.pack_propagate(False)
        
        # Background (trough)
        progress_bg = tk.Frame(
            progress_container,
            bg="#e8e8e8",
            height=12,
            relief="flat"
        )
        progress_bg.place(x=0, y=2, relwidth=1.0, height=12)
        
        # Progress fill
        health_color = self._get_health_color(self.security_health)
        progress_fill = tk.Frame(
            progress_container,
            bg=health_color,
            height=12,
            relief="flat"
        )
        # Calculate width based on health percentage
        progress_fill.place(x=0, y=2, relwidth=(self.security_health / 100), height=12)
        
        # Stats cards container
        cards_frame = tk.Frame(main_frame, bg=self.theme_colors['bg_secondary'])
        cards_frame.pack(fill="both", expand=True)
        
        # Create 4 cards in a grid
        cards = [
            {
                "icon": "🔐",
                "image": self.icon_key,
                "title": "Total Passwords",
                "value": str(self.stats["total_passwords"]),
                "color": "#3498db"
            },
            {
                "icon": "⚠",
                "image": self.icon_weak,
                "title": "Weak Passwords",
                "value": str(self.stats["weak_passwords"]),
                "color": "#e74c3c"
            },
            {
                "icon": "⭐",
                "image": self.icon_fav,
                "title": "Favorites",
                "value": str(self.stats["favorites"]),
                "color": "#f39c12"
            },
            {
                "icon": "⛅",
                "image": self.icon_backup,
                "title": "Last Backup",
                "value": self.stats["last_backup"],
                "color": "#27ae60"
            }
        ]
        
        # Create cards in 2x2 grid
        for i, card_data in enumerate(cards):
            row = i // 2
            col = i % 2
            
            card = self._create_stat_card(cards_frame, card_data)
            card.grid(row=row, column=col, padx=15, pady=15, sticky="nsew")
        
        # Configure grid weights
        cards_frame.grid_rowconfigure(0, weight=1)
        cards_frame.grid_rowconfigure(1, weight=1)
        cards_frame.grid_columnconfigure(0, weight=1)
        cards_frame.grid_columnconfigure(1, weight=1)
        
        # Button Container (Removed - moved to footer)



    def _create_action_button(self, parent, text, command, primary=True, font_size=11, padding=(24, 14), image=None):
        """Helper to create consistent action buttons"""
        bg_color = self.theme_colors['button_bg'] if primary else self.theme_colors['bg_card']
        fg_color = self.theme_colors['button_fg'] if primary else self.theme_colors['fg']
        border_width = 0 if primary else 1
        
        btn = tk.Button(
            parent,
            text=text,
            image=image if image else "",
            compound="left" if image else "none",
            font=font.Font(family="Segoe UI", size=font_size, weight="bold" if primary else "normal"),
            bg=bg_color,
            fg=fg_color,
            relief="flat",
            bd=border_width,
            highlightbackground=self.theme_colors['border'],
            highlightthickness=border_width,
            activebackground=self.theme_colors['button_hover'] if primary else self.theme_colors['bg_secondary'],
            activeforeground=fg_color,
            cursor="hand2",
            command=command,
            padx=padding[0],
            pady=padding[1]
        )
        
        # Hover effects
        def on_enter(e):
            if primary:
                btn.config(bg=self.theme_colors['button_hover'])
            else:
                btn.config(bg=self.theme_colors['bg_secondary'])
                
        def on_leave(e):
            btn.config(bg=bg_color)
            
        btn.bind("<Enter>", on_enter)
        btn.bind("<Leave>", on_leave)
        
        return btn

    
    def _create_stat_card(self, parent, card_data):
        """Create a single stat card"""
        card = tk.Frame(
            parent,
            bg=self.theme_colors['bg_card'],
            relief="flat",
            bd=1,
            highlightbackground=self.theme_colors['border'],
            highlightthickness=1
        )
        
        # Card content
        content = tk.Frame(card, bg=self.theme_colors['bg_card'], padx=24, pady=24)
        content.pack(fill="both", expand=True)
        
        # Icon
        if card_data.get("image"):
            icon_label = tk.Label(
                content,
                image=card_data["image"],
                bg=self.theme_colors['bg_card']
            )
        else:
            icon_font = font.Font(family="Segoe UI", size=32)
            icon_label = tk.Label(
                content,
                text=card_data["icon"],
                font=icon_font,
                bg=self.theme_colors['bg_card']
            )
        icon_label.pack(anchor="w", pady=(0, 12))
        
        # Value
        value_font = font.Font(family="Segoe UI", size=36, weight="bold")
        value_label = tk.Label(
            content,
            text=card_data["value"],
            font=value_font,
            bg=self.theme_colors['bg_card'],
            fg=card_data["color"]
        )
        value_label.pack(anchor="w", pady=(0, 4))
        
        # Title
        title_font = font.Font(family="Segoe UI", size=11)
        title_label = tk.Label(
            content,
            text=card_data["title"],
            font=title_font,
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg_secondary']
        )
        title_label.pack(anchor="w")
        
        return card
    
    def _get_health_color(self, health):
        """Get color based on health percentage"""
        if health >= 80:
            return "#27ae60"  # Green
        elif health >= 60:
            return "#f39c12"  # Orange
        else:
            return "#e74c3c"  # Red
    
    def _enter_vault(self):
        """Handle enter vault button click"""
        if self.on_enter_vault:
            self.on_enter_vault()
    
    def _show_security_health(self):
        """Handle security health button click"""
        if self.on_security_health:
            self.on_security_health()