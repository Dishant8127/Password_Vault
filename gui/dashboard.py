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
from datetime import datetime, timezone
from pathlib import Path

from core.database import DB_FILE, fetch_all_entries
from core.crypto import decrypt_entry
from core.utils import password_strength_score, is_password_old
from core.config import BACKUP_DIR, PASSWORD_AGE_LIMIT_DAYS
from core.backup import find_latest_backup
from gui.theme import get_theme, get_theme_colors
from gui.auth_controller import change_master_password, open_decoy_settings
from gui.otp_controller import enable_otp, disable_otp
from gui.recovery_ui import regenerate_recovery_codes
from gui.backup_ui import manual_backup, gui_export, gui_import
from gui.components.scroll_frame import ScrollableFrame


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
    
    entries = []
    for _, _, blob in rows:
        try:
            payload = decrypt_entry(fernet, blob)
            entries.append(payload)
        except Exception:
            continue

    # Calculate Statistics
    total_passwords = len(entries)
    weak_passwords = 0
    favorites = 0
    old_passwords = 0 
    
    # Helper for efficient reuse check
    password_hashes = {}
    
    # Prepare list for "Old Passwords" dialog
    old_entries_for_display = [] # Renamed to avoid conflict with local var old_passwords

    for entry in entries:
        password = entry.get("password", "")
        
        # Check if weak (score < 70)
        if password:
            strength = password_strength_score(password)
            if strength < 70: # Original was < 70, new snippet was < 50. Sticking to original for consistency.
                weak_passwords += 1
        
        # Check if favorite (if favorite field exists)
        if entry.get("favorite", False):
            favorites += 1
            
        # Reuse (logic from snippet)
        if password: # Only check reuse for non-empty passwords
            p_hash = hash(password) # Simple hash for counting
            if p_hash in password_hashes:
                password_hashes[p_hash] += 1
            else:
                 password_hashes[p_hash] = 1

        # Age Check (Centralized)
        updated_str = entry.get('updated_at') or entry.get('created_at')
        if is_password_old(updated_str):
             old_passwords += 1
             # Add to list with calculated age for display
             # (We need to recalculate age just for display "X days old")
             # Or use a helper that returns age? is_password_old checks boolean.
             # Let's just recalculate age safely for display if True.
             try:
                 safe_str = updated_str
                 if safe_str.endswith("Z"): safe_str = safe_str.replace("Z", "+00:00")
                 dt = datetime.fromisoformat(safe_str)
                 if dt.tzinfo is None: dt = dt.replace(tzinfo=timezone.utc)
                 age = (datetime.now(timezone.utc) - dt).days
                 
                 entry_copy = entry.copy()
                 entry_copy['days'] = age
                 old_entries_for_display.append(entry_copy)
             except:
                 pass # Should not happen if is_password_old returned True
    
    # Calculate reused_count from password_hashes
    reused_count = sum(count for count in password_hashes.values() if count > 1)

    # Get last backup time
    last_backup = get_last_backup_time()
    
    return {
        "total_passwords": total_passwords,
        "weak_passwords": weak_passwords,
        "favorites": favorites,
        "last_backup": last_backup,
        "old_passwords": old_passwords,
        "reused_passwords": reused_count # Added for completeness, though not used in UI yet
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


from gui.components.buttons import ModernButton


from PIL import Image, ImageTk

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
        
        # Load Icons (Colorful) with Resize
        asset_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")
        
        def load_icon(name, size=(64, 64)):
            try:
                path = os.path.join(asset_dir, name)
                if os.path.exists(path):
                     pil_img = Image.open(path)
                     pil_img = pil_img.resize(size, Image.Resampling.LANCZOS)
                     return ImageTk.PhotoImage(pil_img)
            except Exception:
                pass
            return None

        self.icon_key = load_icon("icon_key.png")
        self.icon_weak = load_icon("icon_weak.png")
        self.icon_fav = load_icon("icon_favorite.png")
        self.icon_backup = load_icon("icon_backup.png")
        self.icon_hand = load_icon("icon_hand.png", size=(48, 48)) # Hand slightly smaller
        
        # Small icons for buttons (32x32)
        self.icon_key_small = load_icon("icon_key.png", size=(24, 24))
        self.icon_weak_small = load_icon("icon_weak.png", size=(24, 24))
        self.icon_fav_small = load_icon("icon_favorite.png", size=(24, 24))
        self.icon_backup_small = load_icon("icon_backup.png", size=(24, 24))
        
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
        # SCROLLABLE MAIN CONTENT (Fills remaining space)
        # -----------------------------------------------
        # Use simple Frame/Canvas approach or reusable ScrollableFrame if available.
        # We will use ScrollableFrame for stability.
        
        scroll_container = ScrollableFrame(self.root, bg=self.theme_colors['bg_secondary'])
        scroll_container.pack(fill="both", expand=True, pady=(0, 0)) # Fits above footer
        
        main_frame = scroll_container.scrollable_frame
        # Padding inside the scrollable content
        inner_padding = tk.Frame(main_frame, bg=self.theme_colors['bg_secondary'])
        inner_padding.pack(fill="both", expand=True, padx=40, pady=40)
        
        # Direct all subsequent widgets to inner_padding or main_frame
        # We'll use inner_padding as the new parent for content
        
        # Header with greeting and theme toggle
        header_frame = tk.Frame(inner_padding, bg=self.theme_colors['bg_secondary'])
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
        divider1 = tk.Frame(inner_padding, bg=self.theme_colors['border'], height=1)
        divider1.pack(fill="x", pady=(20, 0))
        
        # Circular Security Health
        health_frame = tk.Frame(inner_padding, bg=self.theme_colors['bg_card'], relief="flat", bd=1)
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
        divider2 = tk.Frame(inner_padding, bg=self.theme_colors['border'], height=1)
        divider2.pack(fill="x", pady=(20, 20))
        
        # Stats cards container
        cards_frame = tk.Frame(inner_padding, bg=self.theme_colors['bg_secondary'])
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
        
        # -----------------------------------------------
        # RECOMMENDATION CARD (Old Passwords)
        # -----------------------------------------------
        old_count = self.stats.get("old_passwords", 0)
        from core.config import PASSWORD_AGE_LIMIT_DAYS
        
        if True: # Always show logic
            is_secure = (old_count == 0)
            
            # Colors and Icon
            border_col = "#27ae60" if is_secure else "#e67e22"
            icon_text = "✅" if is_secure else "⚠"
            icon_col = "#27ae60" if is_secure else "#e67e22"
            
            rec_frame = tk.Frame(
                cards_frame, 
                bg=self.theme_colors['bg_card'],
                relief="flat",
                bd=1,
                highlightbackground=self.theme_colors['border'], # Default border color
                highlightthickness=1
            )
            rec_frame.grid(row=2, column=0, columnspan=2, padx=15, pady=15, sticky="ew")
            
            # Increased padding to match other cards height
            rec_inner = tk.Frame(rec_frame, bg=self.theme_colors['bg_card'], padx=25, pady=90)
            rec_inner.pack(fill="both", expand=True)
            
            # Left: Icon + Text
            left_rec = tk.Frame(rec_inner, bg=self.theme_colors['bg_card'])
            left_rec.pack(side="left", fill="both", expand=True)
            
            # Icon Size increased slightly to balance
            tk.Label(
                left_rec, 
                text=icon_text, 
                font=("Segoe UI Emoji", 24), 
                bg=self.theme_colors['bg_card'], 
                fg=icon_col
            ).pack(side="left", padx=(0, 20))
            
            text_container = tk.Frame(left_rec, bg=self.theme_colors['bg_card'])
            text_container.pack(side="left", anchor="w")
            
            title_text = "All Clear!" if is_secure else "Security Recommendation"
            
            tk.Label(
                text_container, 
                text=title_text, 
                font=("Segoe UI", 13, "bold"), 
                bg=self.theme_colors['bg_card'], 
                fg=self.theme_colors['fg']
            ).pack(anchor="w")
            
            if is_secure:
                desc_text = "All your passwords are fresh and up to date."
            else:
                desc_text = f"You have {old_count} password{'s' if old_count > 1 else ''} unchanged for over {PASSWORD_AGE_LIMIT_DAYS} days."
            
            tk.Label(
                text_container, 
                text=desc_text, 
                font=("Segoe UI", 10), 
                bg=self.theme_colors['bg_card'], 
                fg=self.theme_colors['fg_secondary']
            ).pack(anchor="w")
            
            # Right: Action Button
            if not is_secure:
                ModernButton(
                    rec_inner,
                    text="Review Now",
                    command=self._show_old_passwords,
                    bg_color="#e67e22",
                    hover_color="#d35400",
                    fg_color="#ffffff",
                    width=120,
                    height=36
                ).pack(side="right")
            else:
                 pass
            
            # Hover Effect for Recommendation Card
            def on_rec_enter(e):
                rec_frame.config(
                    highlightbackground=border_col, # Active Color on Hover
                    highlightthickness=2, # Thicker border
                    bg=self.theme_colors['bg_secondary'] # Lighter background
                )
                # Update background for all known children containers and labels
                for w in [rec_inner, left_rec, text_container]:
                    w.config(bg=self.theme_colors['bg_secondary'])
                    
                # Update labels in containers
                for container in [text_container, left_rec]:
                    for child in container.winfo_children():
                        if isinstance(child, tk.Label):
                            child.config(bg=self.theme_colors['bg_secondary'])

            def on_rec_leave(e):
                # Check if mouse is still inside the rec_frame hierarchy
                x, y = self.root.winfo_pointerxy()
                widget_under_mouse = self.root.winfo_containing(x, y)
                
                # If we are still inside the card (or its children), don't "leave"
                if widget_under_mouse and str(widget_under_mouse).startswith(str(rec_frame)):
                    return

                rec_frame.config(
                    highlightbackground=self.theme_colors['border'], # Return to default border
                    highlightthickness=1,
                    bg=self.theme_colors['bg_card']
                )
                for w in [rec_inner, left_rec, text_container]:
                    w.config(bg=self.theme_colors['bg_card'])
                    
                for container in [text_container, left_rec]:
                    for child in container.winfo_children():
                        if isinstance(child, tk.Label):
                            child.config(bg=self.theme_colors['bg_card'])

            # Bind events recursively to ALL children to ensure continuity
            # We use add='+' to avoid breaking existing bindings (like button hover)
            widgets_to_bind = [rec_frame, rec_inner, left_rec, text_container]
            widgets_to_bind.extend(text_container.winfo_children())
            widgets_to_bind.extend(left_rec.winfo_children())
            # Add rec_inner children (includes button)
            widgets_to_bind.extend(rec_inner.winfo_children())
            
            for w in widgets_to_bind:
                try:
                    w.bind("<Enter>", on_rec_enter, add='+')
                    w.bind("<Leave>", on_rec_leave, add='+')
                except Exception:
                    pass


    def _show_old_passwords(self):
        """Show a dialog listing old passwords"""
        from core.database import fetch_all_entries
        from core.config import PASSWORD_AGE_LIMIT_DAYS
        from datetime import datetime, timezone
        from gui.modern_dialogs import show_info
        from gui.theme import apply_title_bar_theme
        
        # 1. Fetch Data
        rows = fetch_all_entries(fake=self.fake_mode)
        old_entries = []
        now_utc = datetime.now(timezone.utc)
        
        for id_, _, blob in rows:
            try:
                payload = decrypt_entry(self.fernet, blob)
                updated_str = payload.get("updated_at") or payload.get("created_at")
                if is_password_old(updated_str): # Use the centralized check
                     # Recalculate days for display purposes
                     if updated_str.endswith("Z"): updated_str = updated_str.replace("Z", "+00:00")
                     dt = datetime.fromisoformat(updated_str)
                     if dt.tzinfo is None: dt = dt.replace(tzinfo=timezone.utc)
                     days = (now_utc - dt).days
                     old_entries.append({
                         "id": id_,
                         "service": payload.get("service", "Unknown"),
                         "login": payload.get("login", ""),
                         "days": days
                     })
            except:
                continue
        
        if not old_entries:
            show_info(self.root, "Great Job!", "No old passwords found.")
            return

        # 2. Show Custom Dialog
        dialog = tk.Toplevel(self.root)
        dialog.withdraw() # Hide initially to prevent white flash
        dialog.title("Old Passwords Review")
        dialog.geometry("500x400")
        dialog.configure(bg=self.theme_colors['bg'])
        dialog.transient(self.root)
        dialog.grab_set()
        
        # Apply Title Bar Theme
        apply_title_bar_theme(dialog, self.current_theme == "dark")
        
        # Center dialog
        x = self.root.winfo_x() + (self.root.winfo_width() // 2) - 250
        y = self.root.winfo_y() + (self.root.winfo_height() // 2) - 200
        dialog.geometry(f"+{x}+{y}")
        
        # Header
        tk.Label(
            dialog, 
            text=f"Found {len(old_entries)} Old Passwords", 
            font=("Segoe UI", 18, "bold"), 
            bg=self.theme_colors['bg'], 
            fg=self.theme_colors['fg']
        ).pack(pady=(25, 20))
        
        # FOOTER (Close Button) - Pack first at bottom to ensure visibility
        footer = tk.Frame(dialog, bg=self.theme_colors['bg'])
        footer.pack(side="bottom", fill="x", pady=20)
        
        # Center container for buttons
        btn_frame = tk.Frame(footer, bg=self.theme_colors['bg'])
        btn_frame.pack()
        
        ModernButton(
             btn_frame,
             text="Close",
             command=dialog.destroy,
             bg_color=self.theme_colors['button_bg'],
             hover_color=self.theme_colors['button_hover'],
             fg_color=self.theme_colors['button_fg'],
             width=100,
             height=40
        ).pack(side="left", padx=10)

        def go_to_filter():
            dialog.destroy()
            if self.controller:
                self.controller.show_old_passwords_view()

        ModernButton(
             btn_frame,
             text="Fix in Vault ↗",
             command=go_to_filter,
             bg_color="#e67e22", # Orange to match alert
             hover_color="#d35400",
             fg_color="#ffffff",
             width=140,
             height=40
        ).pack(side="left", padx=10)

        # Scrollable List Container (Fills remaining space)
        list_container = tk.Frame(dialog, bg=self.theme_colors['bg_card'])
        list_container.pack(fill="both", expand=True, padx=30, pady=(0, 10))
        
        # Canvas & Scrollbar
        canvas = tk.Canvas(list_container, bg=self.theme_colors['bg_card'], highlightthickness=0)
        
        # Custom Scrollbar Style or standard? 
        # ttk Scrollbar usually adapts. If it was cyan, it might be a custom theme issue.
        # Let's try to style it or just place it cleanly.
        scrollbar = ttk.Scrollbar(list_container, orient="vertical", command=canvas.yview)
        
        scroll_frame = tk.Frame(canvas, bg=self.theme_colors['bg_card'])
        
        scroll_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        
        canvas.create_window((0, 0), window=scroll_frame, anchor="nw", width=420) # Slightly less than container
        canvas.configure(yscrollcommand=scrollbar.set)
        
        # Pack list elements
        scrollbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        
        # Add a little padding inside the scroll frame
        tk.Frame(scroll_frame, bg=self.theme_colors['bg_card'], height=10).pack()

        # Items
        for entry in old_entries:
            row = tk.Frame(scroll_frame, bg=self.theme_colors['bg_card'])
            row.pack(fill="x", pady=5, padx=10)
            
            # Info
            info = tk.Frame(row, bg=self.theme_colors['bg_card'])
            info.pack(side="left", fill="x", expand=True)
            
            # Service Name
            tk.Label(
                info, 
                text=entry['service'], 
                font=("Segoe UI", 12, "bold"), 
                bg=self.theme_colors['bg_card'], 
                fg=self.theme_colors['fg']
            ).pack(anchor="w")
            
            # Details (Login + Age)
            details_frame = tk.Frame(info, bg=self.theme_colors['bg_card'])
            details_frame.pack(anchor="w", pady=(2, 0))
            
            tk.Label(
                details_frame, 
                text=entry['login'], 
                font=("Segoe UI", 10), 
                bg=self.theme_colors['bg_card'], 
                fg=self.theme_colors['fg_secondary']
            ).pack(side="left")
            
            tk.Label(
                details_frame, 
                text=" • ", 
                font=("Segoe UI", 10), 
                bg=self.theme_colors['bg_card'], 
                fg=self.theme_colors['border']
            ).pack(side="left")
            
            # Age highlight
            age_color = "#e74c3c" if entry['days'] > 90 else "#f39c12"
            tk.Label(
                details_frame, 
                text=f"{entry['days']} days old", 
                font=("Segoe UI", 10, "bold"), 
                bg=self.theme_colors['bg_card'], 
                fg=age_color
            ).pack(side="left")
            
            # Separator line
            tk.Frame(scroll_frame, bg=self.theme_colors['border'], height=1).pack(fill="x", padx=10, pady=5)
            
        # Mousewheel scrolling
        def _on_mousewheel(event):
            if canvas.yview() != (0.0, 1.0):
                canvas.yview_scroll(int(-1*(event.delta/120)), "units")
                
        canvas.bind_all("<MouseWheel>", _on_mousewheel)
        dialog.bind("<Destroy>", lambda e: canvas.unbind_all("<MouseWheel>"))
        
        dialog.deiconify() # Show dialog only after everything is ready



    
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
