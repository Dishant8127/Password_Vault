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


class ToolTip(object):
    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.tipwindow = None
        self.id = None
        self.x = self.y = 0
        self.widget.bind("<Enter>", self.enter)
        self.widget.bind("<Leave>", self.leave)

    def enter(self, event=None):
        self.schedule()

    def leave(self, event=None):
        self.unschedule()
        self.hidetip()

    def schedule(self):
        self.unschedule()
        self.id = self.widget.after(500, self.showtip)

    def unschedule(self):
        id = self.id
        self.id = None
        if id:
            self.widget.after_cancel(id)

    def showtip(self, event=None):
        x = y = 0
        x, y, cx, cy = self.widget.bbox("insert")
        x += self.widget.winfo_rootx() + 25
        y += self.widget.winfo_rooty() + 20
        # creates a toplevel window
        self.tipwindow = tw = tk.Toplevel(self.widget)
        # Leaves only the label and removes the app window
        tw.wm_overrideredirect(True)
        tw.wm_geometry("+%d+%d" % (x, y))
        
        bg_col = "#333333"
        fg_col = "#ffffff"
        
        label = tk.Label(tw, text=self.text, justify=tk.LEFT,
                       background=bg_col, foreground=fg_col,
                       relief=tk.SOLID, borderwidth=1,
                       font=("Segoe UI", 9))
        label.pack(ipadx=4, ipady=2)

    def hidetip(self):
        tw = self.tipwindow
        self.tipwindow = None
        if tw:
            tw.destroy()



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


