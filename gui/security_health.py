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

from core.utils import mask_login, password_strength_score, is_password_old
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
from gui.components.buttons import StyledButton, ModernButton


try:
    from core.decoy import safe_decrypt_fake
except ImportError:
    safe_decrypt_fake = None


def analyze_security_stats(fernet, fake_mode=False):
    """
    Analyze vault for security issues.
    Returns dict: {'weak_count': int, 'old_count': int}
    """
    rows = fetch_all_entries(fake=fake_mode)
    stats = {'weak_count': 0, 'old_count': 0}
    
    for _, _, blob in rows:
        try:
            payload = (
                safe_decrypt_fake(fernet, blob)
                if fake_mode and safe_decrypt_fake
                else decrypt_entry(fernet, blob)
            )
            
            # Weak Check
            password = payload.get("password", "")
            if password:
                strength = password_strength_score(password)
                if strength < 70:
                    stats['weak_count'] += 1
            
            # Old Check
            updated_str = payload.get("updated_at") or payload.get("created_at")
            if is_password_old(updated_str):
                stats['old_count'] += 1
                
        except Exception:
            continue
    
    return stats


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
        # self.root is now a Frame, use toplevel for window title
        toplevel = self.root.winfo_toplevel()
        toplevel.title("Password_Vault - Security Health")
        # toplevel.state("zoomed") # Already handled by main window
        
        # Configure Frame background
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

        self.icon_vault = load_icon("icon.png")
        self.icon_weak = load_icon("icon_weak.png")
        self.icon_cloud = load_icon("icon_backup.png")
        self.icon_lock = load_icon("icon_lock.png")
        self.icon_clipboard = load_icon("icon_clipboard.png")
        self.icon_mobile = load_icon("icon_mobile.png")
        
        # New Colorful Icons
        self.icon_notification = load_icon("icon_bell.png")
        self.icon_alert = load_icon("icon_siren.png")
        self.icon_notification = load_icon("icon_bell.png")
        self.icon_alert = load_icon("icon_siren.png")
        self.icon_devices = load_icon("icon_devices.png")
        self.icon_key = load_icon("icon_key.png")
        self.icon_privacy = load_icon("icon_privacy.png")
        
        # Device Icons (New)
        self.icon_device_pc = load_icon("icon_device_pc.png", size=(48, 48))
        self.icon_device_mobile = load_icon("icon_device_mobile.png", size=(48, 48))
        
        # Get security stats (Async Placeholder)
        self.weak_passwords = 0 # Placeholder until async calc
        self.old_passwords = 0  # Placeholder until async calc
        self.cloud_backup = is_cloud_backup_enabled()
        self.otp_enabled = is_otp_enabled()
        
        # Schedule Async Calculation
        self.root.after(200, self._calculate_stats_async)
        
        # UI State Storage for seamless updates
        self.ui_state = {
            'hero_score': None,
            'hero_status': None,
            'hero_icon': None,
            'hero_card': None,
            'checklist': [],
            'features': {} 
        }

        # Create UI
        self._setup_layout()

    def _calculate_security_score(self):
        """Calculate security score out of 100"""
        score = 0
        max_score = 100
        
        # 1. Weak Passwords (Max 30)
        if self.weak_passwords == 0:
            score += 30
        elif self.weak_passwords < 5:
            score += 15
        
        # 2. Old Passwords (Max 20) - NEW
        if self.old_passwords == 0:
            score += 20
        elif self.old_passwords < 5:
            score += 10
            
        # 3. 2FA (Max 30)
        if self.otp_enabled:
            score += 30
            
        # 4. Cloud Backup (Max 15)
        if self.cloud_backup:
            score += 15
            
        # 5. Auto Lock (Max 5)
        if get_idle_lock_minutes() > 0:
            score += 5
            
        return score

    def _create_hero_section(self, parent):
        """Create the top Hero section with Score details"""
        score = self._calculate_security_score()
        
        # Determine Color based on score
        # Determine Color based on score - NEW LOGIC (80+, 50-79, <50)
        if score >= 80:
            color = "#27ae60" # Green
            text_status = "Excellent"
            icon = "🛡️"
        elif score >= 50:
            color = "#f39c12" # Orange
            text_status = "Good"
            icon = "🛡️"
        else:
            color = "#e74c3c" # Red
            text_status = "At Risk"
            icon = "⚠️"

        # Hero Card
        hero_card = tk.Frame(
            parent,
            bg=self.theme_colors['bg_card'],
            relief="flat",
            bd=1,
            highlightbackground=color,
            highlightthickness=2 # Thicker border to emphasize importance
        )
        hero_card.pack(fill="x", pady=(0, 20))
        
        content = tk.Frame(hero_card, bg=self.theme_colors['bg_card'], padx=30, pady=25)
        content.pack(fill="both", expand=True)
        
        # Flexible Grid Layout for Hero
        # Col 0: Score & Icon
        # Col 1: Vertical Divider
        # Col 2: Checklist
        
        # --- Left Side: Score ---
        left_frame = tk.Frame(content, bg=self.theme_colors['bg_card'])
        left_frame.pack(side="left", padx=(0, 30))
        
        # Icon
        font_icon = font.Font(family="Segoe UI Emoji", size=48)
        lbl_icon = tk.Label(left_frame, text=icon, font=font_icon, bg=self.theme_colors['bg_card'], fg=color)
        lbl_icon.pack()
        
        # Score Value
        font_score = font.Font(family="Segoe UI", size=36, weight="bold")
        lbl_score = tk.Label(left_frame, text=f"{score}/100", font=font_score, bg=self.theme_colors['bg_card'], fg=self.theme_colors['fg'])
        lbl_score.pack()
        
        # Status Text
        font_status = font.Font(family="Segoe UI", size=14)
        lbl_status = tk.Label(left_frame, text=text_status, font=font_status, bg=self.theme_colors['bg_card'], fg=color)
        lbl_status.pack()
        
        # Progress Bar
        style = ttk.Style()
        style.theme_use('default')
        style.configure("Security.Horizontal.TProgressbar", 
                        background=color, 
                        troughcolor=self.theme_colors['bg_secondary'], 
                        borderwidth=0)
        
        pb = ttk.Progressbar(left_frame, value=score, maximum=100, style="Security.Horizontal.TProgressbar", length=140)
        pb.pack(pady=(10, 0))
        
        # --- Divider ---
        divider = tk.Frame(content, bg=self.theme_colors['border'], width=2)
        divider.pack(side="left", fill="y", padx=20, pady=10)
        
        # --- Right Side: Checklist ---
        right_frame = tk.Frame(content, bg=self.theme_colors['bg_card'])
        right_frame.pack(side="left", fill="both", expand=True)
        
        # Checklist Items
        self.ui_state['checklist'] = [] # Reset checklist
        self._add_hero_checklist_item(right_frame, "No weak passwords", self.weak_passwords == 0, f"{self.weak_passwords} weak passwords found", "weak_passwords")
        self._add_hero_checklist_item(right_frame, "No old passwords", self.old_passwords == 0, f"{self.old_passwords} old passwords found", "old_passwords")
        self._add_hero_checklist_item(right_frame, "Two-Factor Authentication enabled", self.otp_enabled, "2FA is disabled", "otp")
        self._add_hero_checklist_item(right_frame, "Cloud Backup active", self.cloud_backup, "Local backup only", "backup")
        self._add_hero_checklist_item(right_frame, "Auto-Lock enabled", get_idle_lock_minutes() > 0, "Auto-Lock is OFF", "autolock")
        
        # Store Hero References
        self.ui_state['hero_score'] = lbl_score
        self.ui_state['hero_status'] = lbl_status
        self.ui_state['hero_icon'] = lbl_icon
        self.ui_state['hero_card'] = hero_card
        
    def _add_hero_checklist_item(self, parent, success_text, is_success, failure_text, item_id):
        row = tk.Frame(parent, bg=self.theme_colors['bg_card'])
        row.pack(fill="x", pady=6)
        
        # Badge Logic
        badge_text = "✔ SECURE" if is_success else "❌ ATTENTION"
        badge_bg = "#27ae60" if is_success else "#e74c3c"
        
        lbl_badge = tk.Label(
            row, 
            text=badge_text, 
            fg="white", 
            bg=badge_bg, 
            font=("Segoe UI", 8, "bold"),
            padx=8,
            pady=2
        )
        lbl_badge.pack(side="left", padx=(0, 12))
        
        text = success_text if is_success else failure_text
        
        lbl_text = tk.Label(row, text=text, fg=self.theme_colors['fg'], bg=self.theme_colors['bg_card'], font=("Segoe UI", 11))
        lbl_text.pack(side="left")

        # Store reference
        self.ui_state['checklist'].append({
            'id': item_id,
            'badge_label': lbl_badge, 
            'text_label': lbl_text,
            'success_text': success_text,
            'failure_text': failure_text
        })

    def _render_breach_protocol(self, parent):
        """Render the isolated high-priority Breach Protocol section"""
        
        # Container with Red Outline
        container = tk.Frame(
            parent,
            bg=self.theme_colors['bg_card'],
            relief="flat",
            bd=1,
            highlightbackground="#e74c3c", # Red Border
            highlightthickness=2
        )
        container.pack(fill="x", pady=(30, 20))
        
        content = tk.Frame(container, bg=self.theme_colors['bg_card'], padx=24, pady=20)
        content.pack(fill="both", expand=True)
        
        # Header Row
        header_frame = tk.Frame(content, bg=self.theme_colors['bg_card'])
        header_frame.pack(fill="x", pady=(0, 10))
        
        # Warning Icon
        if self.icon_alert:
             tk.Label(header_frame, image=self.icon_alert, bg=self.theme_colors['bg_card']).pack(side="left", padx=(0, 10))
        else:
             tk.Label(header_frame, text="🚨", font=("Segoe UI Emoji", 24), bg=self.theme_colors['bg_card']).pack(side="left", padx=(0, 10))
             
        # Red Title
        tk.Label(
            header_frame, 
            text="I Suspect a Breach", 
            font=("Segoe UI", 16, "bold"), 
            bg=self.theme_colors['bg_card'], 
            fg="#e74c3c"
        ).pack(side="left")
        
        # Description Text (Serious & Professional)
        tk.Label(
            content,
            text="Immediately lock vault, revoke all sessions, and force master password reset.",
            font=("Segoe UI", 11),
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg']
        ).pack(anchor="w", pady=(0, 20))
        
        # Action Button (Full Width or Prominent)
        StyledButton(
            content,
            text="TRIGGER LOCKDOWN",
            command=lambda: trigger_emergency_lockdown(self.controller),
            button_type="danger",
            theme_colors=self.theme_colors
        ).pack(anchor="w")

    def _calculate_stats_async(self):
        """
        Calculate heavy stats in background (simulated via After for now, 
        or just delayed to let window render first).
        Ideally this would be threaded, but even delaying it after mainloop start helps UX significantly.
        """
        try:
            # 1. Heavy Calculation
            stats = analyze_security_stats(self.fernet, self.fake_mode)
            self.weak_passwords = stats['weak_count']
            self.old_passwords = stats['old_count']
            
            # 2. Update status of Weak Passwords card
            # We need to find the specific card. 
            # Since we don't have direct ref to the card widget easily without rebuilding,
            # we can just call update_ui_view() which refreshes data-driven elements.
            self.update_ui_view()
            
        except Exception as e:
            print(f"Error in async calc: {e}")

    def _setup_layout(self):
        """Setup the scrollable layout structure"""
        # Main container (Canvas wrapper)
        wrapper = tk.Frame(self.root, bg=self.theme_colors['bg_secondary'])
        wrapper.pack(fill="both", expand=True, padx=(40, 20), pady=(40, 0)) # Less right padding to accommodate scrollbar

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
        
        self.frame_id = canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        
        # Update canvas frame width on canvas resize (to fit width)
        def _configure_frame(event):
             canvas.itemconfig(self.frame_id, width=event.width)
             
        canvas.bind("<Configure>", _configure_frame)

        canvas.configure(yscrollcommand=scrollbar.set)
        
        # --- STICKY FOOTER REMOVED ----
        # User requested removal of "Back to Dashboard" button as sidebar handles navigation.
        
        # Hover effect removed - handled by StyledButton
        pass
        
        # Hover effect removed - handled by StyledButton
        pass
        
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

        # Initial Refresh
        self.refresh_ui()

    def refresh_ui(self):
        """Refresh the entire UI content"""
        # 1. Clear existing content and references
        self.email_status_label = None
        self.otp_toggle_btn = None
        
        # Reset references
        self.ui_state = {
            'hero_score': None,
            'hero_status': None,
            'hero_icon': None,
            'hero_card': None,
            'checklist': [],
            'features': {}
        }
        
        for widget in self.scrollable_frame.winfo_children():
            widget.destroy()
            
        # 2. Re-fetch stats (Lightweight only)
        # self.weak_passwords = ... (Handled by async calc now)
        self.cloud_backup = is_cloud_backup_enabled()
        self.otp_enabled = is_otp_enabled()
        
        # 3. Re-draw Content
        self._draw_content()

    def update_ui_view(self):
        """
        Seamlessly update UI elements without rebuilding.
        Uses cached references in self.ui_state.
        """
        # 1. Re-fetch stats (Lightweight)
        # weak_passwords is treated as static/cached for this view update to avoid lag
        self.cloud_backup = is_cloud_backup_enabled()
        self.otp_enabled = is_otp_enabled()
        
        # 2. Recalculate Score
        score = self._calculate_security_score()
        
        # 3. Update Hero Section
        if self.ui_state.get('hero_score'):
            # Color Logic
            # Color Logic - Updated
            if score >= 80:
                color = "#27ae60"
                text_status = "Excellent"
                icon = "🛡️"
            elif score >= 50:
                color = "#f39c12"
                text_status = "Good"
                icon = "🛡️"
            else:
                color = "#e74c3c"
                text_status = "At Risk"
                icon = "⚠️"
                
            self.ui_state['hero_score'].config(text=f"{score}/100", fg=self.theme_colors['fg'])
            self.ui_state['hero_status'].config(text=text_status, fg=color)
            self.ui_state['hero_icon'].config(text=icon, fg=color)
            if self.ui_state.get('hero_card'):
                 self.ui_state['hero_card'].config(highlightbackground=color)
                 
        # 4. Update Checklist Items
        for item in self.ui_state.get('checklist', []):
            is_success = False
            text = "" # Ensure text is initialized
            
            if item['id'] == 'weak_passwords':
                is_success = self.weak_passwords == 0
                text = item['success_text'] if is_success else f"{self.weak_passwords} weak passwords found"
            elif item['id'] == 'old_passwords':
                is_success = self.old_passwords == 0
                text = item['success_text'] if is_success else f"{self.old_passwords} old passwords found"
            elif item['id'] == 'otp':
                is_success = self.otp_enabled
                text = item['success_text'] if is_success else item['failure_text']
            elif item['id'] == 'backup':
                is_success = self.cloud_backup
                text = item['success_text'] if is_success else item['failure_text']
            elif item['id'] == 'autolock':
                is_success = get_idle_lock_minutes() > 0
                text = item['success_text'] if is_success else item['failure_text']
            
            # Update Item UI
            badge_text = "✔ SECURE" if is_success else "❌ ATTENTION"
            badge_bg = "#27ae60" if is_success else "#e74c3c"
            
            item['badge_label'].config(text=badge_text, bg=badge_bg)
            item['text_label'].config(text=text, fg=self.theme_colors['fg'])
            
        # 5. Update Features (2FA Button)
        otp_feat = self.ui_state['features'].get('otp')
        if otp_feat and otp_feat.get('btn'):
             if self.otp_enabled:
                 otp_feat['btn'].config(text="DISABLE 2FA", bg="#e74c3c")
             else:
                 otp_feat['btn'].config(text="ENABLE 2FA", bg="#3498db")

    def _draw_content(self):
        """Draw all content widgets into scrollable frame"""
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
        
        # --- HERO SECTION (NEW) ---
        self._create_hero_section(main_frame)
        
        # Security features container
        features_frame = tk.Frame(main_frame, bg=self.theme_colors['bg_secondary'])
        features_frame.pack(fill="both", expand=True)
        
        # Security features list
        # Define Sections and their features
        # 1. 🔑 Account Protection
        account_features = [
            {
                "icon": "🔐",
                "image": self.icon_vault,
                "title": "Master Password", # simplified title
                "status": "Strong",
                "status_type": "success",
                "description": "Primary access key used to encrypt your vault",
                "actions": [
                    {
                        "text": "Change Password",
                        "type": "primary",
                        "cmd": lambda: change_master_password(self.controller)
                    }
                ] if not self.fake_mode else []
            },
            {
                "icon": "🔑",
                "image": self.icon_mobile,
                "title": "Two-Factor Authentication",
                "status": "Enabled" if self.otp_enabled else "Disabled",
                "status_type": "success" if self.otp_enabled else "warning",
                "description": "Additional security layer for vault access",
                "replace_status_with_action": True,
                "actions": [
                    {
                        "text": "DISABLE 2FA" if self.otp_enabled else "ENABLE 2FA",
                        "type": "danger" if self.otp_enabled else "primary",
                        "cmd": self._handle_2fa_toggle
                    },
                    {
                        "text": "Regenerate Codes",
                        "type": "secondary",
                        "cmd": lambda: regenerate_recovery_codes(self.controller)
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
                "icon": "⚠️",
                "image": self.icon_weak,
                "title": "Weak Passwords",
                "status": f"{self.weak_passwords} Found",
                "status_type": "warning" if self.weak_passwords > 0 else "success",
                "description": "Passwords with low security score (< 70)",
                "action_text": "View Weak Passwords",
                "action_cmd": None 
            }
        ]

        # 2. 💾 Backup & Recovery
        backup_features = [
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
                        "type": "primary",
                        "cmd": lambda: manual_backup(self.controller)
                    },
                    { # Import/Export technically part of backup controls
                        "text": "Export",
                        "type": "secondary",
                        "cmd": lambda: gui_export(self.controller)
                    },
                    {
                        "text": "Import",
                        "type": "secondary",
                        "cmd": lambda: gui_import(self.controller)
                    }
                ] if not self.fake_mode else []
            }
        ]
        
        if not self.fake_mode:
            backup_features.append({
                "icon": "🎭", 
                "image": self.icon_lock,
                "title": "Decoy Vault",
                "status": "Configured" if self.master_password else "Ready",
                "status_type": "info",
                "description": "Create a fake vault to show under duress",
                "actions": [
                    {
                        "text": "Configure Decoy",
                        "type": "primary",
                        "cmd": lambda: open_decoy_settings(self.controller)
                    }
                ]
            })

        # 3. 🧹 Privacy Controls
        privacy_features = [
             {
                "icon": "📋",
                "image": self.icon_clipboard,
                "title": "Clipboard Clear",
                "status": "ON",
                "status_type": "success",
                "description": f"Passwords cleared after {CLIPBOARD_CLEAR_SEC}s"
            }
        ]
        
        if not self.fake_mode:
            privacy_features.append({
                "icon": "🔔",
                "image": self.icon_notification,
                "title": "Email Notifications",
                "status": "Configured",
                "status_type": "info",
                "description": "Manage security alerts sent to your email",
                "is_notification_card": True
            })

        # 4. 🚨 Emergency & Devices
        emergency_features = []
        # Note: Trusted Devices will be rendered here via _render_section logic if we pass empty list but prompt trusted devices
        
        # Render Logic
        # Render Logic
        self._render_section(main_frame, "Account Protection", account_features, icon_image=self.icon_key)
        self._render_section(main_frame, "Backup & Recovery", backup_features, icon_image=self.icon_cloud)
        self._render_section(main_frame, "Privacy Controls", privacy_features, icon_image=self.icon_privacy)
        
        # Trusted Devices Section (Renamed slightly for clarity if it's just devices now)
        self._render_section(main_frame, "Trusted Devices", emergency_features, icon_image=self.icon_devices, include_trusted_devices=True)
        
        # --- BREACH PROTOCOL (ISOLATED) ---
        if not self.fake_mode:
             self._render_breach_protocol(main_frame)
       
    def _render_section(self, parent, title, features, icon_image=None, include_trusted_devices=False):
        if not features and not include_trusted_devices: return

        # Section Container
        section_frame = tk.Frame(parent, bg=self.theme_colors['bg_secondary'])
        section_frame.pack(fill="x", pady=(10, 20))
        
        # Header Row
        header_row = tk.Frame(section_frame, bg=self.theme_colors['bg_secondary'])
        header_row.pack(anchor="w", pady=(0, 10))

        # Icon (Image or fallback)
        if icon_image:
             tk.Label(
                 header_row, 
                 image=icon_image, 
                 bg=self.theme_colors['bg_secondary']
             ).pack(side="left", padx=(0, 10))

        # Header Text
        header = tk.Label(
            header_row, 
            text=title, 
            font=("Segoe UI", 16, "bold"),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg']
        )
        header.pack(side="left")
        
        # Grid Container
        grid_frame = tk.Frame(section_frame, bg=self.theme_colors['bg_secondary'])
        grid_frame.pack(fill="x")
        
        # Grid Cards
        for i, feature in enumerate(features):
            card = self._create_feature_card(grid_frame, feature)
            card.grid(row=i // 2, column=i % 2, padx=10, pady=10, sticky="nsew")
        
        # Uniform Row Heights
        num_rows = (len(features) + 1) // 2
        for r in range(num_rows):
            grid_frame.grid_rowconfigure(r, weight=1, uniform="card_row")
            
        grid_frame.grid_columnconfigure(0, weight=1, uniform="card_col")
        grid_frame.grid_columnconfigure(1, weight=1, uniform="card_col")
        
        # Trusted Devices Table (Special Case)
        if include_trusted_devices and not self.fake_mode:
            # Add spacer
            tk.Frame(section_frame, bg=self.theme_colors['bg_secondary'], height=20).pack()
            self._render_trusted_devices_section(section_frame)
        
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
            
        # Seamless Update
        self.update_ui_view()
        
        # Also update global controller state silently if needed
        # if self.controller: ...

    def _create_feature_card(self, parent, feature):
        """Create a single security feature card"""
        card = tk.Frame(
            parent,
            bg=self.theme_colors['bg_card'],
            relief="flat",
            bd=1,
            highlightbackground="#2c2c2c", # Subtle border per request
            highlightthickness=1
        )
        
        # Hover Effect
        def on_enter(e):
            card.config(highlightbackground="#4a4a4a") # Slightly lighter on hover
            
        def on_leave(e):
            card.config(highlightbackground="#2c2c2c")
            
        card.bind("<Enter>", on_enter)
        card.bind("<Leave>", on_leave)
        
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
            # --- Create Widgets FIRST ---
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

            # Callback specific for Email
            def on_email_toggle(state):
                if state:
                    # Show contents
                    if self.email_status_label:
                        self.email_status_label.pack(side="left")
                    if config_btn:
                        config_btn.pack(side="right")
                else:
                    # Hide contents (Frame stays size)
                    if self.email_status_label:
                        self.email_status_label.pack_forget()
                    if config_btn:
                        config_btn.pack_forget()

            # Create Toggle (Triggers callback immediately)
            add_toggle("Enable Email Notifications", "email_notifications_enabled", True, callback=on_email_toggle)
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
                
                btn = StyledButton(
                    btn_frame,
                    text=action["text"],
                    command=action["cmd"],
                    button_type=action.get("type", "primary"),
                    theme_colors=self.theme_colors
                )
                btn.pack(side="left")
                
                if feature["title"] == "Two-Factor Authentication":
                    self.otp_toggle_btn = btn
                    # Store ref for 2FA button
                    self.ui_state['features']['otp'] = {'btn': btn, 'status_label': None}
                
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
                
                # Store ref if needed (e.g. for Weak Passwords count if we updated it live)
                if feature["title"] == "Two-Factor Authentication":
                     # This path is taken if replace_status_with_action is False (not current case for 2FA but safe to handle)
                     # Actually 2FA uses replace_status_with_action=True, so logic is in 'if' block above.
                     pass
                elif feature["title"] == "Weak Passwords":
                     self.ui_state['features']['weak_passwords'] = {'status_label': status_label}
        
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
                StyledButton(
                    action_frame,
                    text=action["text"],
                    command=action["cmd"],
                    button_type=action.get("type", "primary"),
                    theme_colors=self.theme_colors
                ).pack(side="right", padx=(5, 0))
        
        return card

    def _render_trusted_devices_section(self, parent):
        """Render the list of trusted devices using Grid layout"""
        
        # Header removed - already rendered by _render_section
        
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
        cols = ["Device", "Last Active", "Revoke"] # Simplified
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
            ).grid(row=1, column=0, columnspan=3, pady=20)
            return

        from gui.vault_actions import time_ago

        for idx, dev in enumerate(devices):
            d_hash, d_name, first, last = dev
            row_idx = idx + 1
            
            # Icon Logic
            display_icon = self.icon_device_pc # Default PC
            is_image = True
            
            if "mobile" in d_name.lower() or "phone" in d_name.lower():
                display_icon = self.icon_device_mobile
            elif "chrome" in d_name.lower():
                display_icon = "🌐" # Fallback for now until we generate web icon
                is_image = False

            # Last Active Badge Logic
            last_active_str = time_ago(last)
            
            # --- Column 0: Device with Icon ---
            dev_frame = tk.Frame(content, bg=self.theme_colors['bg_card'])
            dev_frame.grid(row=row_idx, column=0, sticky="w", padx=10, pady=8)
            
            if is_image and display_icon:
                tk.Label(dev_frame, image=display_icon, bg=self.theme_colors['bg_card']).pack(side="left", padx=(0, 8))
            else:
                tk.Label(dev_frame, text=display_icon, font=("Segoe UI Emoji", 14), bg=self.theme_colors['bg_card'], fg=self.theme_colors['fg']).pack(side="left", padx=(0, 8))
            
            # Name Stack
            name_stack = tk.Frame(dev_frame, bg=self.theme_colors['bg_card'])
            name_stack.pack(side="left")
            tk.Label(name_stack, text=d_name, font=("Segoe UI", 10, "bold"), bg=self.theme_colors['bg_card'], fg=self.theme_colors['fg']).pack(anchor="w")
            tk.Label(name_stack, text="Windows • Unknown Location", font=("Segoe UI", 8), bg=self.theme_colors['bg_card'], fg=self.theme_colors['fg_secondary']).pack(anchor="w")


            # --- Column 1: Last Active Badge ---
            badge_frame = tk.Frame(content, bg=self.theme_colors['bg_secondary'], padx=8, pady=2) # Pill shape-ish
            badge_frame.grid(row=row_idx, column=1, sticky="w", padx=10, pady=8)
            # determine color based on recency?
            tk.Label(
                badge_frame, 
                text=last_active_str, 
                font=("Segoe UI", 9), 
                bg=self.theme_colors['bg_secondary'], 
                fg=self.theme_colors['fg']
            ).pack()
            
            
            # --- Column 2: Revoke Icon ---
            # Action (Revoke)
            def do_revoke(dh=d_hash):
                if ask_yesno(self.root, "Revoke Device", "Are you sure you want to revoke this device?\nIt will be treated as NEW on next login."):
                    revoke_trusted_device(dh)
                    if self.controller:
                        self.controller.show_security_health()
            
            btn_revoke = tk.Label(
                content,
                text="🗑️",
                font=("Segoe UI Emoji", 12),
                bg=self.theme_colors['bg_card'],
                fg="#e74c3c", # Danger Red
                cursor="hand2"
            )
            btn_revoke.grid(row=row_idx, column=2, sticky="w", padx=10, pady=8)
            btn_revoke.bind("<Button-1>", lambda e, dh=d_hash: do_revoke(dh))
            
            
        # Configure columns
        content.grid_columnconfigure(0, weight=3) 
        content.grid_columnconfigure(1, weight=1)
        content.grid_columnconfigure(2, weight=1)
            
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
            
            # Seamless Update
            self.update_ui_view()
        except Exception as e:
            print(f"Error setting idle time: {e}")
    
    def _get_status_color(self, status_type):
        """Get color based on status type"""
        colors = {
            "success": "#27ae60",  # Green (Safe/Enabled)
            "warning": "#f39c12",  # Orange (Warning)
            "info": "#3498db",     # Blue (Neutral)
            "danger": "#e74c3c"    # Red (Critical/Emergency)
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

