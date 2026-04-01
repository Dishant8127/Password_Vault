# """
# Modern Login Screen for Password_Vault
# - Premium design with centered card
# - Dark background + light card
# - Subtle fade-in animation
# - Show/hide password toggle
# """

# import tkinter as tk
# from tkinter import ttk, font
# from gui.theme import get_theme, get_theme_colors, apply_title_bar_theme
# import os
# import ctypes
# from PIL import Image, ImageTk
# from gui.components.buttons import ModernButton


# class ModernLoginScreen:
#     """
#     Modern, premium login screen with centered card design
#     """
    
#     def __init__(self, root, on_success, on_cancel=None):
#         self.root = root
#         self.on_success = on_success
#         self.on_cancel = on_cancel
#         self.result = None
#         self._showing = False
        
#         self.current_theme = get_theme()
#         self.theme_colors = get_theme_colors(self.current_theme)
        
#         apply_title_bar_theme(self.root, is_dark=(self.current_theme == "dark"))
        
#         try:
#             from core.app_context import get_resource_path
#             asset_dir = get_resource_path("assets")
#             logo_path = os.path.join(asset_dir, "icon.png")
#             img = Image.open(logo_path)
#             img = img.resize((180, 180), Image.Resampling.LANCZOS)
#             self.icon_logo = ImageTk.PhotoImage(img)
#         except Exception:
#             self.icon_logo = None
        
#         self.root.title("Password_Vault")
#         self.root.state("zoomed")
#         self.root.configure(bg=self.theme_colors['bg_secondary'])
        
#         self._center_window()
        
#         self._create_ui()
        
#         self._animate_fade_in()
        
#         self.root.after(300, self._safe_focus)
        
#         self.pw_entry.bind("<Return>", lambda e: self._handle_login())
#         self.root.bind("<Escape>", lambda e: self._handle_cancel())

#     def _safe_focus(self):
#         """Safely focus the password entry"""
#         try:
#             if self.pw_entry.winfo_exists():
#                 self.pw_entry.focus_set()
#         except Exception:
#             pass
    
#     def _center_window(self):
#         """Center the window on screen"""
#         self.root.update_idletasks()
#         width = self.root.winfo_width()
#         height = self.root.winfo_height()
#         x = (self.root.winfo_screenwidth() // 2) - (width // 2)
#         y = (self.root.winfo_screenheight() // 2) - (height // 2)
#         self.root.geometry(f"{width}x{height}+{x}+{y}")
    
#     def _create_ui(self):
#         """Create the modern login UI"""
#         self.canvas = tk.Canvas(self.root, highlightthickness=0, bg=self.theme_colors.get('bg_secondary', '#121212'))
#         self.canvas.pack(fill="both", expand=True)
        
#         self.canvas.bind("<Configure>", self._update_gradient)
        
#         card_border = "#333333" if self.theme_colors.get('bg') == "#121212" else "#cccccc"
#         self.card = tk.Frame(
#             self.canvas,
#             bg=self.theme_colors['bg_card'],
#             relief="flat",
#             bd=1,
#             highlightbackground=card_border,
#             highlightthickness=2
#         )
#         self.card.place(relx=0.5, rely=0.5, anchor="center")
        
#         content = tk.Frame(self.card, bg=self.theme_colors['bg_card'], padx=60, pady=48)
#         content.pack()
        
#         title_font = font.Font(family="Segoe UI", size=42, weight="bold")
        
#         if self.icon_logo:
#             title_label = tk.Label(
#                 content,
#                 text="Password Vault",
#                 image=self.icon_logo,
#                 compound="top",
#                 font=title_font,
#                 bg=self.theme_colors['bg_card'],
#                 fg=self.theme_colors['fg'],
#                 pady=10
#             )
#         else:
#              title_label = tk.Label(
#                 content,
#                 text="🔐 Password Vault",
#                 font=title_font,
#                 bg=self.theme_colors['bg_card'],
#                 fg=self.theme_colors['fg']
#             )
#         title_label.pack(pady=(20, 8))
        
#         subtitle_font = font.Font(family="Segoe UI", size=11)
#         subtitle_label = tk.Label(
#             content,
#             text="Secure Password Manager",
#             font=subtitle_font,
#             bg=self.theme_colors['bg_card'],
#             fg=self.theme_colors['fg_secondary']
#         )
#         subtitle_label.pack(pady=(0, 32))
        
