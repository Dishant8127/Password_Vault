# gui/security_health.py
"""
Security Health Page for Password_Vault
- Shows all security features and their status
- Premium design that builds user trust
"""

import tkinter as tk
from tkinter import ttk, font
import sqlite3
import os
from PIL import Image, ImageTk # 🖼️ PIL Import

from core.database import (
    DB_FILE, fetch_all_entries, load_security_value, get_idle_lock_minutes, set_idle_lock_minutes,
    get_trusted_devices, revoke_trusted_device, get_notification_setting, set_notification_setting,
    get_alert_email, set_alert_email
)
from core.crypto import decrypt_entry
from core.utils import mask_login, password_strength_score
from gui.backup_ui import manual_backup, gui_export, gui_import
import re

# ... existing code ...


from core.config import IDLE_LOCK_MINUTES, CLIPBOARD_CLEAR_SEC, BACKUP_DIR
from core.backup import find_latest_backup
from core.mailer import send_verification_email, SMTP_CONFIG # 📧 Import Config
from gui.theme import get_theme, get_theme_colors
from gui.otp_controller import enable_otp, disable_otp
from gui.auth_controller import change_master_password, open_decoy_settings, trigger_emergency_lockdown
from gui.recovery_ui import regenerate_recovery_codes
from gui.modern_dialogs import ask_yesno, show_info, ask_string, show_error, show_toast


try:
    from core.decoy import safe_decrypt_fake
except ImportError:
    safe_decrypt_fake = None


def get_weak_passwords_count(fernet, fake_mode=False):
    """Count weak passwords in vault"""
    rows = fetch_all_entries(fake=fake_mode)
    weak_count = 0
    
    for _, _, blob in rows:
        try:
            payload = (
                safe_decrypt_fake(fernet, blob)
                if fake_mode and safe_decrypt_fake
                else decrypt_entry(fernet, blob)
            )
            password = payload.get("password", "")
            if password:
                strength = password_strength_score(password)
                if strength < 70:
                    weak_count += 1
        except Exception:
            continue
    
    return weak_count


def is_cloud_backup_enabled():
    """Check if cloud backup (OneDrive) is enabled"""
    return "OneDrive" in BACKUP_DIR


def is_otp_enabled():
    """Check if OTP/2FA is enabled"""
    try:
        otp_secret = load_security_value("otp_secret")
        return otp_secret is not None
    except Exception:
        return False


