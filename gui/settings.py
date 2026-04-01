import tkinter as tk
from tkinter import ttk, font
import os
from PIL import Image, ImageTk

from gui.theme import get_theme, get_theme_colors
from gui.components.buttons import ModernButton
from gui.components.toggle import ToggleSwitch
from gui.auth_controller import change_master_password, open_decoy_settings
from gui.modern_dialogs import show_error, show_info
from gui.toast import show_toast

from core.database import (
    get_notification_setting, set_notification_setting,
    get_alert_email, get_idle_lock_minutes, set_idle_lock_minutes
)
from gui.otp_controller import enable_otp, disable_otp
from gui.recovery_ui import regenerate_recovery_codes
from gui.backup_ui import manual_backup, gui_export, gui_import
from core.config import CLIPBOARD_CLEAR_SEC, BACKUP_DIR

class SettingsScreen:
    """
    Settings Page with Card Layout.
    Consistent with Security Health page design.
    """
    def __init__(self, root, fernet, controller=None):
        self.root = root
        self.fernet = fernet
        self.controller = controller
        self.fake_mode = getattr(controller, 'fake_mode', False)
        self.master_password = getattr(controller, 'master_password', None)
        self.used_recovery_login = getattr(controller, 'used_recovery_login', False)
        
        self.current_theme = get_theme()
        self.theme_colors = get_theme_colors(self.current_theme)
        
        
        self.root.configure(bg=self.theme_colors['bg_secondary'])
        
        self._setup_layout()
        
    def _setup_layout(self):
        wrapper = tk.Frame(self.root, bg=self.theme_colors['bg_secondary'])
        wrapper.pack(fill="both", expand=True, padx=40, pady=(20, 0))

        self.canvas = tk.Canvas(
            wrapper, 
            bg=self.theme_colors['bg_secondary'], 
            highlightthickness=0
        )
        
        style = ttk.Style()
        if self.current_theme == "dark":
            try:
                if "clam" in style.theme_names():
                    style.theme_use("clam")
            except:
                pass
            style.configure("Vertical.TScrollbar", background="#555555", troughcolor="#2a2a2a", bordercolor="#2a2a2a", arrowcolor="#e0e0e0", width=6, relief="flat")
            style.configure("TCombobox", fieldbackground="#2d2d2d", background="#2d2d2d", foreground="white", bordercolor="#333333", arrowcolor="white")

        self.scrollbar = ttk.Scrollbar(
            wrapper, 
            orient="vertical", 
            command=self.canvas.yview
        )
        
        self.scrollable_frame = tk.Frame(self.canvas, bg=self.theme_colors['bg_secondary'])
        
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        
        self.frame_id = self.canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        
        def _on_frame_configure(event):
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))
            
        def _on_canvas_configure(event):
            self.canvas.itemconfig(self.frame_id, width=event.width)

        self.scrollable_frame.bind("<Configure>", _on_frame_configure)
        self.canvas.bind("<Configure>", _on_canvas_configure)

        def _on_mousewheel(event):
            self.canvas.yview_scroll(int(-1*(event.delta/120)), "units")
        
        self.canvas.bind("<Enter>", lambda e: self.canvas.bind_all("<MouseWheel>", _on_mousewheel))
        self.canvas.bind("<Leave>", lambda e: self.canvas.unbind_all("<MouseWheel>"))

        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y", pady=(0, 20))

        main_frame = self.scrollable_frame
        
        header_frame = tk.Frame(main_frame, bg=self.theme_colors['bg_secondary'])
        header_frame.pack(fill="x", pady=(0, 20)) 
        
        title_font = font.Font(family="Segoe UI", size=28, weight="bold")
        title_frame = tk.Frame(header_frame, bg=self.theme_colors['bg_secondary'])
        title_frame.pack(anchor="w")
        
        tk.Label(
            title_frame,
            text="⚙️",
            font=title_font,
            bg=self.theme_colors['bg_secondary'],
            fg="#3498db"
        ).pack(side="left", padx=(0, 10))
        
        tk.Label(
            title_frame,
            text="Settings",
            font=title_font,
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg']
        ).pack(side="left")
        tk.Label(
            header_frame,
            text="Manage application preferences and security",
            font=("Segoe UI", 12),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg_secondary']
        ).pack(anchor="w", pady=(4, 0))
        
        is_dark = self.current_theme == 'dark'
        self._create_card(
            main_frame,
            title="Appearance",
            icon="🎨",
            description="Customize the application look and feel.",
            actions=[
                {
                    "type": "toggle",
                    "text_off": "☀️ Light",
                    "text_on": "🌙 Dark",
                    "state": is_dark,
                    "cmd": self.controller.toggle_theme_mode if self.controller else None
                }
            ]
        )
        
        self._create_card(
            main_frame,
            title="Master Password",
            icon="🔐",
            description="Change your primary access key.",
            actions=[
                {
                    "text": "Change Password",
                    "cmd": lambda: change_master_password(self.controller),
                    "type": "primary"
                }
            ]
        )
        
        if not getattr(self.controller, 'fake_mode', False):
            self._create_card(
                main_frame,
                title="Decoy Vault",
                icon="🎭",
                description="Configure specific passwords to show in Decoy Mode.",
                actions=[
                    {
                        "text": "Configure Decoy",
                        "cmd": lambda: open_decoy_settings(self.controller),
                        "type": "primary"
                    }
                ]
            )
        
        is_cloud = "OneDrive" in BACKUP_DIR
        self._create_card(
            main_frame,
            title="Cloud Backup",
            icon="☁️",
            description="Manage your vault backups and data portability.",
            status="Enabled" if is_cloud else "Local Only",
            status_type="success" if is_cloud else "warning",
            actions=[
                {"text": "Backup Now", "cmd": lambda: manual_backup(self.controller), "type": "primary"},
                {"text": "Export", "cmd": lambda: gui_export(self.controller), "type": "secondary"},
                {"text": "Import", "cmd": lambda: gui_import(self.controller), "type": "secondary"}
            ]
        )
            
        self._create_card(
            main_frame,
            title="Account Session",
            icon="🚪",
            description="End your current session securely.",
            actions=[
                {
                    "text": "Logout",
                    "cmd": self.controller.logout if self.controller else None,
                    "type": "danger",
                    "bg_override": "#e74c3c",
                    "hover_override": "#c0392b"
                }
            ],
            danger=True
        )

        self._create_card(
            main_frame,
            title="Clipboard Clear",
            icon="📋",
            description=f"Passwords are automatically cleared after {CLIPBOARD_CLEAR_SEC} seconds for your security.",
            status="ON",
            status_type="success"
        )
        if not getattr(self.controller, 'fake_mode', False):
            self._create_card(
                main_frame,
                title="Email Notifications",
                icon="🔔",
                description="Manage security alerts sent directly to your inbox.",
                is_notification_card=True
            )

        if not getattr(self.controller, 'fake_mode', False):
            self._create_card(
                main_frame,
                title="Two-Factor Authentication",
                icon="🔑",
                description="Additional security layer for vault access.",
                is_otp_card=True
            )
            
        if not getattr(self.controller, 'fake_mode', False):
            self._create_card(
                main_frame,
                title="Auto Lock",
                icon="🔐",
                description="Vault automatically locks after inactivity.",
                is_autolock_card=True
            )

    def _create_card(self, parent, title, icon, description, actions=None, danger=False, status=None, status_type=None, is_notification_card=False, is_otp_card=False, is_autolock_card=False):
        """Create a setting card"""
        if len(description) > 85:
            description = description[:82] + "..."
        bg_normal = self.theme_colors['bg_card']
        
        if self.current_theme == 'dark':
             bg_hover = "#2a2a2a"
             border_normal = "#333333"
             border_hover = "#555555"
        else:
             bg_hover = "#f8f9fa"
             border_normal = "#e0e0e0"
             border_hover = "#b0b0b0"

        card = tk.Frame(
            parent,
            bg=bg_normal,
            relief="flat",
            bd=1,
            highlightthickness=1,
            highlightbackground=border_normal
        )
        card.pack(fill="x", pady=(0, 12))
        
        content = tk.Frame(card, bg=bg_normal, padx=24, pady=12)
        content.pack(fill="both", expand=True)

        def update_bg(widget, color):
            try:
                if isinstance(widget, (tk.Label, tk.Frame, tk.Canvas)):
                     widget.config(bg=color)
                for child in widget.winfo_children():
                    if not isinstance(child, (ttk.Separator, ttk.Progressbar)):
                         update_bg(child, color)
            except:
                pass

        def on_enter(e):
             card.config(highlightbackground=border_hover, bg=bg_hover)
             update_bg(content, bg_hover)
             
        def on_leave(e):
             card.config(highlightbackground=border_normal, bg=bg_normal)
             update_bg(content, bg_normal)
             
        card.bind("<Enter>", on_enter)
        card.bind("<Leave>", on_leave)
        content.bind("<Enter>", on_enter)
        content.bind("<Leave>", on_leave)
        
        main_layout = tk.Frame(content, bg=bg_normal)
        main_layout.pack(fill="both", expand=True)

        info_zone = tk.Frame(main_layout, bg=bg_normal)
        info_zone.pack(side="left", fill="both", expand=True)

        action_zone = tk.Frame(main_layout, bg=bg_normal)
        action_zone.pack(side="right", fill="y", padx=(20, 0))
        info_inner = tk.Frame(info_zone, bg=bg_normal)
        info_inner.pack(side="top", anchor="w", pady=(15, 0))

        header_row = tk.Frame(info_inner, bg=bg_normal)
        header_row.pack(fill="x", pady=(0, 5))
        icon_colors = {
            "🎨": "#FF6B6B", "🔐": "#F39C12", "🎭": "#9B59B6",
            "☁️": "#3498DB", "🚪": "#E74C3C", "📋": "#27AE60",
            "🔔": "#FF9500", "🔑": "#F1C40F", "⚙️": "#95A5A6"
        }
        icon_color = icon_colors.get(icon, "#3498DB")

        tk.Label(
            header_row,
            text=icon,
            font=("Segoe UI Emoji", 20),
            bg=bg_normal,
            fg=icon_color
        ).pack(side="left", padx=(0, 15))



        tk.Label(
            header_row,
            text=title,
            font=("Segoe UI", 14, "bold"),
            bg=bg_normal,
            fg=self.theme_colors['fg']
        ).pack(side="left")
        
        tk.Label(
            info_inner,
            text=description,
            font=("Segoe UI", 10),
            bg=bg_normal,
            fg=self.theme_colors['fg_secondary'],
            justify="left",
            wraplength=400
        ).pack(anchor="w", pady=(0, 5))

        if status:
            color = "#27ae60" if status_type == "success" else self.theme_colors['fg_secondary']
            tk.Label(
                info_inner,
                text=f"✓ {status}",
                font=("Segoe UI", 10, "bold"),
                bg=bg_normal,
                fg=color
            ).pack(anchor="w")

        action_inner = tk.Frame(action_zone, bg=bg_normal)
        action_inner.pack(side="top", anchor="e", pady=(15, 0))

        if is_notification_card:
            is_email_active = get_notification_setting("email_notifications_enabled", True)
            
            def _on_notif_toggle(new_state):
                set_notification_setting("email_notifications_enabled", new_state)
                if new_state:
                    self.config_btn.pack(side="top", pady=(10, 0))
                else:
                    self.config_btn.pack_forget()
                show_toast(self.root, f"Email alerts {'Enabled' if new_state else 'Disabled'}", "success" if new_state else "error")

            ToggleSwitch(
                action_inner,
                initial_state=is_email_active,
                command=_on_notif_toggle,
                bg=bg_normal,
                width=58, height=32,
                show_icon=False
            ).pack(side="top", anchor="e")

            self.config_btn = ModernButton(
                action_inner,
                text="Configure SMTP",
                command=self._show_email_config_dialog,
                bg_color="#333333" if self.current_theme == "dark" else "#ecf0f1",
                hover_color="#555555" if self.current_theme == "dark" else "#bdc3c7",
                fg_color="white" if self.current_theme == "dark" else "#2c3e50",
                width=180, height=35,
                parent_bg=bg_normal
            )
            
            if is_email_active:
                self.config_btn.pack(side="top", pady=(10, 0))

        if is_otp_card:
            from core.database import load_security_value
            is_otp_enabled = load_security_value("otp_secret") is not None
            
            self.otp_btn = ModernButton(
                action_inner,
                text="Disable 2FA" if is_otp_enabled else "Enable 2FA",
                command=self._handle_2fa_toggle,
                bg_color="#e74c3c" if is_otp_enabled else self.theme_colors.get('button_bg', "#3498db"),
                hover_color="#c0392b" if is_otp_enabled else self.theme_colors.get('button_hover', "#5dade2"),
                width=180, height=35,
                parent_bg=bg_normal
            )
            self.otp_btn.pack(side="top")

            if is_otp_enabled:
                ModernButton(
                    action_inner,
                    text="Regenerate Codes",
                    command=lambda: regenerate_recovery_codes(self.controller),
                    bg_color=self.theme_colors['bg_secondary'],
                    hover_color=self.theme_colors['border'],
                    fg_color=self.theme_colors['fg'],
                    width=180, height=35,
                    parent_bg=bg_normal
                ).pack(side="top", pady=(10, 0))

        if is_autolock_card:
            current_min = get_idle_lock_minutes()
            is_on = current_min > 0
            
            def _on_lock_toggle():
                new_state = hasattr(toggle_btn, 'text') and "Enable" in toggle_btn.text
                if new_state:
                    self._on_idle_time_change("1 min")
                else:
                    self._on_idle_time_change("0 min")
                
                txt = "Disable Auto Lock" if new_state else "Enable Auto Lock"
                bgc = "#e74c3c" if new_state else self.theme_colors.get('button_bg', "#27ae60")
                hvc = "#c0392b" if new_state else self.theme_colors.get('button_hover', "#2ecc71")
                
                toggle_btn.text = txt
                toggle_btn.bg_color = bgc
                toggle_btn.hover_color = hvc
                if hasattr(toggle_btn, '_normal_bg'):
                    toggle_btn._normal_bg = toggle_btn._create_pil_bg(bgc)
                    toggle_btn._hover_bg = toggle_btn._create_pil_bg(hvc)
                    toggle_btn.render()
                else:
                    try:
                        toggle_btn.config(bg=bgc)
                    except:
                        pass
                
                if new_state:
                    timeout_row.pack(side="top", pady=(10, 0))
                else:
                    timeout_row.pack_forget()

            toggle_btn = ModernButton(
                action_inner,
                text="Disable Auto Lock" if is_on else "Enable Auto Lock",
                command=_on_lock_toggle,
                bg_color="#e74c3c" if is_on else self.theme_colors.get('button_bg', "#27ae60"),
                hover_color="#c0392b" if is_on else self.theme_colors.get('button_hover', "#2ecc71"),
                width=180, height=35,
                parent_bg=bg_normal
            )
            toggle_btn.pack(side="top", anchor="e")
            
            timeout_row = tk.Frame(action_inner, bg=bg_normal)
            if is_on:
                timeout_row.pack(side="top", pady=(10, 0))
                
            values = ["1 min", "2 min", "5 min", "10 min", "15 min", "30 min"]
            current_str = f"{current_min} min" if current_min > 0 else "1 min"
            
            combo = ttk.Combobox(
                timeout_row,
                values=values,
                state="readonly",
                width=8,
                font=("Segoe UI", 9)
            )
            combo.set(current_str)
            combo.pack(side="right")
            
            tk.Label(
                timeout_row,
                text="Timeout:",
                font=("Segoe UI", 9),
                bg=bg_normal,
                fg=self.theme_colors['fg_secondary']
            ).pack(side="right", padx=(0, 8))
            
            combo.bind("<<ComboboxSelected>>", lambda e: self._on_idle_time_change(combo.get()))

        if actions:
            for action in actions:
                a_type = action.get("type", "primary")
                if a_type == "toggle":
                    ToggleSwitch(
                        action_inner, 
                        initial_state=action.get("state", False),
                        command=lambda s: action["cmd"]() if action.get("cmd") else None,
                        bg=bg_normal,
                        width=58, height=32
                    ).pack(side="top", anchor="e")
                else:
                    btn_colors = self._get_btn_colors(a_type)
                    if action.get("bg_override"): btn_colors['bg'] = action["bg_override"]
                    if action.get("hover_override"): btn_colors['hover'] = action["hover_override"]
                        
                    ModernButton(
                        action_inner,
                        text=action["text"],
                        command=action["cmd"],
                        bg_color=btn_colors['bg'],
                        hover_color=btn_colors['hover'],
                        fg_color=action.get("fg_override", btn_colors['fg']),
                        width=180, height=35,
                        parent_bg=bg_normal
                    ).pack(side="top", pady=(5 if action != actions[0] else 0))
                    
    def _get_btn_colors(self, btn_type):
        if btn_type == "primary": 
            return {
                "bg": self.theme_colors.get('button_bg', "#00BCD4"), 
                "hover": self.theme_colors.get('button_hover', "#00ACC1"), 
                "fg": "auto"
            }
        elif btn_type == "secondary": 
            return {
                "bg": "#3a3a3a" if self.current_theme == "dark" else "#ecf0f1",
                "hover": "#555555" if self.current_theme == "dark" else "#bdc3c7",
                "fg": "white" if self.current_theme == "dark" else "#2c3e50"
            }
        elif btn_type == "danger": 
            return {
                "bg": "#e74c3c", 
                "hover": "#ec7063", 
                "fg": "auto"
            }
        return {"bg": self.theme_colors.get('button_bg', "#00BCD4"), "hover": self.theme_colors.get('button_hover', "#00ACC1"), "fg": "auto"}

    def _show_email_config_dialog(self):
        try:
            from gui.smtp_config_dialog import NotificationConfigDialog
            dlg = NotificationConfigDialog(self.root, self.fernet)
            self.root.wait_window(dlg)
            current_email = get_alert_email()
            if hasattr(self, 'email_status_label'):
                if current_email:
                    self.email_status_label.config(text=f"To: {current_email}", fg=self.theme_colors['fg_secondary'])
                else:
                    self.email_status_label.config(text="To: Not Configured", fg="#e74c3c")
        except Exception as e:
            show_error(self.root, "Error", f"Could not open configuration: {e}")

    def _handle_2fa_toggle(self):
        from core.database import load_security_value
        before = load_security_value("otp_secret") is not None
        if before: disable_otp(self)
        else: enable_otp(self)
        after = load_security_value("otp_secret") is not None
        if before != after and self.controller:
            self.controller.show_settings()

    def _on_idle_time_change(self, value_str):
        try:
            minutes = int(value_str.split()[0])
            set_idle_lock_minutes(minutes)
            if self.controller: self.controller.update_idle_timeout(minutes)
            show_toast(self.root, f"✅ Auto-lock set to {minutes} minutes", "success")
        except Exception as e:
            print(f"Error setting idle time: {e}")