#         pw_container = tk.Frame(content, bg=self.theme_colors['bg_card'])
#         pw_container.pack(fill="x", pady=(0, 12))
        
#         label_font = font.Font(family="Segoe UI", size=12, weight="bold")
#         pw_label = tk.Label(
#             pw_container,
#             text="Master Password",
#             font=label_font,
#             bg=self.theme_colors['bg_card'],
#             fg=self.theme_colors['fg'],
#             anchor="w"
#         )
#         pw_label.pack(fill="x", pady=(0, 6))
        
#         self.entry_frame = tk.Frame(
#             pw_container,
#             bg=self.theme_colors['entry_bg'],
#             relief="flat",
#             bd=0,
#             highlightbackground="#333333",
#             highlightthickness=1
#         )
#         self.entry_frame.pack(fill="x")
        
#         self.pw_var = tk.StringVar()
#         entry_style = {
#             "font": font.Font(family="Segoe UI", size=11),
#             "bg": self.theme_colors['entry_bg'],
#             "fg": self.theme_colors['entry_fg'],
#             "relief": "flat",
#             "bd": 0,
#             "insertbackground": self.theme_colors['entry_fg'],
#             "highlightthickness": 0
#         }
#         self.pw_entry = tk.Entry(
#             self.entry_frame,
#             textvariable=self.pw_var,
#             show="●",
#             width=32,
#             **entry_style
#         )
#         self.pw_entry.pack(side="left", fill="both", expand=True, padx=12, pady=12)
        
#         def on_focus_in(e):
#             self.entry_frame.config(highlightbackground="#00BCD4", highlightthickness=2)
#             self._check_caps_lock()
            
#         def on_focus_out(e):
#             self.entry_frame.config(highlightbackground="#333333" if self.theme_colors.get('bg') == "#121212" else "#cccccc", highlightthickness=1)
#             self._check_caps_lock()
        
#         self.pw_entry.bind("<FocusIn>", on_focus_in)
#         self.pw_entry.bind("<FocusOut>", on_focus_out)
        
#         hover_bg = self.theme_colors['bg_secondary']
#         self.toggle_btn = tk.Button(
#             self.entry_frame,
#             text="👁",
#             font=font.Font(family="Segoe UI", size=14),
#             bg=self.theme_colors['bg_secondary'],
#             fg=self.theme_colors['fg'],
#             relief="flat",
#             bd=0,
#             activebackground=hover_bg,
#             activeforeground=self.theme_colors['fg'],
#             cursor="hand2",
#             command=self._toggle_password,
#             padx=12,
#             pady=12
#         )
#         self.toggle_btn.pack(side="right")
        
#         self.toggle_btn.bind("<Enter>", lambda e: self.toggle_btn.config(bg=hover_bg))
#         self.toggle_btn.bind("<Leave>", lambda e: self.toggle_btn.config(bg=self.theme_colors['bg_secondary']))
        
#         self.otp_frame = tk.Frame(content, bg=self.theme_colors['bg_card'])
#         self.otp_frame.pack(fill="x", pady=(0, 0))
        
#         self.status_label = tk.Label(
#             content,
#             text="",
#             font=("Segoe UI", 9),
#             bg=self.theme_colors['bg_card'],
#             fg="#e74c3c",
#             wraplength=300
#         )
#         self.status_label.pack(pady=(4, 0))
#         self.caps_warning = tk.Label(
#             content,
#             text="⚠️ CAPS LOCK IS ON",
#             font=("Segoe UI", 8, "bold"),
#             bg=self.theme_colors['bg_card'],
#             fg="#f39c12"
#         )
#         self.pw_entry.bind("<KeyPress>", self._check_caps_lock)
#         self.pw_entry.bind("<KeyRelease>", self._check_caps_lock)
#         self.pw_entry.bind("<FocusIn>", self._check_caps_lock)


        
#         button_frame = tk.Frame(content, bg=self.theme_colors['bg_card'])
#         button_frame.pack(fill="x", pady=(24, 0))
        
#         self.login_btn = ModernButton(
#             button_frame,
#             text="Unlock Vault",
#             command=self._handle_login,
#             width=360,
#             height=48,
#             bg_color=self.theme_colors['button_bg'],
#             hover_color=self.theme_colors['button_hover'],
#             parent_bg=self.theme_colors['bg_card'],
#             shape="rect"
#         )
#         self.login_btn.pack()
        
