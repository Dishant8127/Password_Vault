import tkinter as tk
from tkinter import ttk, font
import os
from PIL import Image, ImageTk

from gui.theme import get_theme, get_theme_colors
from gui.components.buttons import ModernButton
from gui.components.toggle import ToggleSwitch
from gui.auth_controller import change_master_password, open_decoy_settings

class SettingsScreen:
    """
    Settings Page with Card Layout.
    Consistent with Security Health page design.
    """
    def __init__(self, root, fernet, controller=None):
        self.root = root
        self.fernet = fernet
        self.controller = controller
        
        self.current_theme = get_theme()
        self.theme_colors = get_theme_colors(self.current_theme)
        
        # Configure root title
        toplevel = self.root.winfo_toplevel()
        toplevel.title("Password_Vault - Settings")
        
        self.root.configure(bg=self.theme_colors['bg_secondary'])
        
        self._setup_layout()
        
    def _setup_layout(self):
        # Main container
        main_frame = tk.Frame(self.root, bg=self.theme_colors['bg_secondary'])
        main_frame.pack(fill="both", expand=True, padx=40, pady=40)
        
        # Header
        header_frame = tk.Frame(main_frame, bg=self.theme_colors['bg_secondary'])
        header_frame.pack(fill="x", pady=(0, 30))
        
        title_font = font.Font(family="Segoe UI", size=32, weight="bold")
        tk.Label(
            header_frame,
            text="⚙️ Settings",
            font=title_font,
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg']
        ).pack(anchor="w")
        
        tk.Label(
            header_frame,
            text="Manage application preferences and security",
            font=("Segoe UI", 12),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg_secondary']
        ).pack(anchor="w", pady=(4, 0))
        
        # Settings Cards
        
        # 1. Appearance (Toggle)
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
        
        # 2. Security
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
        
        # 3. Decoy Vault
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
                        "type": "secondary"
                    }
                ]
            )
            
        # 4. Account (Logout)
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

    def _create_card(self, parent, title, icon, description, actions, danger=False):
        """Create a setting card"""
        # Define colors for hover effect
        bg_normal = self.theme_colors['bg_card']
        bg_hover = "#252525" if self.current_theme == 'dark' else "#ffffff" 
        # For dark mode, normal is #1e1e1e. Hover lighter #252525? Or standard hover tint.
        # Let's try explicit colors or slight manipulation.
        # Actually, let's just stick to a subtle shift if possible, or use a hardcoded safe color.
        if self.current_theme == 'dark':
             bg_hover = "#2a2a2a" # Slightly lighter than #1e1e1e
             border_normal = "#333333"
             border_hover = "#555555"
        else:
             bg_hover = "#f8f9fa" # Slightly darker/greyer than white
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
        card.pack(fill="x", pady=(0, 20))
        
        content = tk.Frame(card, bg=bg_normal, padx=24, pady=24)
        content.pack(fill="both", expand=True)

        # Helper to recursively update bg
        def update_bg(widget, color):
            try:
                # Include Canvas (for ToggleSwitch) in background updates
                if isinstance(widget, (tk.Label, tk.Frame, tk.Canvas)):
                     widget.config(bg=color)
                for child in widget.winfo_children():
                    # Exclude ModernButton, Progressbar, Separator. 
                    # ALLOW ToggleSwitch to update its bg to match parent (Transparency fix)
                    if not isinstance(child, (ModernButton, ttk.Separator, ttk.Progressbar)):
                         update_bg(child, color)
            except:
                pass

        # Hover Effect
        def on_enter(e):
             card.config(highlightbackground=border_hover, bg=bg_hover)
             update_bg(content, bg_hover) # Update children
             
        def on_leave(e):
             card.config(highlightbackground=border_normal, bg=bg_normal)
             update_bg(content, bg_normal)
             
        # Bind to card and content to ensure capture
        card.bind("<Enter>", on_enter)
        card.bind("<Leave>", on_leave)
        content.bind("<Enter>", on_enter)
        content.bind("<Leave>", on_leave)
        
        # Header Row
        header_row = tk.Frame(content, bg=bg_normal)
        header_row.pack(fill="x", pady=(0, 10))
        
        # Icon
        tk.Label(
            header_row,
            text=icon,
            font=("Segoe UI Emoji", 24),
            bg=bg_normal,
            fg=self.theme_colors['fg']
        ).pack(side="left", padx=(0, 15))
        
        # Title
        tk.Label(
            header_row,
            text=title,
            font=("Segoe UI", 16, "bold"),
            bg=bg_normal,
            fg=self.theme_colors['fg']
        ).pack(side="left")
        
        # Description
        tk.Label(
            content,
            text=description,
            font=("Segoe UI", 11),
            bg=bg_normal,
            fg=self.theme_colors['fg_secondary'],
            justify="left"
        ).pack(anchor="w", pady=(0, 15))
        
        # Actions
        if actions:
            action_frame = tk.Frame(content, bg=bg_normal)
            action_frame.pack(anchor="e") # Right aligned actions
            
            for action in actions:
                a_type = action.get("type", "primary")
                
                if a_type == "toggle":
                    # Label (Off)
                    tk.Label(
                        action_frame, 
                        text=action.get("text_off", ""),
                        font=("Segoe UI", 10),
                        bg=bg_normal,
                        fg=self.theme_colors['fg_secondary']
                    ).pack(side="left", padx=(0, 15))
                    
                    # Toggle
                    t = ToggleSwitch(
                        action_frame, 
                        initial_state=action.get("state", False),
                        command=lambda s: action["cmd"]() if action.get("cmd") else None,
                        bg=bg_normal, # Transparent-ish
                        width=58, 
                        height=32
                    )
                    t.pack(side="left")
                    
                    # Label (On)
                    tk.Label(
                        action_frame, 
                        text=action.get("text_on", ""),
                        font=("Segoe UI", 10),
                        bg=bg_normal,
                        fg=self.theme_colors['fg_secondary']
                    ).pack(side="left", padx=(15, 0))
                    
                else:
                    # Modern Button
                    # Determine colors
                    btn_colors = self._get_btn_colors(a_type)
                    if action.get("bg_override"):
                        btn_colors['bg'] = action["bg_override"]
                    if action.get("hover_override"):
                        btn_colors['hover'] = action["hover_override"]
                        
                    ModernButton(
                        action_frame,
                        text=action["text"],
                        command=action["cmd"],
                        bg_color=btn_colors['bg'],
                        hover_color=btn_colors['hover'],
                        fg_color=btn_colors['fg'],
                        width=220, # Fixed wide width
                        height=45,
                        parent_bg=bg_normal
                    ).pack(side="right", padx=(10, 0))
                    
    def _get_btn_colors(self, btn_type):
        if btn_type == "primary":
            return {"bg": "#3498db", "hover": "#5dade2", "fg": "white"}
        elif btn_type == "secondary":
            return {"bg": "#ecf0f1", "hover": "#bdc3c7", "fg": "#2c3e50"}
        elif btn_type == "danger":
            return {"bg": "#e74c3c", "hover": "#ec7063", "fg": "white"}
        else:
            return {"bg": "#3498db", "hover": "#5dade2", "fg": "white"}
