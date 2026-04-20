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
from gui.components.tooltip import ToolTip
from gui.dpi_scaler import scale, scale_tuple





def get_username():
    """Get system username or Windows Display Name for greeting"""
    try:
        if os.name == "nt":
            import ctypes
            GetUserNameEx = ctypes.windll.secur32.GetUserNameExW
            NameDisplay = 3
            
            size = ctypes.c_ulong(0)
            GetUserNameEx(NameDisplay, None, ctypes.byref(size))
            
            if size.value > 0:
                name_ptr = ctypes.create_unicode_buffer(size.value)
                if GetUserNameEx(NameDisplay, name_ptr, ctypes.byref(size)):
                    res = name_ptr.value
                    if res: return res
    except Exception:
        pass

    username = os.getenv("USERNAME") or os.getenv("USER") or "User"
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

    total_passwords = len(entries)
    weak_passwords = 0
    favorites = 0
    old_passwords = 0 
    
    password_hashes = {}
    
    old_entries_for_display = []

    for entry in entries:
        password = entry.get("password", "")
        
        if password:
            strength = password_strength_score(password)
            if strength < 70: 
                weak_passwords += 1
        
        if entry.get("favorite", False):
            favorites += 1
            
        if password:
            p_hash = hash(password)
            if p_hash in password_hashes:
                password_hashes[p_hash] += 1
            else:
                 password_hashes[p_hash] = 1

        updated_str = entry.get('updated_at') or entry.get('created_at')
        if is_password_old(updated_str):
             old_passwords += 1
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
                 pass
    
    reused_count = sum(count for count in password_hashes.values() if count > 1)
    last_backup = get_last_backup_time()
    
    return {
        "total_passwords": total_passwords,
        "weak_passwords": weak_passwords,
        "favorites": favorites,
        "last_backup": last_backup,
        "old_passwords": old_passwords,
        "reused_passwords": reused_count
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
        
        self.current_theme = get_theme()
        self.theme_colors = get_theme_colors(self.current_theme)
        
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
        self.icon_hand = load_icon("icon_hand.png", size=(48, 48))
        
        self.icon_key_small = load_icon("icon_key.png", size=(24, 24))
        self.icon_weak_small = load_icon("icon_weak.png", size=(24, 24))
        self.icon_fav_small = load_icon("icon_favorite.png", size=(24, 24))
        self.icon_backup_small = load_icon("icon_backup.png", size=(24, 24))
        
        self.icon_morning = load_icon("greeting_sunrise.png", size=(48, 48))
        self.icon_afternoon = load_icon("greeting_sunny.png", size=(48, 48))
        self.icon_evening = load_icon("greeting_moon.png", size=(48, 48))
        

        
        self.root.configure(bg=self.theme_colors['bg_secondary'])
        
        # Performance optimization: Start with cached/empty stats so UI builds instantly
        self.stats = {
            "total_passwords": 0, "weak_passwords": 0, "favorites": 0, 
            "last_backup": "...", "old_passwords": 0, "reused_passwords": 0
        }
        self.security_health = 0
        
        # Map labels for easy updates later
        self.stat_labels = {}
        
        self._create_ui()
        
        # Start heavy background calculation
        self.trigger_refresh()
    
    def trigger_refresh(self):
        """Start a fresh background calculation"""
        import threading
        threading.Thread(target=self._refresh_stats_async, daemon=True).start()
    
    def _refresh_stats_async(self):
        """Heavy lifting in the background"""
        try:
            fresh_stats = get_dashboard_stats(self.fernet, self.fake_mode)
            fresh_health = calculate_security_health(
                fresh_stats["total_passwords"],
                fresh_stats["weak_passwords"]
            )
            
            # Switch back to main thread to update UI
            if self.root.winfo_exists():
                self.root.after(0, lambda: self._update_stat_labels(fresh_stats, fresh_health))
        except Exception:
            pass

    def _update_stat_labels(self, stats, health):
        """Update stat labels with fresh data"""
        if not self.root.winfo_exists(): return
        
        self.stats = stats
        self.security_health = health
        
        # Update cards
        for key in ["total_passwords", "weak_passwords", "favorites"]:
            if key in self.stat_labels:
                lbl, target_val = self.stat_labels[key]
                new_val = str(stats.get(key, 0))
                
                # Re-run animation for total/weak/fav if they changed
                if new_val.isdigit():
                    self._animate_count(lbl, 0, int(new_val))
                else:
                    lbl.config(text=new_val)

        # Update backup label
        if "last_backup" in self.stat_labels:
            lbl, _ = self.stat_labels["last_backup"]
            lbl.config(text=stats.get("last_backup", "Never"))

        # Trigger health bar update (if implemented with progress)
        if hasattr(self, 'update_health_ui'):
            self.update_health_ui(health)
        
        # Trigger recommendation update
        if hasattr(self, 'update_recommendation_card'):
            self.update_recommendation_card(stats.get("old_passwords", 0))
    
    def _create_ui(self):
        """Create the dashboard UI"""
        inner_padding = tk.Frame(self.root, bg=self.theme_colors['bg_secondary'])
        inner_padding.pack(fill="both", expand=True, padx=40, pady=40)
        
        header_frame = tk.Frame(inner_padding, bg=self.theme_colors['bg_secondary'])
        header_frame.pack(fill="x", pady=(0, 30))
        
        greeting_text_frame = tk.Frame(header_frame, bg=self.theme_colors['bg_secondary'])
        greeting_text_frame.pack(side="left", fill="x", expand=True)

        greeting_container = tk.Frame(greeting_text_frame, bg=self.theme_colors['bg_secondary'])
        greeting_container.pack(anchor="w")

        username = get_username()
        hour = datetime.now().hour
        if hour < 12:
            greeting_text = f"Good Morning, {username}"
            greeting_icon = self.icon_morning
        elif hour < 17:
            greeting_text = f"Good Afternoon, {username}"
            greeting_icon = self.icon_afternoon
        else:
            greeting_text = f"Good Evening, {username}"
            greeting_icon = self.icon_evening

        greeting_font = font.Font(family="Segoe UI", size=26, weight="bold")
        tk.Label(
            greeting_container,
            text=greeting_text,
            font=greeting_font,
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg']
        ).pack(side="left")

        tk.Label(
            greeting_container,
            image=greeting_icon if greeting_icon else None,
            bg=self.theme_colors['bg_secondary']
        ).pack(side="left", padx=(10, 0))

        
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
        
        
        divider1 = tk.Frame(inner_padding, bg=self.theme_colors['border'], height=1)
        divider1.pack(fill="x", pady=(20, 0))
        
        cards_frame = tk.Frame(inner_padding, bg=self.theme_colors['bg_secondary'])
        cards_frame.pack(fill="both", expand=True)
        
        last_backup_str = self.stats["last_backup"]
        if last_backup_str != "Never":
            if "day" in last_backup_str and int(last_backup_str.split(" ")[0]) >= 7:
                last_backup_str += " ⚠️"
        else:
            last_backup_str += " ⚠️"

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
                "color": "#e74c3c",
                "empty_msg": "Great! No weak passwords 🎉" if self.stats["weak_passwords"] == 0 else ""
            },
            {
                "icon": "⭐",
                "image": self.icon_fav,
                "title": "Favorites",
                "value": str(self.stats["favorites"]),
                "color": "#f39c12",
                "empty_msg": "Add some favorites ⭐" if self.stats["favorites"] == 0 else ""
            },
            {
                "icon": "⛅",
                "image": self.icon_backup,
                "title": "Last Backup",
                "value": last_backup_str,
                "color": "#27ae60"
            }
        ]
        
        for i, card_data in enumerate(cards):
            row = i // 2
            col = i % 2
            
            card = self._create_stat_card(cards_frame, card_data)
            card.grid(row=row, column=col, padx=15, pady=15, sticky="nsew")
        
        cards_frame.grid_rowconfigure(0, weight=1)
        cards_frame.grid_rowconfigure(1, weight=1)
        cards_frame.grid_columnconfigure(0, weight=1)
        cards_frame.grid_columnconfigure(1, weight=1)
        
        old_count = self.stats.get("old_passwords", 0)
        is_secure = (old_count == 0)
        
        border_col = "#27ae60" if is_secure else "#e67e22"
        icon_text = "✅" if is_secure else "⚠"
        icon_col = "#27ae60" if is_secure else "#e67e22"
            
        rec_frame = tk.Frame(
            cards_frame, 
            bg=self.theme_colors['bg_card'],
            relief="flat",
            bd=0,
            highlightbackground=self.theme_colors['border'],
            highlightthickness=scale(2)
        )
        rec_frame.grid(row=2, column=0, columnspan=2, padx=scale(15), pady=scale(15), sticky="ew")
        
        rec_inner = tk.Frame(rec_frame, bg=self.theme_colors['bg_card'], padx=scale(25), pady=scale(30))
        rec_inner.pack(fill="both", expand=True)
        
        left_rec = tk.Frame(rec_inner, bg=self.theme_colors['bg_card'])
        left_rec.pack(side="left", fill="both", expand=True)
        
        tk.Label(
            left_rec, 
            text=icon_text, 
            font=("Segoe UI Emoji", 24), 
            bg=self.theme_colors['bg_card'], 
            fg=icon_col
        ).pack(side="left", padx=(0, scale(20)))
        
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
        
        def on_rec_enter(e):
            rec_frame.config(
                highlightbackground=border_col,
                highlightthickness=2,
                bg=self.theme_colors['bg_secondary']
            )
            for w in [rec_inner, left_rec, text_container]:
                w.config(bg=self.theme_colors['bg_secondary'])
                
            for container in [text_container, left_rec]:
                for child in container.winfo_children():
                    if isinstance(child, tk.Label):
                        child.config(bg=self.theme_colors['bg_secondary'])

        def on_rec_leave(e):
            x, y = self.root.winfo_pointerxy()
            widget_under_mouse = self.root.winfo_containing(x, y)
            
            if widget_under_mouse and str(widget_under_mouse).startswith(str(rec_frame)):
                return

            rec_frame.config(
                highlightbackground=self.theme_colors['border'],
                highlightthickness=1,
                bg=self.theme_colors['bg_card']
            )
            for w in [rec_inner, left_rec, text_container]:
                w.config(bg=self.theme_colors['bg_card'])
                
            for container in [text_container, left_rec]:
                for child in container.winfo_children():
                    if isinstance(child, tk.Label):
                        child.config(bg=self.theme_colors['bg_card'])

        widgets_to_bind = [rec_frame, rec_inner, left_rec, text_container]
        widgets_to_bind.extend(text_container.winfo_children())
        widgets_to_bind.extend(left_rec.winfo_children())
        widgets_to_bind.extend(rec_inner.winfo_children())
        
        for w in widgets_to_bind:
            try:
                w.bind("<Enter>", on_rec_enter, add='+')
                w.bind("<Leave>", on_rec_leave, add='+')
            except Exception:
                pass
        
        # Store references for async update
        self._rec_frame = rec_frame
        self._rec_inner = rec_inner
        self._rec_text_container = text_container
        self._rec_left = left_rec

    def update_recommendation_card(self, old_count):
        """Update the recommendation card based on fresh data"""
        if not hasattr(self, '_rec_text_container'): return
        
        from core.config import PASSWORD_AGE_LIMIT_DAYS
        is_secure = (old_count == 0)
        
        # Find the labels inside the container
        children = self._rec_text_container.winfo_children()
        if len(children) >= 2:
            title_lbl = children[0]
            desc_lbl = children[1]
            
            title_text = "All Clear!" if is_secure else "Security Recommendation"
            title_lbl.config(text=title_text)
            
            if is_secure:
                desc_text = "All your passwords are fresh and up to date."
            else:
                desc_text = f"You have {old_count} password{'s' if old_count > 1 else ''} unchanged for over {PASSWORD_AGE_LIMIT_DAYS} days."
            desc_lbl.config(text=desc_text)
        
        # Update icon
        left_children = self._rec_left.winfo_children()
        if left_children:
            icon_lbl = left_children[0]
            icon_lbl.config(
                text="✅" if is_secure else "⚠",
                fg="#27ae60" if is_secure else "#e67e22"
            )
        
        # Hide/Show 'Review Now' button if needed? 
        # (Already exists if old_count > 0 during first render, 
        # but let's keep it simple for now as it's a minor UI detail)


    def _show_old_passwords(self):
        """Show a dialog listing old passwords"""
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
                if is_password_old(updated_str): 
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

        from gui.dpi_scaler import scale
        dialog = tk.Toplevel(self.root)
        dialog.withdraw()
        dialog.title("Old Passwords Review")
        
        w, h = scale(500), scale(400)
        dialog.geometry(f"{w}x{h}")
        dialog.configure(bg=self.theme_colors['bg'])
        dialog.transient(self.root)
        dialog.grab_set()
        
        apply_title_bar_theme(dialog, self.current_theme == "dark")
        
        x = self.root.winfo_x() + (self.root.winfo_width() // 2) - (w // 2)
        y = self.root.winfo_y() + (self.root.winfo_height() // 2) - (h // 2)
        dialog.geometry(f"+{x}+{y}")
        
        tk.Label(
            dialog, 
            text=f"Found {len(old_entries)} Old Passwords", 
            font=("Segoe UI", 18, "bold"), 
            bg=self.theme_colors['bg'], 
            fg=self.theme_colors['fg']
        ).pack(pady=(25, 20))
        
        footer = tk.Frame(dialog, bg=self.theme_colors['bg'])
        footer.pack(side="bottom", fill="x", pady=20)
        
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
             bg_color="#e67e22",
             hover_color="#d35400",
             fg_color="#ffffff",
             width=140,
             height=40
        ).pack(side="left", padx=10)

        list_container = tk.Frame(dialog, bg=self.theme_colors['bg_card'])
        list_container.pack(fill="both", expand=True, padx=30, pady=(0, 10))
        
        canvas = tk.Canvas(list_container, bg=self.theme_colors['bg_card'], highlightthickness=0)
        
        scrollbar = ttk.Scrollbar(list_container, orient="vertical", command=canvas.yview)
        
        scroll_frame = tk.Frame(canvas, bg=self.theme_colors['bg_card'])
        
        scroll_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        
        canvas.create_window((0, 0), window=scroll_frame, anchor="nw", width=420)
        canvas.configure(yscrollcommand=scrollbar.set)
        
        scrollbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        
        tk.Frame(scroll_frame, bg=self.theme_colors['bg_card'], height=10).pack()

        for entry in old_entries:
            row = tk.Frame(scroll_frame, bg=self.theme_colors['bg_card'])
            row.pack(fill="x", pady=5, padx=10)
            
            info = tk.Frame(row, bg=self.theme_colors['bg_card'])
            info.pack(side="left", fill="x", expand=True)
            
            tk.Label(
                info, 
                text=entry['service'], 
                font=("Segoe UI", 12, "bold"), 
                bg=self.theme_colors['bg_card'], 
                fg=self.theme_colors['fg']
            ).pack(anchor="w")
            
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
            
            age_color = "#e74c3c" if entry['days'] > 90 else "#f39c12"
            tk.Label(
                details_frame, 
                text=f"{entry['days']} days old", 
                font=("Segoe UI", 10, "bold"), 
                bg=self.theme_colors['bg_card'], 
                fg=age_color
            ).pack(side="left")
            
            tk.Frame(scroll_frame, bg=self.theme_colors['border'], height=1).pack(fill="x", padx=10, pady=5)
            
        def _on_mousewheel(event):
            if canvas.yview() != (0.0, 1.0):
                canvas.yview_scroll(int(-1*(event.delta/120)), "units")
                
        canvas.bind_all("<MouseWheel>", _on_mousewheel)
        dialog.bind("<Destroy>", lambda e: canvas.unbind_all("<MouseWheel>"))
        
        dialog.deiconify()



    
    def _create_stat_card(self, parent, card_data):
        """Create a single stat card"""
        card = tk.Frame(
            parent,
            bg=self.theme_colors['bg_card'],
            relief="flat",
            bd=0,
            highlightbackground=self.theme_colors['border'],
            highlightthickness=scale(2),
            cursor="hand2"
        )
        
        content = tk.Frame(card, bg=self.theme_colors['bg_card'], padx=scale(24), pady=scale(24), cursor="hand2")
        content.pack(expand=True, anchor="center")
        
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
        icon_label.pack(anchor="center", pady=(0, scale(8)))
        
        value_font = font.Font(family="Segoe UI", size=24, weight="bold")
        value_label = tk.Label(
            content,
            text="0",
            font=value_font,
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg'],
            cursor="hand2"
        )
        value_label.pack(anchor="center", pady=(0, scale(4)))
        
        title_font = font.Font(family="Segoe UI", size=11)
        title_label = tk.Label(
            content,
            text=card_data["title"],
            font=title_font,
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg_secondary'],
            cursor="hand2",
            wraplength=scale(250)
        )
        title_label.pack(anchor="center")

        target_val = card_data["value"]
        
        # Store label for async updates
        key_map = {
            "Total Passwords": "total_passwords",
            "Weak Passwords": "weak_passwords",
            "Favorites": "favorites",
            "Last Backup": "last_backup"
        }
        mapped_key = key_map.get(card_data["title"])
        if mapped_key:
            self.stat_labels[mapped_key] = (value_label, target_val)

        if card_data.get("empty_msg") and target_val == "0":
            value_label.config(text="0", fg=self.theme_colors['fg'])
            title_label.config(text=card_data["empty_msg"], fg="#27ae60" if "Weak" in card_data["title"] else self.theme_colors['fg_secondary'], font=font.Font(family="Segoe UI", size=11, weight="bold"))
        elif target_val.isdigit():
             self._animate_count(value_label, 0, int(target_val))
        else:
             value_label.config(text=target_val)

        ToolTip(card, f"View details for {card_data['title']}")

        def on_enter(e):
            card.config(
                highlightbackground=card_data["color"],
                highlightthickness=scale(2),
                bg=self.theme_colors['bg_secondary']
            )
            content.config(bg=self.theme_colors['bg_secondary'])
            icon_label.config(bg=self.theme_colors['bg_secondary'])
            
            if card_data.get("empty_msg") and target_val == "0":
                value_label.config(bg=self.theme_colors['bg_secondary'])
                title_label.config(bg=self.theme_colors['bg_secondary'])
            else:
                value_label.config(bg=self.theme_colors['bg_secondary'])
                title_label.config(bg=self.theme_colors['bg_secondary'])

        def on_leave(e):
            card.config(
                highlightbackground=self.theme_colors['border'],
                highlightthickness=scale(2),
                bg=self.theme_colors['bg_card']
            )
            content.config(bg=self.theme_colors['bg_card'])
            icon_label.config(bg=self.theme_colors['bg_card'])
            value_label.config(bg=self.theme_colors['bg_card'])
            title_label.config(bg=self.theme_colors['bg_card'])

        for widget in [card, content, icon_label, value_label, title_label]:
            widget.bind("<Enter>", on_enter)
            widget.bind("<Leave>", on_leave)
        
        return card

    def _animate_count(self, label, current, target):
        """Linearly animate number count"""
        if not label.winfo_exists(): return
            
        if current < target:
            step = max(1, int((target - current) / 10))
            new_val = min(current + step, target)
            label.config(text=str(new_val))
            self.root.after(30, lambda: self._animate_count(label, new_val, target))
    
    def _get_health_color(self, health):
        """Get color based on health percentage"""
        if health >= 80:
            return "#27ae60"
        elif health >= 60:
            return "#f39c12"
        else:
            return "#e74c3c"
    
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
        if not hasattr(self, 'health_canvas') or not self.health_canvas.winfo_exists():
            return

        if current < target:
            new_val = min(current + 2, target)
            extent = -(new_val / 100) * 360
            self.health_canvas.itemconfig(self.arc_id, extent=extent)
            self.health_canvas.itemconfig(self.percent_text_id, text=f"{new_val}%")
            
            self.root.after(16, lambda: self._animate_progress(new_val, target))