#         recovery_lbl = tk.Label(
#             content,
#             text="Forgot password? Use Recovery Code",
#             font=("Segoe UI", 9),
#             bg=self.theme_colors['bg_card'],
#             fg="#00BCD4",
#             cursor="hand2"
#         )
#         recovery_lbl.pack(pady=(12, 0))
#         recovery_lbl.bind("<Button-1>", lambda e: self._handle_recovery())
        
#         is_dark = self.theme_colors.get('bg') == "#121212"
#         badge_bg = "#1a3a2a" if is_dark else "#e8f5e9"
#         badge_fg = "#2ecc71" if is_dark else "#27ae60"
        
#         badge_frame = tk.Frame(content, bg=badge_bg, padx=12, pady=4)
#         badge_frame.pack(pady=(32, 0))
        
#         badge_lbl = tk.Label(
#             badge_frame,
#             text="🔒 256-bit AES Encrypted",
#             font=("Segoe UI", 9, "bold"),
#             bg=badge_bg,
#             fg=badge_fg
#         )
#         badge_lbl.pack()
        
#         self._add_corner_watermarks()
        
#         try:
#             self.card.attributes("-alpha", 0.0)
#             self._alpha_supported = True
#         except:
#             self._alpha_supported = False
            
#     def _add_corner_watermarks(self):
#         """Add version and last login info to canvas corners"""
#         self.version_lbl = tk.Label(self.root, text="v1.0.0", bg=self.theme_colors['bg_secondary'], fg=self.theme_colors['fg_secondary'], font=("Segoe UI", 8))
#         self.version_lbl.place(relx=0.99, rely=0.99, anchor="se")
#         try:
#             from core.prefs import get_last_login
#             last_login = get_last_login()
#             if last_login:
#                 self.last_login_lbl = tk.Label(self.root, text=f"Last login: {last_login}", bg=self.theme_colors['bg_secondary'], fg=self.theme_colors['fg_secondary'], font=("Segoe UI", 8))
#                 self.last_login_lbl.place(relx=0.01, rely=0.99, anchor="sw")
#         except:
#             pass
            
#     def _handle_recovery(self):
#         from gui.modern_dialogs import show_info
#         show_info(self.root, "Recovery Instructions", "To use a Recovery Code, please close the application and place your backup `.vault` or `.pdf` securely, then relaunch.", ok_label="Understood")
        
#     def shake_error(self):
#         """Shake the entire card on error and highlight entry red"""
#         self.entry_frame.config(highlightbackground="#e74c3c", highlightthickness=1)
#         original_x = 0.5
#         offsets = [0.01, -0.01, 0.008, -0.008, 0.005, -0.005, 0.002, -0.002, 0]
#         def do_shake(idx=0):
#             if idx < len(offsets):
#                 self.card.place(relx=original_x + offsets[idx], rely=0.5, anchor="center")
#                 self.root.after(30, lambda: do_shake(idx+1))
#         do_shake()
    
#     def _toggle_password(self):
#         """Toggle password visibility"""
#         if self._showing:
#             self.pw_entry.config(show="●")
#             self.toggle_btn.config(text="👁")
#         else:
#             self.pw_entry.config(show="")
#             self.toggle_btn.config(text="🙈")
#         self._showing = not self._showing
    
#     def _animate_fade_in(self):
#         """Animate card fade-in effect"""
#         if self._alpha_supported:
#             def fade_step(alpha):
#                 if alpha < 1.0:
#                     try:
#                         self.card.attributes("-alpha", alpha)
#                         self.root.after(10, lambda: fade_step(min(alpha + 0.05, 1.0)))
#                     except:
#                         try:
#                             self.card.attributes("-alpha", 1.0)
#                         except:
#                             pass
#                 else:
#                     try:
#                         self.card.attributes("-alpha", 1.0)
#                     except:
#                         pass
            
#             fade_step(0.0)
#         else:
#             pass
    
#     def _handle_login(self):
#         """Handle login attempt"""
#         password = self.pw_var.get()
#         if password:
#             self.on_success(password)
            
#     def _check_caps_lock(self, event=None):
#         """Check if Caps Lock is active and show/hide warning"""
#         try:
#             hllDll = ctypes.WinDLL("User32.dll")
#             VK_CAPITAL = 0x14
#             is_on = hllDll.GetKeyState(VK_CAPITAL) & 1
            
#             if is_on:
#                 self.caps_warning.pack(before=self.status_label, pady=(0, 4))
#             else:
#                 self.caps_warning.pack_forget()
#         except:
#             pass