class SecurityHealthScreen:
    """
    Security Health page showing all security features
    """
    
    def __init__(self, root, fernet, fake_mode=False, on_back=None, controller=None, master_password=None):
        self.root = root
        self.fernet = fernet
        self.fake_mode = fake_mode
        self.on_back = on_back
        self.controller = controller
        self.master_password = master_password
        
        # Load theme
        self.current_theme = get_theme()
        self.theme_colors = get_theme_colors(self.current_theme)
        
        # Configure root
        self.root.title("Password_Vault - Security Health")
        self.root.state("zoomed")
        self.root.configure(bg=self.theme_colors['bg_secondary'])
        asset_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")
        
        # Helper to load icons safely using PIL (handles resize + formats)
        def load_icon(name, size=(48, 48)):
            try:
                path = os.path.join(asset_dir, name)
                if os.path.exists(path):
                    pil_img = Image.open(path)
                    pil_img = pil_img.resize(size, Image.Resampling.LANCZOS)
                    return ImageTk.PhotoImage(pil_img)
            except Exception:
                pass
            return None

        self.icon_vault = load_icon("icon_vault.png")
        self.icon_weak = load_icon("icon_weak.png")
        self.icon_cloud = load_icon("icon_backup.png")
        self.icon_lock = load_icon("icon_lock.png")
        self.icon_clipboard = load_icon("icon_clipboard.png")
        self.icon_mobile = load_icon("icon_mobile.png")
        
        # New Colorful Icons
        self.icon_notification = load_icon("icon_bell.png")
        self.icon_alert = load_icon("icon_siren.png")
        self.icon_devices = load_icon("icon_devices.png")
        
        # Get security stats
        self.weak_passwords = get_weak_passwords_count(fernet, fake_mode)
        self.cloud_backup = is_cloud_backup_enabled()
        self.otp_enabled = is_otp_enabled()
        
        # Create UI
        self._create_ui()
    
    def _create_ui(self):
        """Create the security health UI"""
        # Main container (Canvas wrapper)
        wrapper = tk.Frame(self.root, bg=self.theme_colors['bg_secondary'])
        wrapper.pack(fill="both", expand=True, padx=40, pady=(40, 0)) # Remove bottom padding so footer can sit low

        # Canvas and Scrollbar
        from tkinter import ttk
        # Canvas and Scrollbar
        canvas = tk.Canvas(wrapper, bg=self.theme_colors['bg_secondary'], highlightthickness=0)
        
        # Use ttk.Scrollbar for better styling support (dark mode)
        scrollbar = ttk.Scrollbar(
            wrapper, 
            orient="vertical", 
            command=canvas.yview,
            style="Vertical.TScrollbar"
        )
        
        self.scrollable_frame = tk.Frame(canvas, bg=self.theme_colors['bg_secondary'])
        
        self.scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        
        canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw", width=canvas.winfo_reqwidth())
        
        # Update canvas frame width on window resize
        wrapper.bind("<Configure>", lambda e: canvas.itemconfig(canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw"), width=e.width))

        canvas.configure(yscrollcommand=scrollbar.set)
        
        # --- STICKY FOOTER ---
        footer_frame = tk.Frame(wrapper, bg=self.theme_colors['bg_secondary'])
        footer_frame.pack(side="bottom", fill="x", pady=20) # Reduced bottom padding to 10px
        
        back_btn = tk.Button(
            footer_frame,
            text="← Back to Dashboard",
            font=font.Font(family="Segoe UI", size=11),
            bg=self.theme_colors['button_bg'],
            fg=self.theme_colors['button_fg'],
            relief="flat",
            bd=0,
            activebackground=self.theme_colors['button_hover'],
            activeforeground=self.theme_colors['button_fg'],
            cursor="hand2",
            command=self._go_back,
            padx=24,
            pady=12
        )
        back_btn.pack()
        
        # Hover effect
        back_btn.bind("<Enter>", lambda e: back_btn.config(bg=self.theme_colors['button_hover']))
        back_btn.bind("<Leave>", lambda e: back_btn.config(bg=self.theme_colors['button_bg']))
        
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        # Mousewheel scrolling
        def _on_mousewheel(event):
            try:
                if self.scrollable_frame.winfo_exists():
                    canvas.yview_scroll(int(-1*(event.delta/120)), "units")
            except Exception:
                pass
        
        # Bind immediately for instant scroll support
        self.root.bind_all("<MouseWheel>", _on_mousewheel)
        
        # Store unbind function for cleanup
        self._unbind_scroll = lambda: self.root.unbind_all("<MouseWheel>")

        # Use scrollable_frame as parent for content
        main_frame = self.scrollable_frame
        
        # Header
        header_frame = tk.Frame(main_frame, bg=self.theme_colors['bg_secondary'])
        header_frame.pack(fill="x", pady=(0, 30))
        
        title_font = font.Font(family="Segoe UI", size=32, weight="bold")
        if self.icon_vault:
             title_label = tk.Label(
                header_frame,
                text=" Security Health",
                image=self.icon_vault,
                compound="left",
                font=title_font,
                bg=self.theme_colors['bg_secondary'],
                fg=self.theme_colors['fg']
            )
        else:
            title_label = tk.Label(
                header_frame,
                text="🔐 Security Health",
                font=title_font,
                bg=self.theme_colors['bg_secondary'],
                fg=self.theme_colors['fg']
            )
        title_label.pack(anchor="w")
        
        subtitle_font = font.Font(family="Segoe UI", size=12)
        subtitle_label = tk.Label(
            header_frame,
            text="Your vault security status and protection features",
            font=subtitle_font,
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg_secondary']
        )
        subtitle_label.pack(anchor="w", pady=(4, 0))
        
        # Security features container
        features_frame = tk.Frame(main_frame, bg=self.theme_colors['bg_secondary'])
        features_frame.pack(fill="both", expand=True)
        
        # Security features list
        features = [
            {
                "icon": "🔐",
                "image": self.icon_vault,
                "title": "Master Password Strength",
                "status": "Strong",
                "status_type": "success",
                "description": "Primary access key used to encrypt your vault",
                "actions": [
                    {
                        "text": "Change Password",
                        "bg": "#3498db",
                        "cmd": lambda: change_master_password(self.controller)
                    }
                ] if not self.fake_mode else []
            },
            {
                "icon": "⚠️",
                "image": self.icon_weak,
                "title": "Weak Passwords",
                "status": f"{self.weak_passwords} Found",
                "status_type": "warning" if self.weak_passwords > 0 else "success",
                "description": "Passwords with low security score (< 70)",
                "action_text": "View Weak Passwords",
                "action_cmd": None  # Could link to filter view
            },
            {
                "icon": "☁️",
                "image": self.icon_cloud,
                "title": "Cloud Backup",
                "status": "Enabled" if self.cloud_backup else "Local Only",
                "status_type": "success" if self.cloud_backup else "warning",
                "description": "Backups are synced to OneDrive" if self.cloud_backup else "Backups are stored locally only",
                "actions": [
                    {
                        "text": "Backup Now",
                        "bg": "#3498db",
                        "cmd": lambda: manual_backup(self.controller)
                    },
                    {
                        "text": "Export",
                        "bg": "#2c3e50",
                        "cmd": lambda: gui_export(self.controller)
                    },
                    {
                        "text": "Import",
                        "bg": "#2c3e50",
                        "cmd": lambda: gui_import(self.controller)
                    }
                ] if not self.fake_mode else []
            },
            {
                "icon": "🔐",
                "image": self.icon_lock,
                "title": "Auto Lock",
                "status": "ON" if get_idle_lock_minutes() > 0 else "OFF",
                "status_type": "success" if get_idle_lock_minutes() > 0 else "warning",
                "description": "Vault automatically locks after inactivity",
                "is_editable": not self.fake_mode,
                "current_val": str(get_idle_lock_minutes())
            },
            {
                "icon": "📋",
                "image": self.icon_clipboard,
                "title": "Clipboard Clear",
                "status": "ON",
                "status_type": "success",
                "description": f"Passwords are automatically cleared from clipboard after {CLIPBOARD_CLEAR_SEC} seconds"
            },
            {
                "icon": "🔑",
                "image": self.icon_mobile,
                "title": "Two-Factor Authentication",
                "status": "Enabled" if self.otp_enabled else "Disabled",
                "status_type": "success" if self.otp_enabled else "info",
                "description": "Additional security layer for vault access" if self.otp_enabled else "Enable 2FA for enhanced security",
                "replace_status_with_action": True,
                "actions": [
                    {
                        "text": "DISABLE 2FA" if self.otp_enabled else "ENABLE 2FA",
                        "bg": "#e74c3c" if self.otp_enabled else "#27ae60", # Red if disable, Green if enable
                        "cmd": self._handle_2fa_toggle
                    },
                    {
                        "text": "Regenerate Codes",
                        "bg": "#f39c12", # Orange
                        "cmd": lambda: regenerate_recovery_codes(self.controller)
                    }
                ] if not self.fake_mode else []
            }
        ]
        
        # Add Decoy Vault Feature (New)
        if not self.fake_mode:
            features.append({
                "icon": "🎭", 
                "image": self.icon_lock, # Re-using lock icon or similar
                "title": "Decoy Vault",
                "status": "Configured" if self.master_password else "Ready", # Generic status
                "status_type": "info",
                "description": "Create a fake vault to show under duress",
                "actions": [
                    {
                        "text": "Configure Decoy",
                        "bg": "#9b59b6", # Purple
                        "cmd": lambda: open_decoy_settings(self.controller)
                    }
                ]
            })

            # 🔔 Notifications (New)
            features.append({
                "icon": "🔔",
                "image": self.icon_notification,
                "title": "Email Notifications",
                "status": "Configured",
                "status_type": "info",
                "description": "Manage security alerts sent to your email",
                "is_notification_card": True # Custom renderer flag
            })
            
            # 🚨 Emergency Action (Critical)
            features.append({
                "icon": "🚨",
                "image": self.icon_alert,
                "title": "I Suspect a Breach",
                "status": "EMERGENCY",
                "status_type": "danger", # Custom type for red text if needed
                "description": "Trigger emergency lockdown: Revoke all devices, clear sessions, and force password reset.",
                "replace_status_with_action": True,
                "actions": [
                    {
                        "text": "TRIGGER LOCKDOWN",
                        "bg": "#e74c3c", # Red
                        "cmd": lambda: trigger_emergency_lockdown(self.controller)
                    }
                ]
            })
        
        # Create feature cards
        row_idx = 0
        for i, feature in enumerate(features):
            card = self._create_feature_card(features_frame, feature)
            card.grid(row=i // 2, column=i % 2, padx=15, pady=15, sticky="nsew")
            row_idx = i // 2
        
        # Configure grid weights (Columns only, let rows auto-size)
        features_frame.grid_columnconfigure(0, weight=1)
        features_frame.grid_columnconfigure(1, weight=1)

        # ---- Trusted Devices List ----
        if not self.fake_mode:
            self._render_trusted_devices_section(main_frame)
        
        # Back button
        # Back button moved to sticky footer
        pass
    
    def _handle_2fa_toggle(self):
        """Toggle 2FA state"""
        from gui.otp_controller import enable_otp, disable_otp
        
        if self.otp_enabled:
            disable_otp(self)
        else:
            enable_otp(self)
            
        # Refresh Status (Local Update Only)
        self.otp_enabled = is_otp_enabled()
        
        # Update Button only if it exists (no full page refresh)
        if hasattr(self, 'otp_toggle_btn'):
             if self.otp_enabled:
                 self.otp_toggle_btn.config(text="DISABLE 2FA", bg="#e74c3c")
             else:
                 self.otp_toggle_btn.config(text="ENABLE 2FA", bg="#27ae60")
        
        # Also update global controller state silently if needed
        # if self.controller: ...

    def _create_feature_card(self, parent, feature):
        """Create a single security feature card"""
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
        
        # Icon and title row
        header_row = tk.Frame(content, bg=self.theme_colors['bg_card'])
        header_row.pack(fill="x", pady=(0, 12))
        
        # Icon
        # Icon
        if feature.get("image"):
            icon_label = tk.Label(
                header_row,
                image=feature["image"],
                bg=self.theme_colors['bg_card']
            )
        else:
            icon_font = font.Font(family="Segoe UI", size=24)
            icon_label = tk.Label(
                header_row,
                text=feature["icon"],
                font=icon_font,
                bg=self.theme_colors['bg_card']
            )
        icon_label.pack(side="left", padx=(0, 12))
        
        # Title and status
        title_frame = tk.Frame(header_row, bg=self.theme_colors['bg_card'])
        title_frame.pack(side="left", fill="both", expand=True)
        
        title_font = font.Font(family="Segoe UI", size=14, weight="bold")
        title_label = tk.Label(
            title_frame,
            text=feature["title"],
            font=title_font,
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg'],
            anchor="w"
        )
        title_label.pack(fill="x")
        
        # Status indicator OR Combobox
        if feature.get("is_notification_card"):
            # Render Notification Toggles
            toggles_frame = tk.Frame(title_frame, bg=self.theme_colors['bg_card'])
            toggles_frame.pack(fill="x", pady=(4, 0))
            
            # Helper for styled checkbutton
            # Helper for styled toggle switch
            # --- Configure Button Frame (Created FIRST to be controllable) ---
            # Fixed height to prevent UI resizing/jumping when toggled
            config_frame = tk.Frame(title_frame, bg=self.theme_colors['bg_card'], height=45)
            config_frame.pack_propagate(False) # Don't shrink/grow
            config_frame.pack(fill="x", pady=(8, 0)) # Always occupy space

            # Declare button variable early for scope
            config_btn = None 

            # Helper for styled toggle switch
            def add_toggle(text, key, default, callback=None):
                # ... existing toggle logic ...
                # (I will keep the toggle logic mostly same, just update scope)
                is_on = get_notification_setting(key, default)
                
                # Container for Toggle + Text
                frame = tk.Frame(toggles_frame, bg=self.theme_colors['bg_card'])
                frame.pack(side="left", padx=(0, 15))
                
                # Toggle Canvas
                width, height = 50, 26
                canvas = tk.Canvas(
                    frame, width=width, height=height, 
                    bg=self.theme_colors['bg_card'], highlightthickness=0,
                    cursor="hand2"
                )
                canvas.pack(side="left", padx=(0, 8))
                
                # Label
                lbl = tk.Label(
                    frame, text=text, 
                    bg=self.theme_colors['bg_card'], fg=self.theme_colors['fg'],
                    font=("Segoe UI", 10), cursor="hand2"
                )
                lbl.pack(side="left")
                
                def draw():
                    canvas.delete("all")
                    
                    # Colors
                    if is_on:
                        bg_color = "#2ecc71" # Green
                        handle_color = "white"
                        handle_x = width - (height // 2)
                    else:
                        bg_color = "#e74c3c" # Red
                        handle_color = "white"
                        handle_x = height // 2
                        
                    # Draw Pill (Single Line with Round Caps for perfect shape)
                    # Start at (r, h/2), End at (w-r, h/2)
                    r = height // 2
                    canvas.create_line(
                        r, r, width - r, r, 
                        width=height, fill=bg_color, capstyle="round"
                    )
                    
                    # Draw Handle (Circle)
                    # Centered at handle_x, r. Radius = r - pad
                    pad = 3
                    hr = r - pad # Handle Radius
                    canvas.create_oval(
                        handle_x - hr, r - hr, 
                        handle_x + hr, r + hr, 
                        fill=handle_color, outline=handle_color
                    )

                def toggle(event=None):
                    nonlocal is_on
                    is_on = not is_on
                    set_notification_setting(key, is_on)
                    draw()
                    if callback:
                        callback(is_on)
                    
                    # Toast Notification
                    msg_text = text.replace("Enable ", "")
                    status = "Enabled ✅" if is_on else "Disabled ❌"
                    t_type = "success" if is_on else "error"
                    show_toast(self.root, f"{msg_text} {status}", toast_type=t_type)
                    
                # Bindings
                canvas.bind("<Button-1>", toggle)
                lbl.bind("<Button-1>", toggle)
                
                # Initial Draw
                draw()
                
                # Trigger initial callback
                if callback:
                    callback(is_on)
                
                return frame

            # Callback specific for Email
            def on_email_toggle(state):
                if state:
                    # Show contents
                    if hasattr(self, 'email_status_label'):
                        self.email_status_label.pack(side="left")
                    if config_btn:
                        config_btn.pack(side="right")
                else:
                    # Hide contents (Frame stays size)
                    if hasattr(self, 'email_status_label'):
                        self.email_status_label.pack_forget()
                    if config_btn:
                        config_btn.pack_forget()

            add_toggle("Enable Email Notifications", "email_notifications_enabled", True, callback=on_email_toggle)

            # --- Configure Button ---
            current_email = get_alert_email()
            email_status = current_email if current_email else "Not Configured"
            email_color = self.theme_colors['fg_secondary'] if current_email else "#e74c3c"
            
            self.email_status_label = tk.Label(
                config_frame,
                text=f"To: {email_status}",
                font=("Segoe UI", 9, "italic"),
                bg=self.theme_colors['bg_card'],
                fg=email_color
            )
            # pack handled by callback
            
            config_btn = tk.Button(
                config_frame,
                text="Configure",
                font=("Segoe UI", 8),
                bg=self.theme_colors['bg_secondary'],
                fg=self.theme_colors['fg'],
                relief="flat",
                command=self._show_email_config_dialog,
                padx=8,
                cursor="hand2"
            )
            # pack handled by callback
            
            # Initial State Trigger
            on_email_toggle(get_notification_setting("email_notifications_enabled", True))

        elif feature.get("is_editable"):
            # Combobox logic
            combo_frame = tk.Frame(title_frame, bg=self.theme_colors['bg_card'])
            combo_frame.pack(fill="x", pady=(2, 0))
            
            # Helper to manage visibility
            current_min = int(feature.get("current_val", "5") or "0")
            is_on = current_min > 0
            
            # Container for controls
            controls_container = tk.Frame(combo_frame, bg=self.theme_colors['bg_card'])
            controls_container.pack(side="left")
            
            # --- Toggle Button ---
            def on_toggle():
                nonlocal is_on
                is_on = not is_on
                update_ui_state()
                
                # Update DB logic
                if is_on:
                    # Default to 1 min if turning ON from 0
                    mins = 1
                    combo.set("1 min")
                    self._on_idle_time_change("1 min")
                else:
                    self._on_idle_time_change("0 min")

            toggle_btn = tk.Button(
                controls_container,
                text="ON",
                font=font.Font(family="Segoe UI", size=9, weight="bold"),
                bg="#27ae60",
                fg="white",
                relief="flat",
                command=on_toggle,
                width=4,
                cursor="hand2"
            )
            toggle_btn.pack(side="left", padx=(0, 10))
            
            # --- Timeout Controls (Label + Combo) ---
            timeout_frame = tk.Frame(controls_container, bg=self.theme_colors['bg_card'])
            
            lbl = tk.Label(
                timeout_frame, 
                text="Timeout:", 
                font=font.Font(family="Segoe UI", size=11),
                bg=self.theme_colors['bg_card'],
                fg=self.theme_colors['fg_secondary']
            )
            lbl.pack(side="left")
            
            values = ["1 min", "2 min", "5 min", "10 min", "15 min", "30 min"]
            
            # Ensure current value is in list if > 0
            current_str = f"{current_min} min" if current_min > 0 else "1 min" 
            if current_str not in values:
                values.append(current_str)
                values.sort(key=lambda x: int(x.split()[0]))
            
            combo = ttk.Combobox(
                timeout_frame, 
                values=values, 
                state="readonly", 
                width=8,
                font=font.Font(family="Segoe UI", size=10)
            )
            combo.set(current_str)
            combo.pack(side="left", padx=(8, 0))
            
            combo.bind("<<ComboboxSelected>>", lambda e: self._on_idle_time_change(combo.get()))

            def update_ui_state():
                if is_on:
                    toggle_btn.config(text="ON", bg="#27ae60") # Green
                    timeout_frame.pack(side="left")
                else:
                    toggle_btn.config(text="OFF", bg="#95a5a6") # Grey
                    timeout_frame.pack_forget()

            # Initial State
            update_ui_state()
            
        else:
            # Check if we should render a BUTTON instead of status text
            if feature.get("replace_status_with_action") and feature.get("actions"):
                action = feature["actions"][0]
                btn_frame = tk.Frame(title_frame, bg=self.theme_colors['bg_card'])
                btn_frame.pack(fill="x", pady=(2, 0))
                
                btn = tk.Button(
                    btn_frame,
                    text=action["text"],
                    font=font.Font(family="Segoe UI", size=9, weight="bold"),
                    bg=action["bg"],
                    fg="white",
                    relief="flat",
                    cursor="hand2",
                    command=action["cmd"],
                    width=22,
                    pady=5
                )
                btn.pack(side="left")
                
                if feature["title"] == "Two-Factor Authentication":
                    self.otp_toggle_btn = btn
                
            else:
                # Standard status label
                status_color = self._get_status_color(feature["status_type"])
                status_font = font.Font(family="Segoe UI", size=11)
                status_icon = "✔" if feature["status_type"] == "success" else "⚠" if feature["status_type"] == "warning" else "ℹ"
                status_label = tk.Label(
                    title_frame,
                    text=f"{status_icon} {feature['status']}",
                    font=status_font,
                    bg=self.theme_colors['bg_card'],
                    fg=status_color,
                    anchor="w"
                )
                status_label.pack(fill="x", pady=(2, 0))
        
        # Description
        desc_font = font.Font(family="Segoe UI", size=10)
        desc_label = tk.Label(
            content,
            text=feature["description"],
            font=desc_font,
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg_secondary'],
            wraplength=300,
            justify="left"
        )
        desc_label.pack(anchor="w", pady=(8, 0))
        
        # Action Buttons (Logic for split actions)
        bottom_actions = []
        if feature.get("actions"):
            if feature.get("replace_status_with_action"):
                # First action used for status, render rest at bottom
                bottom_actions = feature["actions"][1:]
            else:
                # All actions at bottom
                bottom_actions = feature["actions"]
        
        if bottom_actions:
            action_frame = tk.Frame(content, bg=self.theme_colors['bg_card'])
            action_frame.pack(fill="x", pady=(12, 0))
            
            for action in bottom_actions:
                tk.Button(
                    action_frame,
                    text=action["text"],
                    font=font.Font(family="Segoe UI", size=9, weight="bold"),
                    bg=action["bg"],
                    fg="white",
                    relief="flat",
                    cursor="hand2",
                    command=action["cmd"],
                    padx=12,
                    pady=4
                ).pack(side="right", padx=(5, 0))
        
        return card

    def _render_trusted_devices_section(self, parent):
        """Render the list of trusted devices using Grid layout"""
        
        # Header
        header = tk.Frame(parent, bg=self.theme_colors['bg_secondary'])
        header.pack(fill="x", pady=(30, 10))
        
        if self.icon_devices:
            tk.Label(
                header,
                text=" Trusted Devices",
                image=self.icon_devices,
                compound="left",
                font=("Segoe UI", 16, "bold"),
                bg=self.theme_colors['bg_secondary'],
                fg=self.theme_colors['fg']
            ).pack(side="left")
        else:
            tk.Label(
                header,
                text="📱 Trusted Devices",
                font=("Segoe UI", 16, "bold"),
                bg=self.theme_colors['bg_secondary'],
                fg=self.theme_colors['fg']
            ).pack(side="left")
        
        # Card container
        card = tk.Frame(
            parent,
            bg=self.theme_colors['bg_card'],
            relief="flat",
            bd=1,
            highlightbackground=self.theme_colors['border'],
            highlightthickness=1
        )
        card.pack(fill="x", pady=(0, 20))
        
        # Content (Grid Layout)
        content = tk.Frame(card, bg=self.theme_colors['bg_card'], padx=20, pady=20)
        content.pack(fill="both", expand=True)
        
        # Headers
        cols = ["Device Name", "First Seen", "Last Login", "Actions"]
        for i, col in enumerate(cols):
            tk.Label(
                content,
                text=col,
                font=("Segoe UI", 10, "bold"),
                bg=self.theme_colors['bg_card'],
                fg=self.theme_colors['fg_secondary'],
                anchor="w"
            ).grid(row=0, column=i, sticky="w", padx=10, pady=(0, 15))

        # Data
        devices = get_trusted_devices()
        
        if not devices:
            tk.Label(
                content,
                text="No trusted devices found.",
                font=("Segoe UI", 10, "italic"),
                bg=self.theme_colors['bg_card'],
                fg=self.theme_colors['fg_secondary']
            ).grid(row=1, column=0, columnspan=4, pady=20)
            return

        for idx, dev in enumerate(devices):
            d_hash, d_name, first, last = dev
            row_idx = idx + 1
            
            # Format times
            first_fmt = first.replace("T", " ")[:16]
            last_fmt = last.replace("T", " ")[:16]
            
            # Name
            tk.Label(content, text=d_name, font=("Segoe UI", 10), bg=self.theme_colors['bg_card'], fg=self.theme_colors['fg']).grid(row=row_idx, column=0, sticky="w", padx=10, pady=8)
            
            # First
            tk.Label(content, text=first_fmt, font=("Segoe UI", 10), bg=self.theme_colors['bg_card'], fg=self.theme_colors['fg_secondary']).grid(row=row_idx, column=1, sticky="w", padx=10, pady=8)
            
            # Last
            tk.Label(content, text=last_fmt, font=("Segoe UI", 10), bg=self.theme_colors['bg_card'], fg=self.theme_colors['fg_secondary']).grid(row=row_idx, column=2, sticky="w", padx=10, pady=8)
            
            # Action (Revoke)
            def do_revoke(dh=d_hash):
                if ask_yesno(self.root, "Revoke Device", "Are you sure you want to revoke this device?\nIt will be treated as NEW on next login."):
                    revoke_trusted_device(dh)
                    if self.controller:
                        self.controller.show_security_health()
            
            tk.Button(
                content,
                text="Revoke",
                font=("Segoe UI", 9),
                bg="#e74c3c",
                fg="white",
                relief="flat",
                cursor="hand2",
                command=do_revoke,
                width=10
            ).grid(row=row_idx, column=3, sticky="w", padx=10, pady=8)
            
        # Configure columns to resize nicely
        content.grid_columnconfigure(0, weight=2) # Device Name gets more space
        content.grid_columnconfigure(1, weight=1)
        content.grid_columnconfigure(2, weight=1)
        content.grid_columnconfigure(3, weight=0)
        



    def _show_email_config_dialog(self):
        """
        Flow to configure Email Notifications.
        """
        try:
            from gui.smtp_config_dialog import NotificationConfigDialog
            dlg = NotificationConfigDialog(self.root, self.fernet)
            self.root.wait_window(dlg)
            
            # Refresh checking if configured
            from core.mailer import is_email_configured
            
            # Update UI label if it exists
            if hasattr(self, 'email_status_label'):
                from core.database import get_alert_email
                new_email = get_alert_email()
                if new_email:
                    self.email_status_label.config(text=f"To: {new_email}", fg=self.theme_colors['fg_secondary'])
                else:
                    self.email_status_label.config(text="To: Not Configured", fg="#e74c3c")
                    
        except ImportError:
             show_error(self.root, "Error", "Config Dialog missing.")
        except Exception as e:
             show_error(self.root, "Error", f"Failed to open config: {e}")

    def _on_idle_time_change(self, value_str):
        """Handle idle time selection change"""
        try:
            minutes = int(value_str.split()[0])
            set_idle_lock_minutes(minutes)
            
            # Update runtime timer if controller is available
            if self.controller:
                self.controller.update_idle_timeout(minutes)
                
            # Optional: Show toast or feedback
            from gui.toast import show_toast
            show_toast(self.root, f"✅ Auto-lock set to {minutes} minutes", "success", duration=2000)
        except Exception as e:
            print(f"Error setting idle time: {e}")
    
    def _get_status_color(self, status_type):
        """Get color based on status type"""
        colors = {
            "success": "#27ae60",  # Green
            "warning": "#f39c12",  # Orange
            "info": "#3498db"      # Blue
        }
        return colors.get(status_type, self.theme_colors['fg_secondary'])
    
    def _go_back(self):
        """Handle back button click"""
        # Cleanup scroll binding
        if hasattr(self, '_unbind_scroll'):
            try:
                self._unbind_scroll()
            except Exception:
                pass
                
        if self.on_back:
            self.on_back()

