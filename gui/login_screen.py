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
import ctypes
from gui.components.buttons import GradientButton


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
        # Main background canvas (for gradient)
        self.canvas = tk.Canvas(self.root, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        
        # Bind resize to update gradient
        self.canvas.bind("<Configure>", self._update_gradient)
        
        # Card container (Placed on Canvas window)
        self.card = tk.Frame(
            self.canvas,
            bg=self.theme_colors['bg_card'],
            relief="flat",
            bd=1,
            highlightbackground=self.theme_colors['border'],
            highlightthickness=1
        )
        # Using place relative to canvas wrapper isn't enough if canvas is the root geometry
        # But we can use place on the canvas widget itself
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
        # Focus effects - Cyan Glow
        def on_focus_in(e):
            # Cyan highlight
            entry_frame.config(highlightbackground=self.theme_colors['button_bg'], highlightthickness=1)
            
        def on_focus_out(e):
            # Reset to black border
            entry_frame.config(highlightbackground="#000000", highlightthickness=1)
        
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
        
        # OTP Placeholder (Reserved Space)
        self.otp_frame = tk.Frame(content, bg=self.theme_colors['bg_card'])
        self.otp_frame.pack(fill="x", pady=(0, 0)) # Hidden by default
        
        # Status / Error Message Area
        self.status_label = tk.Label(
            content,
            text="",
            font=("Segoe UI", 9),
            bg=self.theme_colors['bg_card'],
            fg="#e74c3c", # Red for errors
            wraplength=300
        )
        self.status_label.pack(pady=(4, 0))

        # Caps Lock Warning (Hidden by default)
        self.caps_warning = tk.Label(
            content,
            text="⚠️ CAPS LOCK IS ON",
            font=("Segoe UI", 8, "bold"),
            bg=self.theme_colors['bg_card'],
            fg="#f39c12" # Warning Orange
        )
        # self.caps_warning.pack() # Packed dynamically
        
        # Bind Caps Lock Check
        self.pw_entry.bind("<KeyPress>", self._check_caps_lock)
        self.pw_entry.bind("<KeyRelease>", self._check_caps_lock)
        self.pw_entry.bind("<FocusIn>", self._check_caps_lock)


        
        # Login button
        button_frame = tk.Frame(content, bg=self.theme_colors['bg_card'])
        button_frame.pack(fill="x", pady=(24, 0))
        
        self.login_btn = GradientButton(
            button_frame,
            text="Unlock Vault",
            command=self._handle_login,
            width=300,
            height=45,
            color_start="#00E5FF", # Cyan
            color_end="#2979FF"    # Blue
        )
        self.login_btn.pack()
        
        # Footer Info
        footer_text = "Press Enter ↵ to unlock\nVault auto-locks after idle"
        idle_font = font.Font(family="Segoe UI", size=8)
        self.info_label = tk.Label(
            content,
            text=footer_text,
            font=idle_font,
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg_secondary'],
            justify="center"
        )
        self.info_label.pack(pady=(16, 0))
        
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
            self.on_success(password)
            
    def _check_caps_lock(self, event=None):
        """Check if Caps Lock is active and show/hide warning"""
        try:
            # multiple ways to check, but GetKeyState is reliable on Windows
            hllDll = ctypes.WinDLL("User32.dll")
            VK_CAPITAL = 0x14
            is_on = hllDll.GetKeyState(VK_CAPITAL) & 1
            
            if is_on:
                self.caps_warning.pack(before=self.status_label, pady=(0, 4))
            else:
                self.caps_warning.pack_forget()
        except:
            pass

    def _update_gradient(self, event=None):
        """Draw a subtle vertical gradient background"""
        if not self.canvas:
            return
            
        width = self.canvas.winfo_width()
        height = self.canvas.winfo_height()
        
        # If too small, skip
        if width < 10 or height < 10:
            return
            
        # Clean existing
        self.canvas.delete("gradient")
        
        # Colors
        color_top = self.theme_colors.get('bg_gradient_top', "#1a252f") # Fallback dark blue/grey
        color_bottom = self.theme_colors['bg_secondary'] # Standard dark background
        
        # Interpolate
        r1, g1, b1 = self.root.winfo_rgb(color_top)
        r2, g2, b2 = self.root.winfo_rgb(color_bottom)
        
        # Normalize to 0-255
        r1, g1, b1 = r1//256, g1//256, b1//256
        r2, g2, b2 = r2//256, g2//256, b2//256
        
        steps = 100 # Smooth enough
        for i in range(steps):
             r = int(r1 + (r2 - r1) * i / steps)
             g = int(g1 + (g2 - g1) * i / steps)
             b = int(b1 + (b2 - b1) * i / steps)
             color = f"#{r:02x}{g:02x}{b:02x}"
             
             y0 = int(i * height / steps)
             y1 = int((i + 1) * height / steps)
             
             self.canvas.create_rectangle(
                 0, y0, width, y1 + 1, # +1 to avoid gaps
                 fill=color, outline=color, tags="gradient"
             )
        
        # Raise card to top
        self.card.lift()

    def _handle_cancel(self):
        """Handle cancel/escape"""
        if self.on_cancel:
            self.on_cancel()
        else:
            self.root.quit()