#     def _update_gradient(self, event=None):
#         """Draw a subtle vertical gradient background"""
#         if not self.canvas:
#             return
            
#         width = self.canvas.winfo_width()
#         height = self.canvas.winfo_height()
        
#         if width < 10 or height < 10:
#             return
            
#         self.canvas.delete("gradient")
        
#         color_top = self.theme_colors.get('bg_gradient_top', "#1a252f")
#         color_bottom = self.theme_colors['bg_secondary']
        
#         r1, g1, b1 = self.root.winfo_rgb(color_top)
#         r2, g2, b2 = self.root.winfo_rgb(color_bottom)
        
#         r1, g1, b1 = r1//256, g1//256, b1//256
#         r2, g2, b2 = r2//256, g2//256, b2//256
        
#         steps = 20
#         for i in range(steps):
#              r = int(r1 + (r2 - r1) * i / steps)
#              g = int(g1 + (g2 - g1) * i / steps)
#              b = int(b1 + (b2 - b1) * i / steps)
#              color = f"#{r:02x}{g:02x}{b:02x}"
             
#              y0 = int(i * height / steps)
#              y1 = int((i + 1) * height / steps)
             
#              self.canvas.create_rectangle(
#                  0, y0, width, y1 + 1,
#                  fill=color, outline=color, tags="gradient"
#              )
             
#         try:
#             grid_color = "#1a2a3a" if self.current_theme == "dark" else "#e8eaed"
#             for x in range(0, width, 45):
#                 self.canvas.create_line(x, 0, x, height, fill=grid_color, tags="gradient")
#             for y in range(0, height, 45):
#                 self.canvas.create_line(0, y, width, y, fill=grid_color, tags="gradient")
#         except Exception:
#             pass
        
#         self.card.lift()

#     def _handle_cancel(self):
#         """Handle cancel/escape"""
#         if self.on_cancel:
#             self.on_cancel()
#         else:
#             self.root.quit()







"""
Modern Login Screen for Password_Vault
- Premium design with centered card
- Dark background + light card
- Subtle fade-in animation
- Show/hide password toggle
"""

