# gui/login_screen.py
"""
Modern Login Screen for Password_Vault
- Premium design with centered card
- Dark background + light card
- Subtle fade-in animation
- Show/hide password toggle
"""

import tkinter as tk
from tkinter import ttk, font
from gui.theme import get_theme, get_theme_colors
import os


class ModernLoginScreen:
    """
    Modern, premium login screen with centered card design
    """
    
    def __init__(self, root, on_success, on_cancel=None):
        self.root = root
        self.on_success = on_success
        self.on_cancel = on_cancel
        self.result = None
        self._showing = False
        
        # Load theme
        self.current_theme = get_theme()
        self.theme_colors = get_theme_colors(self.current_theme)
        
        # Load Logo Icon
        try:
            from core.app_context import get_resource_path
            asset_dir = get_resource_path("assets")
            self.icon_logo = tk.PhotoImage(file=os.path.join(asset_dir, "icon_vault.png"))
            # Resize if needed (64x64 is good for title)
        except Exception:
            self.icon_logo = None
        
        # Configure root window
        self.root.title("Password_Vault - Secure Login")
        self.root.state("zoomed")  # Full screen
        self.root.configure(bg=self.theme_colors['bg_secondary'])
        
        # Center window
        self._center_window()
        
        # Create UI
        self._create_ui()
        
        # Animate fade-in
        self._animate_fade_in()
        
        # Focus password field
        self.root.after(300, self._safe_focus)
        
        # Bind Enter key
        self.pw_entry.bind("<Return>", lambda e: self._handle_login())
        self.root.bind("<Escape>", lambda e: self._handle_cancel())

    def _safe_focus(self):
        """Safely focus the password entry"""
        try:
            if self.pw_entry.winfo_exists():
                self.pw_entry.focus_set()
        except Exception:
            pass
    
    def _center_window(self):
        """Center the window on screen"""
        self.root.update_idletasks()
        width = self.root.winfo_width()
        height = self.root.winfo_height()
        x = (self.root.winfo_screenwidth() // 2) - (width // 2)
        y = (self.root.winfo_screenheight() // 2) - (height // 2)
        self.root.geometry(f"{width}x{height}+{x}+{y}")
    
    def _create_ui(self):
        """Create the modern login UI"""
        # Main container (centered)
        main_frame = tk.Frame(self.root, bg=self.theme_colors['bg_secondary'])
        main_frame.pack(fill="both", expand=True)
        
        # Card container (centered)
        self.card = tk.Frame(
            main_frame,
            bg=self.theme_colors['bg_card'],
            relief="flat",
            bd=1,
            highlightbackground=self.theme_colors['border'],
            highlightthickness=1
        )
        self.card.place(relx=0.5, rely=0.5, anchor="center")
        
        # Card content frame
        content = tk.Frame(self.card, bg=self.theme_colors['bg_card'], padx=48, pady=40)
        content.pack()
        
        # App Logo/Name
        title_font = font.Font(family="Segoe UI", size=32, weight="bold")
        
        if self.icon_logo:
            title_label = tk.Label(
                content,
                text=" Password_Vault",
                image=self.icon_logo,
                compound="left",
                font=title_font,
                bg=self.theme_colors['bg_card'],
                fg=self.theme_colors['fg']
            )
        else:
             title_label = tk.Label(
                content,
                text="🔐 Password_Vault",
                font=title_font,
                bg=self.theme_colors['bg_card'],
                fg=self.theme_colors['fg']
            )
        title_label.pack(pady=(0, 8))
        
        # Subtitle
        subtitle_font = font.Font(family="Segoe UI", size=11)
        subtitle_label = tk.Label(
            content,
            text="Secure Password Manager",
            font=subtitle_font,
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg_secondary']
        )
        subtitle_label.pack(pady=(0, 32))
        
        # Password field container
        pw_container = tk.Frame(content, bg=self.theme_colors['bg_card'])
        pw_container.pack(fill="x", pady=(0, 12))
        
        # Password label
        label_font = font.Font(family="Segoe UI", size=10, weight="normal")
        pw_label = tk.Label(
            pw_container,
            text="Master Password",
            font=label_font,
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg'],
            anchor="w"
        )
        pw_label.pack(fill="x", pady=(0, 6))
        
        # Password entry frame (with border)
        entry_frame = tk.Frame(
            pw_container,
            bg=self.theme_colors['entry_bg'], # Match background to avoid gaps
            relief="flat",
            bd=0,
            highlightbackground="#000000",
            highlightthickness=1
        )
        entry_frame.pack(fill="x")
        
        # Password entry
        self.pw_var = tk.StringVar()
        entry_style = {
            "font": font.Font(family="Segoe UI", size=11),
            "bg": self.theme_colors['entry_bg'],
            "fg": self.theme_colors['entry_fg'],
            "relief": "flat",
            "bd": 0,
            "insertbackground": self.theme_colors['button_bg'],
            "highlightthickness": 0
        }
        self.pw_entry = tk.Entry(
            entry_frame,
            textvariable=self.pw_var,
            show="●",
            width=32,
            **entry_style
        )
        self.pw_entry.pack(side="left", fill="both", expand=True, padx=12, pady=12)
        
        # Focus effects - Keep border black
        def on_focus_in(e):
            # entry_frame.config(highlightbackground="#000000")
            pass
        
        def on_focus_out(e):
            # entry_frame.config(highlightbackground="#000000")
            pass
        
        self.pw_entry.bind("<FocusIn>", on_focus_in)
        self.pw_entry.bind("<FocusOut>", on_focus_out)
        
        # Show/Hide button
        hover_bg = self.theme_colors['bg_secondary']
        self.toggle_btn = tk.Button(
            entry_frame,
            text="👁",
            font=font.Font(family="Segoe UI", size=14),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg'],
            relief="flat",
            bd=0,
            activebackground=hover_bg,
            activeforeground=self.theme_colors['fg'],
            cursor="hand2",
            command=self._toggle_password,
            padx=12,
            pady=12
        )
        self.toggle_btn.pack(side="right")
        
        # Hover effect for toggle button
        self.toggle_btn.bind("<Enter>", lambda e: self.toggle_btn.config(bg=hover_bg))
        self.toggle_btn.bind("<Leave>", lambda e: self.toggle_btn.config(bg=self.theme_colors['bg_secondary']))
        
        # Idle lock message
        idle_font = font.Font(family="Segoe UI", size=9)
        idle_label = tk.Label(
            content,
            text="Vault auto-locks after idle",
            font=idle_font,
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg_secondary']
        )
        idle_label.pack(pady=(8, 0))
        
        # Login button
        button_frame = tk.Frame(content, bg=self.theme_colors['bg_card'])
        button_frame.pack(fill="x", pady=(24, 0))
        
        self.login_btn = tk.Button(
            button_frame,
            text="Unlock Vault",
            font=font.Font(family="Segoe UI", size=11, weight="bold"),
            bg=self.theme_colors['button_bg'],
            fg=self.theme_colors['button_fg'],
            relief="flat",
            bd=0,
            activebackground=self.theme_colors['button_hover'],
            activeforeground=self.theme_colors['button_fg'],
            cursor="hand2",
            command=self._handle_login,
            padx=24,
            pady=12
        )
        self.login_btn.pack(fill="x")
        
        # Hover effect for login button
        self.login_btn.bind("<Enter>", lambda e: self.login_btn.config(bg=self.theme_colors['button_hover']))
        self.login_btn.bind("<Leave>", lambda e: self.login_btn.config(bg=self.theme_colors['button_bg']))
        
        # Initially set card opacity to 0 for animation (if supported)
        try:
            self.card.attributes("-alpha", 0.0)
            self._alpha_supported = True
        except:
            self._alpha_supported = False
    
    def _toggle_password(self):
        """Toggle password visibility"""
        if self._showing:
            self.pw_entry.config(show="●")
            self.toggle_btn.config(text="👁")
        else:
            self.pw_entry.config(show="")
            self.toggle_btn.config(text="🙈")
        self._showing = not self._showing
    
    def _animate_fade_in(self):
        """Animate card fade-in effect"""
        if self._alpha_supported:
            def fade_step(alpha):
                if alpha < 1.0:
                    try:
                        self.card.attributes("-alpha", alpha)
                        self.root.after(10, lambda: fade_step(min(alpha + 0.05, 1.0)))
                    except:
                        # If alpha fails during animation, just set to full opacity
                        try:
                            self.card.attributes("-alpha", 1.0)
                        except:
                            pass
                else:
                    try:
                        self.card.attributes("-alpha", 1.0)
                    except:
                        pass
            
            fade_step(0.0)
        else:
            # Alpha not supported - card appears immediately (still looks good)
            pass
    
    def _handle_login(self):
        """Handle login attempt"""
        password = self.pw_var.get()
        if password:
            self.result = password
            self.on_success(password)
    
    def _handle_cancel(self):
        """Handle cancel/escape"""
        if self.on_cancel:
            self.on_cancel()
        else:
            self.root.quit()