class ModernButton(tk.Canvas):
    """
    Modern Pill-Shaped Button with animations.
    Uses Canvas to draw smooth rounded corners (using thick line with round cap).
    """
    def __init__(self, parent, text, command=None, image=None, bg_color="#3498db", hover_color="#2980b9", fg_color="white", width=220, height=50, font_size=11):
        super().__init__(parent, width=width, height=height, bg=parent['bg'], highlightthickness=0)
        self.command = command
        self.bg_color = bg_color
        self.hover_color = hover_color
        self.fg_color = fg_color
        
        self.text = text
        self.text_content = text # Clean text
        self.image = image
        self.font = ("Segoe UI", font_size, "bold")
        
        # State
        self.is_hovering = False
        
        # Init Draw
        self.render()
        
        # Bindings
        self.bind("<Enter>", self.on_enter)
        self.bind("<Leave>", self.on_leave)
        self.bind("<Button-1>", self.on_click)

    def render(self):
        self.delete("all")
        w = int(self['width'])
        h = int(self['height'])
        
        # 1. Background Pill
        radius = h / 2
        if w < h: w = h
            
        self.bg_id = self.create_line(
            radius, h/2,
            w - radius, h/2,
            width=h,
            fill=self.bg_color,
            capstyle="round",
            tags="action"
        )
        
        # 2. Content
        cx, cy = w/2, h/2
        
        if self.image:
             # Measure content for true centering
             try:
                 icon_w = self.image.width()
             except:
                 icon_w = 24 # Fallback
                 
             # Create a temp font object to measure text
             f = font.Font(font=self.font)
             text_w = f.measure(self.text)
             
             gap = 12
             total_w = icon_w + gap + text_w
             
             # Start X (Leftmost point of the group)
             start_x = (w - total_w) / 2
             
             # Icon Position (Center of icon)
             icon_x = start_x + (icon_w / 2)
             
             # Text Position (Left aligned text starting after gap)
             text_x = start_x + icon_w + gap
             
             self.icon_id = self.create_image(icon_x, cy, image=self.image, anchor="center", tags="action")
             self.text_id = self.create_text(text_x, cy, text=self.text, fill=self.fg_color, font=self.font, anchor="w", tags="action")
        else:
             self.text_id = self.create_text(cx, cy, text=self.text, fill=self.fg_color, font=self.font, tags="action")

    def on_enter(self, e):
        self.is_hovering = True
        self.itemconfig(self.bg_id, fill=self.hover_color)
        # Movement animation removed based on user feedback

    def on_leave(self, e):
        self.is_hovering = False
        self.itemconfig(self.bg_id, fill=self.bg_color)
        # Movement animation removed based on user feedback
            
    def on_click(self, e):
        # Ripple Effect (Simulated via flash)
        self.itemconfig(self.bg_id, fill="white")
        if hasattr(self, 'text_id'):
            self.itemconfig(self.text_id, fill=self.bg_color)
            
        def restore():
            if self.is_hovering:
                self.itemconfig(self.bg_id, fill=self.hover_color)
            else:
                self.itemconfig(self.bg_id, fill=self.bg_color)
            if hasattr(self, 'text_id'):
                self.itemconfig(self.text_id, fill=self.fg_color)
            
            # Fire command
            if self.command:
                self.command()

        self.after(100, restore)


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
        enter_btn = ModernButton(
            left_actions,
            text="Enter Vault",
            command=self._enter_vault,
            image=self.icon_key_small,
            bg_color=self.theme_colors['button_bg'],
            hover_color=self.theme_colors['button_hover'],
            fg_color=self.theme_colors['button_fg'],
            width=200,
            height=50
        )
        enter_btn.pack(side="left", padx=15)
        
        # Security Health button
        security_btn = ModernButton(
            left_actions,
            text="Security Health",
            command=self._show_security_health,
            image=self.icon_weak_small,
            bg_color=self.theme_colors['bg_card'],
            hover_color=self.theme_colors['bg_secondary'], # Slight highlight for secondary
            fg_color=self.theme_colors['fg'], # Standard text color
            width=220,
            height=50
        )
        # Override border/bg for secondary button look
        security_btn.bg_color = self.theme_colors['bg_card']
        security_btn.hover_color = self.theme_colors['border']
        security_btn.render() # Re-render with new colors
        
        security_btn.pack(side="left", padx=15)
        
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
        
        # Subtitle Line (Frame for row layout)
        subtitle_frame = tk.Frame(greeting_text_frame, bg=self.theme_colors['bg_secondary'])
        subtitle_frame.pack(anchor="w", pady=(4, 0))

        subtitle_font = font.Font(family="Segoe UI", size=12)
        subtitle_label = tk.Label(
            subtitle_frame,
            text="Your vault is protected.",
            font=subtitle_font,
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg_secondary']
        )
        subtitle_label.pack(side="left")
        
        # Separator / Dot
        dot_label = tk.Label(
            subtitle_frame,
            text="•",
            font=("Segoe UI", 12),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg_secondary']
        )
        dot_label.pack(side="left", padx=10)
        
        # Last Login (Moved here)
        try:
            from core.prefs import get_last_login
            last_login_text = get_last_login()
        except ImportError:
             last_login_text = "Just now"
             
        last_login_label = tk.Label(
            subtitle_frame,
            text=f"Last login: {last_login_text}",
            font=("Segoe UI", 10), # Slightly larger to match subtitle context
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg_secondary'] # Same color as subtitle
        )
        last_login_label.pack(side="left")
        
        # Divider 1 (Header Separator)
        divider1 = tk.Frame(main_frame, bg=self.theme_colors['border'], height=1)
        divider1.pack(fill="x", pady=(20, 0))
        
        # Circular Security Health
        health_frame = tk.Frame(main_frame, bg=self.theme_colors['bg_card'], relief="flat", bd=1)
        health_frame.pack(fill="x", pady=(0, 30), padx=0)
        
        health_inner = tk.Frame(health_frame, bg=self.theme_colors['bg_card'], padx=24, pady=20)
        health_inner.pack(fill="both", expand=True)

        # Left side: Text
        text_frame = tk.Frame(health_inner, bg=self.theme_colors['bg_card'])
        text_frame.pack(side="left", fill="both", expand=True)
        
        health_label_font = font.Font(family="Segoe UI", size=16, weight="bold")
        health_title = tk.Label(
            text_frame,
            text="Security Health",
            font=font.Font(family="Segoe UI", size=11),
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg_secondary']
        )
        health_title.pack(anchor="w")

        # Dynamic Status Text
        status_text, status_emoji = self._get_health_status(self.security_health)
        
        health_status_label = tk.Label(
            text_frame,
            text=f"{status_text} {status_emoji}",
            font=health_label_font,
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg']
        )
        health_status_label.pack(anchor="w", pady=(4, 0))

        desc_label = tk.Label(
            text_frame,
            text="Based on your password strength and reuse.",
            font=font.Font(family="Segoe UI", size=10),
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg_secondary']
        )
        desc_label.pack(anchor="w", pady=(4, 0))
        
        # Right side: Circular Progress
        canvas_size = 100
        self.health_canvas = tk.Canvas(
            health_inner,
            width=canvas_size,
            height=canvas_size,
            bg=self.theme_colors['bg_card'],
            highlightthickness=0
        )
        self.health_canvas.pack(side="right")

        # Hero Card Hover Effect
        def on_hero_enter(e):
             # Get color based on current health
             color = self._get_health_color(self.security_health)
             health_frame.config(
                 highlightbackground=color,
                 highlightthickness=2,
                 bg=self.theme_colors['bg_secondary']
             )
             health_inner.config(bg=self.theme_colors['bg_secondary'])
             text_frame.config(bg=self.theme_colors['bg_secondary'])
             health_title.config(bg=self.theme_colors['bg_secondary'])
             health_status_label.config(bg=self.theme_colors['bg_secondary'])
             desc_label.config(bg=self.theme_colors['bg_secondary'])
             self.health_canvas.config(bg=self.theme_colors['bg_secondary'])

        def on_hero_leave(e):
             health_frame.config(
                 highlightbackground=self.theme_colors['border'],
                 highlightthickness=1,
                 bg=self.theme_colors['bg_card']
             )
             health_inner.config(bg=self.theme_colors['bg_card'])
             text_frame.config(bg=self.theme_colors['bg_card'])
             health_title.config(bg=self.theme_colors['bg_card'])
             health_status_label.config(bg=self.theme_colors['bg_card'])
             desc_label.config(bg=self.theme_colors['bg_card'])
             self.health_canvas.config(bg=self.theme_colors['bg_card'])
        
        # Bind to all children
        for w in [health_frame, health_inner, text_frame, health_title, health_status_label, desc_label, self.health_canvas]:
            w.bind("<Enter>", on_hero_enter)
            w.bind("<Leave>", on_hero_leave)

        # Draw Background Ring
        padding = 10
        self.health_canvas.create_oval(
            padding, padding, canvas_size-padding, canvas_size-padding,
            outline=self.theme_colors['border'],
            width=8
        )

        # Draw Progress Arc (Initial 0)
        health_color = self._get_health_color(self.security_health)
        self.arc_id = self.health_canvas.create_arc(
            padding, padding, canvas_size-padding, canvas_size-padding,
            start=90,
            extent=0, # Start at 0
            outline=health_color,
            width=8,
            style="arc"
        )
        
        # Center Text
        self.percent_text_id = self.health_canvas.create_text(
            canvas_size/2,
            canvas_size/2,
            text="0%",
            font=font.Font(family="Segoe UI", size=14, weight="bold"),
            fill=self.theme_colors['fg']
        )

        # Animate
        self._animate_progress(0, self.security_health)

        # Divider 2 (Hero Separator)
        divider2 = tk.Frame(main_frame, bg=self.theme_colors['border'], height=1)
        divider2.pack(fill="x", pady=(20, 20))
        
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
    
    def _create_stat_card(self, parent, card_data):
        """Create a single stat card"""
        card = tk.Frame(
            parent,
            bg=self.theme_colors['bg_card'],
            relief="flat",
            bd=1,
            highlightbackground=self.theme_colors['border'],
            highlightthickness=1,
            cursor="hand2"
        )
        
        # Card content
        content = tk.Frame(card, bg=self.theme_colors['bg_card'], padx=24, pady=24, cursor="hand2")
        content.pack(fill="both", expand=True)
        
        # Icon
        if card_data.get("image"):
            icon_label = tk.Label(
                content,
                image=card_data["image"],
                bg=self.theme_colors['bg_card'],
                cursor="hand2"
            )
        else:
            icon_font = font.Font(family="Segoe UI", size=32)
            icon_label = tk.Label(
                content,
                text=card_data["icon"],
                font=icon_font,
                bg=self.theme_colors['bg_card'],
                cursor="hand2"
            )
        icon_label.pack(anchor="w", pady=(0, 12))
        
        # Value (Animated)
        value_font = font.Font(family="Segoe UI", size=36, weight="bold")
        value_label = tk.Label(
            content,
            text="0", # Start at 0 for animation
            font=value_font,
            bg=self.theme_colors['bg_card'],
            fg=card_data["color"],
            cursor="hand2"
        )
        value_label.pack(anchor="w", pady=(0, 4))
        
        # Trigger Animation
        target_val = card_data["value"]
        if target_val.isdigit():
             self._animate_count(value_label, 0, int(target_val))
        else:
             value_label.config(text=target_val)

        # Title
        title_font = font.Font(family="Segoe UI", size=11)
        title_label = tk.Label(
            content,
            text=card_data["title"],
            font=title_font,
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg_secondary'],
            cursor="hand2"
        )
        title_label.pack(anchor="w")

        # Tooltip
        ToolTip(card, f"View details for {card_data['title']}")

        # Hover Effects
        def on_enter(e):
            card.config(
                highlightbackground=card_data["color"],
                highlightthickness=2,
                bg=self.theme_colors['bg_secondary'] # Slight lift via color change
            )
            content.config(bg=self.theme_colors['bg_secondary'])
            icon_label.config(bg=self.theme_colors['bg_secondary'])
            value_label.config(bg=self.theme_colors['bg_secondary'])
            title_label.config(bg=self.theme_colors['bg_secondary'])

        def on_leave(e):
            card.config(
                highlightbackground=self.theme_colors['border'],
                highlightthickness=1,
                bg=self.theme_colors['bg_card']
            )
            content.config(bg=self.theme_colors['bg_card'])
            icon_label.config(bg=self.theme_colors['bg_card'])
            value_label.config(bg=self.theme_colors['bg_card'])
            title_label.config(bg=self.theme_colors['bg_card'])

        # Bind events to all elements
        for widget in [card, content, icon_label, value_label, title_label]:
            widget.bind("<Enter>", on_enter)
            widget.bind("<Leave>", on_leave)
        
        return card

    def _animate_count(self, label, current, target):
        """Linearly animate number count"""
        if not label.winfo_exists(): return
            
        if current < target:
            # Determine step size (faster for larger numbers)
            step = max(1, int((target - current) / 10))
            new_val = min(current + step, target)
            label.config(text=str(new_val))
            self.root.after(30, lambda: self._animate_count(label, new_val, target))
    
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

    def _get_health_status(self, health):
        if health >= 80:
            return "🔐 Your Vault Is Fully Secure", ""
        elif health >= 60:
            return "🧠 Good Start, But Room to Improve", ""
        elif health >= 40:
            return "⚠ Action Needed: Improve Security", ""
        else:
            return "🚨 Critical: Your Vault Is At Risk", ""

    def _animate_progress(self, current, target):
        # 🛡️ Safety Check: Stop if canvas is destroyed (e.g. user left dashboard)
        if not hasattr(self, 'health_canvas') or not self.health_canvas.winfo_exists():
            return

        if current < target:
            new_val = min(current + 2, target) # Increment by 2
            # Update arc extent (negative for clockwise)
            extent = -(new_val / 100) * 360
            self.health_canvas.itemconfig(self.arc_id, extent=extent)
            self.health_canvas.itemconfig(self.percent_text_id, text=f"{new_val}%")
            
            # Recurse
            self.root.after(16, lambda: self._animate_progress(new_val, target)) # ~60fps