import tkinter as tk
from tkinter import ttk, font
from gui.theme import get_theme, get_theme_colors, apply_title_bar_theme
import os
import ctypes
from PIL import Image, ImageTk
from gui.components.buttons import ModernButton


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
        
        self.current_theme = get_theme()
        self.theme_colors = get_theme_colors(self.current_theme)
        
        self.root.update()
        apply_title_bar_theme(self.root, is_dark=(self.current_theme == "dark"))
        
        try:
            from core.app_context import get_resource_path
            asset_dir = get_resource_path("assets")
            logo_path = os.path.join(asset_dir, "icon.png")
            img = Image.open(logo_path)
            img = img.resize((180, 180), Image.Resampling.LANCZOS)
            self.icon_logo = ImageTk.PhotoImage(img)
        except Exception:
            self.icon_logo = None
        
        self.root.title("Password_Vault")
        self.root.state("zoomed")
        self.root.configure(bg=self.theme_colors['bg_secondary'])
        
        self._center_window()
        self._create_ui()
        self._animate_fade_in()
        
        self.root.after(300, self._safe_focus)
        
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
        self.canvas = tk.Canvas(self.root, highlightthickness=0, bg=self.theme_colors.get('bg_secondary', '#121212'))
        self.canvas.pack(fill="both", expand=True)
        
        self.canvas.bind("<Configure>", self._update_gradient)
        
        card_border = "#333333" if self.theme_colors.get('bg') == "#121212" else "#cccccc"
        self.card = tk.Frame(
            self.canvas,
            bg=self.theme_colors['bg_card'],
            relief="flat",
            bd=1,
            highlightbackground=card_border,
            highlightthickness=2
        )
        self.card.place(relx=0.5, rely=0.5, anchor="center")
        
        content = tk.Frame(self.card, bg=self.theme_colors['bg_card'], padx=60, pady=48)
        content.pack()
        
        title_font = font.Font(family="Segoe UI", size=42, weight="bold")
        
        if self.icon_logo:
            title_label = tk.Label(
                content,
                text="Password Vault",
                image=self.icon_logo,
                compound="top",
                font=title_font,
                bg=self.theme_colors['bg_card'],
                fg=self.theme_colors['fg'],
                pady=10
            )
        else:
             title_label = tk.Label(
                content,
                text="🔐 Password Vault",
                font=title_font,
                bg=self.theme_colors['bg_card'],
                fg=self.theme_colors['fg']
            )
        title_label.pack(pady=(20, 8))
        
        subtitle_font = font.Font(family="Segoe UI", size=11)
        subtitle_label = tk.Label(
            content,
            text="Secure Password Manager",
            font=subtitle_font,
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg_secondary']
        )
        subtitle_label.pack(pady=(0, 32))
        
        pw_container = tk.Frame(content, bg=self.theme_colors['bg_card'])
        pw_container.pack(fill="x", pady=(0, 12))
        
        label_font = font.Font(family="Segoe UI", size=12, weight="bold")
        pw_label = tk.Label(
            pw_container,
            text="Master Password",
            font=label_font,
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg'],
            anchor="w"
        )
        pw_label.pack(fill="x", pady=(0, 6))
        
        self.entry_frame = tk.Frame(
            pw_container,
            bg=self.theme_colors['entry_bg'],
            relief="flat",
            bd=0,
            highlightbackground="#333333",
            highlightthickness=1
        )
        self.entry_frame.pack(fill="x")
        
        self.pw_var = tk.StringVar()
        entry_style = {
            "font": font.Font(family="Segoe UI", size=11),
            "bg": self.theme_colors['entry_bg'],
            "fg": self.theme_colors['entry_fg'],
            "relief": "flat",
            "bd": 0,
            "insertbackground": self.theme_colors['entry_fg'],
            "highlightthickness": 0
        }
        self.pw_entry = tk.Entry(
            self.entry_frame,
            textvariable=self.pw_var,
            show="●",
            width=32,
            **entry_style
        )
        self.pw_entry.pack(side="left", fill="both", expand=True, padx=12, pady=12)
        
        def on_focus_in(e):
            self.entry_frame.config(highlightbackground="#00BCD4", highlightthickness=2)
            self._check_caps_lock()
            
        def on_focus_out(e):
            self.entry_frame.config(
                highlightbackground="#333333" if self.theme_colors.get('bg') == "#121212" else "#cccccc",
                highlightthickness=1
            )
            self._check_caps_lock()
        
        self.pw_entry.bind("<FocusIn>", on_focus_in)
        self.pw_entry.bind("<FocusOut>", on_focus_out)
        
        hover_bg = self.theme_colors['bg_secondary']
        self.toggle_btn = tk.Button(
            self.entry_frame,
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
        
        self.toggle_btn.bind("<Enter>", lambda e: self.toggle_btn.config(bg=hover_bg))
        self.toggle_btn.bind("<Leave>", lambda e: self.toggle_btn.config(bg=self.theme_colors['bg_secondary']))
        
        self.otp_frame = tk.Frame(content, bg=self.theme_colors['bg_card'])
        self.otp_frame.pack(fill="x", pady=(0, 0))
        
        self.status_label = tk.Label(
            content,
            text="",
            font=("Segoe UI", 9),
            bg=self.theme_colors['bg_card'],
            fg="#e74c3c",
            wraplength=300
        )
        self.status_label.pack(pady=(4, 0))

        self.caps_warning = tk.Label(
            content,
            text="⚠️ CAPS LOCK IS ON",
            font=("Segoe UI", 8, "bold"),
            bg=self.theme_colors['bg_card'],
            fg="#f39c12"
        )
        self.pw_entry.bind("<KeyPress>", self._check_caps_lock)
        self.pw_entry.bind("<KeyRelease>", self._check_caps_lock)
        self.pw_entry.bind("<FocusIn>", self._check_caps_lock, add="+")

        button_frame = tk.Frame(content, bg=self.theme_colors['bg_card'])
        button_frame.pack(fill="x", pady=(24, 0))
        
        self.login_btn = ModernButton(
            button_frame,
            text="Unlock Vault",
            command=self._handle_login,
            width=360,
            height=48,
            bg_color=self.theme_colors['button_bg'],
            hover_color=self.theme_colors['button_hover'],
            parent_bg=self.theme_colors['bg_card'],
            shape="rect"
        )
        self.login_btn.pack()
        
        recovery_lbl = tk.Label(
            content,
            text="Forgot password? Use Recovery Code",
            font=("Segoe UI", 9),
            bg=self.theme_colors['bg_card'],
            fg="#00BCD4",
            cursor="hand2"
        )
        recovery_lbl.pack(pady=(12, 0))
        recovery_lbl.bind("<Button-1>", lambda e: self._handle_recovery())
        
        is_dark = self.theme_colors.get('bg') == "#121212"
        badge_bg = "#1a3a2a" if is_dark else "#e8f5e9"
        badge_fg = "#2ecc71" if is_dark else "#27ae60"
        
        badge_frame = tk.Frame(content, bg=badge_bg, padx=12, pady=4)
        badge_frame.pack(pady=(32, 0))
        
        badge_lbl = tk.Label(
            badge_frame,
            text="🔒 256-bit AES Encrypted",
            font=("Segoe UI", 9, "bold"),
            bg=badge_bg,
            fg=badge_fg
        )
        badge_lbl.pack()
        
        self._add_corner_watermarks()
        
        try:
            self.card.attributes("-alpha", 0.0)
            self._alpha_supported = True
        except:
            self._alpha_supported = False
            
    def _add_corner_watermarks(self):
        """Add version and last login info to canvas corners"""
        self.version_lbl = tk.Label(
            self.root, text="v1.0.0",
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg_secondary'],
            font=("Segoe UI", 8)
        )
        self.version_lbl.place(relx=0.99, rely=0.99, anchor="se")
        try:
            from core.prefs import get_last_login
            last_login = get_last_login()
            if last_login:
                self.last_login_lbl = tk.Label(
                    self.root,
                    text=f"Last login: {last_login}",
                    bg=self.theme_colors['bg_secondary'],
                    fg=self.theme_colors['fg_secondary'],
                    font=("Segoe UI", 8)
                )
                self.last_login_lbl.place(relx=0.01, rely=0.99, anchor="sw")
        except:
            pass
            
    def _handle_recovery(self):
        from gui.modern_dialogs import show_info
        show_info(
            self.root, "Recovery Instructions",
            "To use a Recovery Code, please close the application and place your backup `.vault` or `.pdf` securely, then relaunch.",
            ok_label="Understood"
        )
        
    def shake_error(self):
        """Shake the entire card on error and highlight entry red"""
        self.entry_frame.config(highlightbackground="#e74c3c", highlightthickness=1)
        original_x = 0.5
        offsets = [0.01, -0.01, 0.008, -0.008, 0.005, -0.005, 0.002, -0.002, 0]
        def do_shake(idx=0):
            if idx < len(offsets):
                self.card.place(relx=original_x + offsets[idx], rely=0.5, anchor="center")
                self.root.after(30, lambda: do_shake(idx+1))
        do_shake()
    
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
    
    def _handle_login(self):
        """Handle login attempt"""
        password = self.pw_var.get()
        if password:
            self.on_success(password)
            
    def _check_caps_lock(self, event=None):
        """Check if Caps Lock is active and show/hide warning"""
        try:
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
        
        if width < 10 or height < 10:
            return
            
        self.canvas.delete("gradient")
        
        color_top = self.theme_colors.get('bg_gradient_top', "#1a252f")
        color_bottom = self.theme_colors['bg_secondary']
        
        r1, g1, b1 = self.root.winfo_rgb(color_top)
        r2, g2, b2 = self.root.winfo_rgb(color_bottom)
        
        r1, g1, b1 = r1//256, g1//256, b1//256
        r2, g2, b2 = r2//256, g2//256, b2//256
        
        steps = 20
        for i in range(steps):
            r = int(r1 + (r2 - r1) * i / steps)
            g = int(g1 + (g2 - g1) * i / steps)
            b = int(b1 + (b2 - b1) * i / steps)
            color = f"#{r:02x}{g:02x}{b:02x}"
            y0 = int(i * height / steps)
            y1 = int((i + 1) * height / steps)
            self.canvas.create_rectangle(0, y0, width, y1 + 1,
                                          fill=color, outline=color, tags="gradient")
             
        try:
            grid_color = "#1a2a3a" if self.current_theme == "dark" else "#e8eaed"
            for x in range(0, width, 45):
                self.canvas.create_line(x, 0, x, height, fill=grid_color, tags="gradient")
            for y in range(0, height, 45):
                self.canvas.create_line(0, y, width, y, fill=grid_color, tags="gradient")
        except Exception:
            pass
        
        self.card.lift()

    def _handle_cancel(self):
        """Handle cancel/escape"""
        if self.on_cancel:
            self.on_cancel()
        else:
            self.root.quit()