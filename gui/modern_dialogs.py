# gui/modern_dialogs.py
"""
Modern Styled Dialogs for Password_Vault
- All dialogs with proper theme support
- Consistent modern design
- Dark mode compatible
"""

import tkinter as tk
from tkinter import ttk, font
from gui.theme import get_theme, get_theme_colors, apply_title_bar_theme
from core.utils import set_app_icon
from gui.components.entries import NativePlaceholderEntry


class ModernDialog(tk.Toplevel):
    """Base class for modern dialogs with theme support"""
    
    def __init__(self, parent, title="Dialog", width=400, height=200, step=None, step_color=None):
        if width < 300: width = 300 # Enforce min width
        super().__init__(parent)
        self.withdraw()  # Hide initially to prevent white flash
        
        # Apply App Icon
        set_app_icon(self)
        
        self.title(title)
        if parent.winfo_viewable():
            self.transient(parent)
        self.grab_set()
        # 🔒 Rule 5: Make dialogs resizable
        self.resizable(True, True) 
        
        # Load theme
        self.current_theme = get_theme()
        self.theme_colors = get_theme_colors(self.current_theme)
        
        # Configure window
        self.configure(bg=self.theme_colors['bg_secondary'])
        apply_title_bar_theme(self, self.current_theme == "dark")
        
        # Center window
        self._center_window(width, height)
        # 🔒 Rule 1: Always set minsize
        self.minsize(width, height)
        
        # Apply theme to ttk widgets
        self._apply_theme()
        
        # Main container
        self.container = tk.Frame(
            self,
            bg=self.theme_colors['bg_secondary'],
            padx=24,
            pady=24
        )
        self.container.pack(fill="both", expand=True)
        
        
        # Step Indicator (Optional) - Pinned to TOP
        if step:
            # Default to secondary color if no specific color provided
            fg_color = step_color if step_color else self.theme_colors['fg_secondary']
            
            step_lbl = tk.Label(
                self.container,
                text=step,
                font=font.Font(family="Segoe UI", size=9, weight="bold"),
                bg=self.theme_colors['bg_secondary'],
                fg=fg_color 
            )
            step_lbl.pack(anchor="w", pady=(0, 4))
            
        # Ensure window is on top and focused
        self.deiconify()  # Show window now that theme is applied
        
        # Animate Entrance (Scale & Fade)
        self.attributes("-alpha", 0.0)
        self._animate_open(width, height)
        
        self.lift()
        self.focus_force()

    def _animate_open(self, target_width, target_height):
        """Animate dialog opening (Scale 0.97 -> 1.0, Opacity 0 -> 1)"""
        try:
            self.attributes("-alpha", 0.0)
            start_scale = 0.97
            duration = 150 # ms
            steps = 10
            interval = duration // steps
            
            # Initial geometry (slightly smaller)
            center_x = self.winfo_x() + (target_width // 2)
            center_y = self.winfo_y() + (target_height // 2)
            
            def _anim_step(step):
                if step > steps:
                    self.geometry(f"{target_width}x{target_height}+{self.winfo_x()}+{self.winfo_y()}")
                    self.attributes("-alpha", 1.0)
                    return
                
                progress = step / steps
                # Ease out (quad)
                progress = 1 - (1 - progress) * (1 - progress)
                
                current_scale = start_scale + (1.0 - start_scale) * progress
                w = int(target_width * current_scale)
                h = int(target_height * current_scale)
                
                # Keep centered
                x = center_x - (w // 2)
                y = center_y - (h // 2)
                
                self.geometry(f"{w}x{h}+{x}+{y}")
                self.attributes("-alpha", progress)
                
                self.after(interval, lambda: _anim_step(step + 1))
            
            _anim_step(0)
        except Exception:
            # Fallback if animation fails
            self.geometry(f"{target_width}x{target_height}")
            self.attributes("-alpha", 1.0)
    
    def _center_window(self, width, height):
        """Center window on screen"""
        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = (sw - width) // 2
        y = (sh - height) // 2
        self.geometry(f"{width}x{height}+{x}+{y}")
    
    def _apply_theme(self):
        """Apply theme to ttk widgets"""
        # 🔴 BLOCKED: This resets global styles and breaks Main Window buttons!
        # The dialog uses standard tk widgets with explicit colors anyway.
        # style = ttk.Style()
        # style.theme_use('clam')
        
        # # Frame
        # style.configure(
        #     'TFrame',
        #     background=self.theme_colors['bg_secondary'],
        #     borderwidth=0
        # )
        
        # # Label
        # style.configure(
        #     'TLabel',
        #     background=self.theme_colors['bg_secondary'],
        #     foreground=self.theme_colors['fg']
        # )
        
        # # Entry
        # style.configure(
        #     'TEntry',
        #     fieldbackground=self.theme_colors['entry_bg'],
        #     foreground=self.theme_colors['entry_fg'],
        #     borderwidth=1,
        #     insertcolor=self.theme_colors['entry_fg']
        # )
        
        # # Button
        # style.configure(
        #     'TButton',
        #     background=self.theme_colors['button_bg'],
        #     foreground=self.theme_colors['button_fg'],
        #     borderwidth=0,
        #     focuscolor='none',
        #     padding=(12, 6)
        # )
        # style.map(
        #     'TButton',
        #     background=[('active', self.theme_colors['button_hover'])]
        # )
        
        # # Secondary button style
        # style.configure(
        #     'Secondary.TButton',
        #     background=self.theme_colors['bg_card'],
        #     foreground=self.theme_colors['fg'],
        #     borderwidth=1,
        #     highlightbackground=self.theme_colors['border'],
        #     highlightthickness=1
        # )
        # style.map(
        #     'Secondary.TButton',
        #     background=[('active', self.theme_colors['bg_secondary'])]
        # )
        pass


class ModernInputDialog(ModernDialog):
    """Modern input dialog with theme support"""
    
    def __init__(self, parent, title, prompt, password=False, width=450, height=180, step=None, ok_label="OK"):
        self.result = None
        self.password = password
        super().__init__(parent, title, width, height, step=step)
        
        # Title
        title_font = font.Font(family="Segoe UI", size=14, weight="bold")
        title_label = tk.Label(
            self.container,
            text=title,
            font=title_font,
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg']
        )
        title_label.pack(anchor="w", pady=(0, 12))
        
        # Prompt
        prompt_label = tk.Label(
            self.container,
            text=prompt,
            font=font.Font(family="Segoe UI", size=10),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg_secondary'],
            wraplength=400,
            justify="left"
        )
        prompt_label.pack(anchor="w", pady=(0, 16))
        
        # Input frame
        input_frame = ttk.Frame(self.container)
        input_frame.pack(fill="x", pady=(0, 20))
        
        self.input_var = tk.StringVar()
        
        # Show/Hide button for password
        if password:
            self._showing = False
            self.toggle_btn = tk.Button(
                input_frame,
                text="👁",
                font=font.Font(family="Segoe UI", size=10),
                bg=self.theme_colors['bg_card'],
                fg=self.theme_colors['fg'],
                relief="flat",
                bd=1,
                highlightbackground=self.theme_colors['border'],
                highlightthickness=1,
                activebackground=self.theme_colors['bg_secondary'],
                activeforeground=self.theme_colors['fg'],
                cursor="hand2",
                command=self._toggle_password,
                padx=12,
                pady=4
            )
            self.toggle_btn.pack(side="right", padx=(8, 0))

        self.input_entry = ttk.Entry(
            input_frame,
            textvariable=self.input_var,
            width=40,
            show="●" if password else ""
        )
        self.input_entry.pack(side="left", fill="x", expand=True)
        self.input_entry.focus_set()
        
        # Buttons
        btn_frame = tk.Frame(self.container, bg=self.theme_colors['bg_secondary'])
        btn_frame.pack(fill="x")
        
        ok_btn = tk.Button(
            btn_frame,
            text=ok_label,
            font=font.Font(family="Segoe UI", size=10, weight="bold"),
            bg=self.theme_colors['button_bg'],
            fg=self.theme_colors['button_fg'],
            relief="flat",
            bd=0,
            activebackground=self.theme_colors['button_hover'],
            activeforeground=self.theme_colors['button_fg'],
            cursor="hand2",
            command=self._ok,
            padx=24,
            pady=8
        )
        ok_btn.pack(side="right", padx=(8, 0))
        
        cancel_btn = tk.Button(
            btn_frame,
            text="Cancel",
            font=font.Font(family="Segoe UI", size=10),
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg'],
            relief="flat",
            bd=1,
            highlightbackground=self.theme_colors['border'],
            highlightthickness=1,
            activebackground=self.theme_colors['bg_secondary'],
            activeforeground=self.theme_colors['fg'],
            cursor="hand2",
            command=self._cancel,
            padx=24,
            pady=8
        )
        cancel_btn.pack(side="right")
        
        # Bind Enter key
        self.input_entry.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self._cancel())
    
    def _toggle_password(self):
        """Toggle password visibility"""
        if self._showing:
            self.input_entry.config(show="●")
            self.toggle_btn.config(text="👁")
        else:
            self.input_entry.config(show="")
            self.toggle_btn.config(text="🙈")
        self._showing = not self._showing
    
    def _ok(self):
        """OK button clicked"""
        self.result = self.input_var.get()
        self.destroy()
    
    def _cancel(self):
        """Cancel button clicked"""
        self.result = None
        self.destroy()


class ModernConfirmDialog(ModernDialog):
    """Modern confirmation dialog"""
    
    def __init__(self, parent, title, message, width=450, height=250, icon="⚠", icon_color="#f39c12", yes_label="Yes", no_label="No"):
        self.result = False
        super().__init__(parent, title, width, height)
        
        # Main content area (top part)
        content_frame = tk.Frame(self.container, bg=self.theme_colors['bg_secondary'])
        content_frame.pack(fill="both", expand=True, pady=(0, 16))
        
        # Icon
        icon_label = tk.Label(
            content_frame,
            text=icon,
            font=font.Font(family="Segoe UI", size=32),
            bg=self.theme_colors['bg_secondary'],
            fg=icon_color
        )
        icon_label.pack(pady=(0, 12))
        
        # Message - handle multi-line text better
        msg_label = tk.Label(
            content_frame,
            text=message,
            font=font.Font(family="Segoe UI", size=11),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg'],
            wraplength=width - 80,
            justify="center"
        )
        msg_label.pack(pady=(0, 0))
        
        # Buttons frame (bottom part - fixed at bottom)
        btn_frame = tk.Frame(self.container, bg=self.theme_colors['bg_secondary'])
        btn_frame.pack(fill="x", pady=(0, 0))
        
        yes_btn = tk.Button(
            btn_frame,
            text=yes_label,
            font=font.Font(family="Segoe UI", size=11, weight="bold"),
            bg=self.theme_colors['button_bg'],
            fg=self.theme_colors['button_fg'],
            relief="flat",
            bd=0,
            activebackground=self.theme_colors['button_hover'],
            activeforeground=self.theme_colors['button_fg'],
            cursor="hand2",
            command=self._yes,
            padx=32,
            pady=10,
            width=8
        )
        yes_btn.pack(side="right", padx=(12, 0))
        yes_btn.bind("<Enter>", lambda e: yes_btn.config(bg=self.theme_colors['button_hover']))
        yes_btn.bind("<Leave>", lambda e: yes_btn.config(bg=self.theme_colors['button_bg']))
        
        no_btn = tk.Button(
            btn_frame,
            text=no_label,
            font=font.Font(family="Segoe UI", size=11),
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg'],
            relief="flat",
            bd=1,
            highlightbackground=self.theme_colors['border'],
            highlightthickness=1,
            activebackground=self.theme_colors['bg_secondary'],
            activeforeground=self.theme_colors['fg'],
            cursor="hand2",
            command=self._no,
            padx=32,
            pady=10,
            width=8
        )
        no_btn.pack(side="right")
        no_btn.bind("<Leave>", lambda e: no_btn.config(bg=self.theme_colors['bg_card']))
        
        self.bind("<Return>", lambda e: self._yes())
        self.bind("<Escape>", lambda e: self._no())
        # Handle window close (X button) - treat as "No"
        self.protocol("WM_DELETE_WINDOW", self._no)
    
    def _yes(self):
        """Yes button clicked"""
        self.result = True
        self.destroy()
    
    def _no(self):
        """No button clicked"""
        self.result = False
        self.destroy()




class ModernInputDialog(ModernDialog):
    """
    Dialog for getting a string input.
    """
    """
    Dialog for getting a string input.
    """
    def __init__(self, parent, title, prompt, password=False, width=450, height=None, allow_empty=True, ok_label="OK", danger=False, warning=None, validation_match=None, placeholder=None, show_strength=False, confirm_password=False, step=None, step_color=None):
        # dynamic height based on prompt
        if height is None:
            lines = prompt.count('\n') + 1
            height = 360 + (lines * 25)
            
        if not allow_empty or validation_match:
            height += 40
            
        if show_strength:
            height += 80
            
        if confirm_password:
            height += 80
            
        if step:
            height += 20
            
        self.prompt_text = prompt
        self.is_password = password
        self.allow_empty = allow_empty
        self.ok_label = ok_label
        self.danger = danger
        self.validation_match = validation_match
        self.placeholder = placeholder
        self.show_strength = show_strength
        self.confirm_password = confirm_password
        self.result = None
        super().__init__(parent, title, width, height, step=step, step_color=step_color)
        
        
        # Danger Visuals (Red Border + Accent)
        if danger:
            title = f"🚨 {title}" # Add icon
            # Add red border using the container or a frame
            self.configure(bg="#e74c3c") # Set window bg to red for border effect
            self.container.pack_configure(padx=2, pady=2) # Shrink container to show window bg as border
            
            # Red Accent Line at top
            accent_line = tk.Frame(self.container, bg="#e74c3c", height=3)
            accent_line.pack(side="top", fill="x")
        
        # Title
        title_font = font.Font(family="Segoe UI", size=14, weight="bold")
        title_label = tk.Label(
            self.container,
            text=title,
            font=title_font,
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg']
        )
        title_label.pack(anchor="w", pady=(4, 8), padx=4)
        
        # Warning (Optional)
        if warning:
            warn_lbl = tk.Label(
                self.container,
                text=warning,
                font=font.Font(family="Segoe UI", size=9, weight="bold"),
                bg=self.theme_colors['bg_secondary'],
                fg="#f39c12", # Warning Orange
                wraplength=380,
                justify="left"
            )
            warn_lbl.pack(anchor="w", pady=(0, 8), padx=4)
        
        # Prompt
        prompt_label = tk.Label(
            self.container,
            text=prompt,
            font=font.Font(family="Segoe UI", size=10),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg_secondary'],
            wraplength=380,
            justify="left"
        )
        prompt_label.pack(anchor="w", pady=(0, 16), padx=4)
        
        # Input frame - Acts as the STYLED CONTAINER
        input_frame = tk.Frame(
            self.container, 
            bg=self.theme_colors['entry_bg'],
            highlightthickness=1,
            highlightbackground=self.theme_colors['border'],
            highlightcolor=self.theme_colors['button_bg'],
            bd=0
        )
        input_frame.pack(fill="x", pady=(0, 24), padx=4)
        
        # Error Label (Initially hidden)
        self.error_label = tk.Label(
            self.container,
            text="",
            font=font.Font(family="Segoe UI", size=9),
            bg=self.theme_colors['bg_secondary'],
            fg="#e74c3c", # Red error
        )
        
        # --- Password Strength (if enabled) ---
        if show_strength:
            str_frame = tk.Frame(self.container, bg=self.theme_colors['bg_secondary'])
            str_frame.pack(fill="x", pady=(0, 16), padx=4)
            
            # Label
            self.str_text = tk.Label(
                str_frame,
                text="Strength: None",
                font=font.Font(family="Segoe UI", size=9, weight="bold"),
                bg=self.theme_colors['bg_secondary'],
                fg=self.theme_colors['fg_secondary']
            )
            self.str_text.pack(side="left")
            
            # Canvas Meter
            self.str_bar = tk.Canvas(
                str_frame,
                height=6,
                bg=self.theme_colors['border'],
                highlightthickness=0,
                bd=0
            )
            self.str_bar.pack(side="left", fill="x", expand=True, padx=12)
            
            # Security Hint
            self.hint_lbl = tk.Label(
                self.container,
                text="Use at least 12 characters with symbols.",
                font=font.Font(family="Segoe UI", size=8, slant="italic"),
                bg=self.theme_colors['bg_secondary'],
                fg=self.theme_colors['fg_secondary']
            )
            self.hint_lbl.pack(anchor="w", pady=(0, 8), padx=4)
        
        self.input_var = tk.StringVar()
        if show_strength:
            self.input_var.trace_add("write", self._update_strength)
        entry_show = "*" if password else ""
        
        # Show/Hide Password Toggle - Create FIRST so it claims Right side
        if password:
            self.show_pwd = False
            self.toggle_btn = tk.Button(
                input_frame,
                text="👁",
                font=("Segoe UI", 12),
                bg=self.theme_colors['entry_bg'], # Match entry bg
                fg=self.theme_colors['button_bg'], # Accent color
                bd=0,
                relief="flat",
                activebackground=self.theme_colors['entry_bg'],
                activeforeground=self.theme_colors['fg'],
                cursor="hand2",
                command=self._toggle_password
            )
            self.toggle_btn.pack(side="right", padx=(0, 4))
        
        # Validation visual feedback
        if self.validation_match:
            self.status_icon = tk.Label(
                input_frame,
                text="",
                font=("Segoe UI", 12),
                bg=self.theme_colors['entry_bg'],
                fg="#e74c3c", # Start Red
                bd=0
            )
            self.status_icon.pack(side="right", padx=(0, 4))

        if self.placeholder:
             self.input_entry = NativePlaceholderEntry(
                input_frame,
                textvariable=self.input_var,
                placeholder=self.placeholder,
                color=self.theme_colors['fg_secondary'],
                font=font.Font(family="Segoe UI", size=11),
                bg=self.theme_colors['entry_bg'],
                fg=self.theme_colors['fg'],
                insertbackground=self.theme_colors['fg'],
                relief="flat",
                highlightthickness=0,
                show=entry_show
            )
        else:
            self.input_entry = tk.Entry(
                input_frame,
                textvariable=self.input_var,
                font=font.Font(family="Segoe UI", size=11),
                bg=self.theme_colors['entry_bg'],
                fg=self.theme_colors['fg'],
                insertbackground=self.theme_colors['fg'], # cursor color
                relief="flat",
                highlightthickness=0,
                show=entry_show
            )
        self.input_entry.pack(side="left", fill="x", expand=True, ipady=4)
        self.input_entry.focus_set()

        # Buttons - Packed at bottom to ensure visibility
        btn_frame = tk.Frame(self.container, bg=self.theme_colors['bg_secondary'])
        btn_frame.pack(side="bottom", fill="x", pady=(10, 20)) 
        
        # OK Button (Right)
        ok_bg = self.theme_colors['button_bg']
        ok_fg = self.theme_colors['button_fg']
        ok_hover = self.theme_colors['button_hover']
        
        if self.danger:
            ok_bg = "#e74c3c" # Red
            ok_fg = "#ffffff"
            ok_hover = "#c0392b"

        self.ok_btn = tk.Button(
            btn_frame,
            text=self.ok_label,
            font=font.Font(family="Segoe UI", size=10, weight="bold"),
            bg=ok_bg,
            fg=ok_fg,
            relief="flat",
            bd=0,
            activebackground=ok_hover,
            activeforeground=ok_fg,
            cursor="hand2",
            command=self._ok,
            padx=20,
            pady=6
        )
        self.ok_btn.pack(side="right", padx=0)
        
        # Initial Disable if validation required
        if self.validation_match:
             self.ok_btn.config(state="disabled", bg=self.theme_colors['bg_card'], fg=self.theme_colors['fg_secondary'])
             self.input_var.trace_add("write", self._validate_input)
        
        # Cancel Button (Left of OK)
        cancel_btn = tk.Button(
            btn_frame,
            text="Cancel",
            font=font.Font(family="Segoe UI", size=10),
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg'],
            relief="flat",
            bd=1,
            # Cleaner border that disappears on hover (soft gray)
            highlightbackground="#bdc3c7", 
            highlightthickness=1,
            activebackground="#e0e0e0", # Light gray hover
            activeforeground="#000000",
            cursor="hand2",
            command=self._cancel,
            padx=16,
            pady=6
        )
        cancel_btn.pack(side="right", padx=(0, 12))
        
        # Bind Enter key
        self.input_entry.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self._cancel())

        # Caps Lock Warning
        if password:
             self.caps_lbl = tk.Label(
                 self.container,
                 text="⚠️ Caps Lock is ON",
                 font=font.Font(family="Segoe UI", size=8, weight="bold"),
                 bg=self.theme_colors['bg_secondary'],
                 fg="#f39c12"  # Warning Orange
             )
             
             def check_caps(event):
                 # Check simple lock state (may vary by OS/driver but standard enough)
                 # 0x0002 is generic lock mask
                 if event.state & 0x0002:
                     self.caps_lbl.place(in_=input_frame, relx=1.0, rely=1.0, y=4, anchor="ne")
                 else:
                     self.caps_lbl.place_forget()
                     
             self.input_entry.bind("<KeyPress>", check_caps)
             self.input_entry.bind("<FocusIn>", lambda e: check_caps(e) or set_border(self.theme_colors['button_bg']))

        # Focus Highlighting
        def set_border(color):
            try:
                input_frame.config(highlightbackground=color)
            except:
                pass

        self.input_entry.bind("<FocusIn>", lambda e: set_border(self.theme_colors['button_bg']))
        self.input_entry.bind("<FocusOut>", lambda e: set_border(self.theme_colors['border']))

        # --- Confirm Password Field (if enabled) ---
        if confirm_password:
            # Confirm Prompt
            lbl = tk.Label(
                self.container,
                text="Confirm Password:",
                font=font.Font(family="Segoe UI", size=10),
                bg=self.theme_colors['bg_secondary'],
                fg=self.theme_colors['fg_secondary']
            )
            lbl.pack(anchor="w", pady=(0, 4), padx=4)

            # Confirm Input Frame
            conf_frame = tk.Frame(
                self.container, 
                bg=self.theme_colors['entry_bg'],
                highlightthickness=1,
                highlightbackground=self.theme_colors['border'],
                highlightcolor=self.theme_colors['button_bg'],
                bd=0
            )
            conf_frame.pack(fill="x", pady=(0, 8), padx=4)
            
            self.conf_var = tk.StringVar()
            self.conf_entry = tk.Entry(
                conf_frame,
                textvariable=self.conf_var,
                font=font.Font(family="Segoe UI", size=11),
                bg=self.theme_colors['entry_bg'],
                fg=self.theme_colors['fg'],
                insertbackground=self.theme_colors['fg'],
                relief="flat",
                highlightthickness=0,
                show="*"
            )
            self.conf_entry.pack(side="left", fill="x", expand=True, ipady=4)
            
            # Error Message for mismatch (Inline)
            self.conf_error_lbl = tk.Label(
                self.container,
                text="",
                font=font.Font(family="Segoe UI", size=9),
                bg=self.theme_colors['bg_secondary'],
                fg="#e74c3c"
            )
            self.conf_error_lbl.pack(anchor="w", pady=(0, 8), padx=4)

            # Trace for validation
            self.input_var.trace_add("write", self._validate_confirm)
            self.conf_var.trace_add("write", self._validate_confirm)
            
            # Start disabled
            self.ok_btn.config(state="disabled", bg=self.theme_colors['bg_card'], fg=self.theme_colors['fg_secondary'])

    def _validate_confirm(self, *args):
        """Ensure passwords match"""
        pwd = self.input_var.get()
        conf = self.conf_var.get()
        
        if not pwd or not conf:
            self.ok_btn.config(state="disabled", bg=self.theme_colors['bg_card'])
            self.conf_error_lbl.config(text="")
            return

        if pwd == conf:
            # Match!
            self.ok_btn.config(state="normal", bg="#27ae60", fg="#ffffff")
            self.conf_error_lbl.config(text="✅ Passwords match", fg="#27ae60")
        else:
            # Mismatch
            self.ok_btn.config(state="disabled", bg=self.theme_colors['bg_card'])
            self.conf_error_lbl.config(text="❌ Passwords do not match", fg="#e74c3c")
    
    def _validate_input(self, *args):
        """Validate input matches requirements"""
        val = self.input_var.get()
        # Handle NativePlaceholderEntry edge case
        if hasattr(self.input_entry, 'placeholder') and val == self.input_entry.placeholder:
            val = ""

        if val == self.validation_match:
             # Success
             bg_color = "#e74c3c" if self.danger else self.theme_colors['button_bg']
             self.ok_btn.config(state="normal", bg=bg_color, fg="#ffffff", cursor="hand2")
             self.status_icon.config(text="✅", fg="#27ae60")
             self.input_entry.config(fg=self.theme_colors['fg'])
        else:
             # Fail
             self.ok_btn.config(state="disabled", bg=self.theme_colors['bg_card'], fg=self.theme_colors['fg_secondary'], cursor="arrow")
             if val:
                self.status_icon.config(text="❌", fg="#e74c3c")
                # self.input_entry.config(fg="#e74c3c") # Red text while typing wrong? optional, might clash with placeholder logic
             else:
                self.status_icon.config(text="") # Clear if empty

    def _update_strength(self, *args):
        """Update strength bar when password changes"""
        pwd = self.input_var.get()
        if not pwd:
            self.str_text.config(text="Strength: None", fg=self.theme_colors['fg_secondary'])
            self.str_bar.delete("all")
            return
            
        from core.utils import password_strength_score
        score = password_strength_score(pwd)
        
        # Update text and color
        if score >= 80:
            strength_text = "Strong"
            color = "#27ae60"  # Green
        elif score >= 50:
            strength_text = "Medium"
            color = "#f39c12"  # Orange
        else:
            strength_text = "Weak"
            color = "#e74c3c"  # Red
            
        self.str_text.config(text=f"Strength: {strength_text}", fg=color)
        
        # Update Bar
        self.str_bar.delete("all")
        width = self.str_bar.winfo_width()
        if width < 10: width = 200 # Fallback
        
        fill_width = int((score / 100) * width)
        self.str_bar.create_rectangle(0, 0, fill_width, 6, fill=color, width=0)

    def _toggle_password(self):
        self.show_pwd = not self.show_pwd
        if self.show_pwd:
            self.input_entry.config(show="")
            self.toggle_btn.config(text="👁", fg=self.theme_colors['button_bg']) # Highlight when visible
        else:
            self.input_entry.config(show="*")
            self.toggle_btn.config(text="🙈", fg=self.theme_colors['fg_secondary'])

    def _ok(self):
        """OK button clicked"""
        value = self.input_var.get().strip()
        
        # Validation
        if not self.allow_empty and not value:
            self.error_label.config(text="Enter your password")
            if not self.error_label.winfo_viewable():
                self.error_label.pack(after=self.input_entry.master, anchor="w", padx=4, pady=(0, 16))
            return

        self.result = self.input_var.get() # Get raw value (with spaces if intended, though strip above suggests otherwise. I'll stick to strip for consistency or keep raw?)
        # Original used strip() for check but raw for result? No, current code line 500 does `value = .strip()`. line 502 `result = value`.
        # I'll use `value` (stripped) as result.
        self.result = value
        self.destroy()
    
    def _cancel(self):
        """Cancel button clicked"""
        self.result = None
        self.destroy()


class OTPFrame(tk.Frame):
    """Reusable 6-digit OTP input component"""
    def __init__(self, parent, on_complete=None, on_change=None, bg=None, fg=None, entry_bg=None, border_color=None, focus_color=None):
        super().__init__(parent, bg=bg)
        self.on_complete = on_complete
        self.on_change = on_change
        self.theme_bg = bg
        self.theme_fg = fg
        self.entry_bg = entry_bg
        self.border_color = border_color
        self.focus_color = focus_color
        
        self.digit_entries = []
        self.digit_vars = []
        
        self._setup_ui()
        
    def _setup_ui(self):
        for i in range(6):
            var = tk.StringVar()
            self.digit_vars.append(var)
            
            entry = tk.Entry(
                self,
                textvariable=var,
                font=font.Font(family="Segoe UI", size=20, weight="bold"),
                bg=self.entry_bg,
                fg=self.theme_fg,
                insertbackground=self.theme_fg,
                relief="flat",
                highlightthickness=2,
                highlightbackground=self.border_color,
                highlightcolor=self.focus_color,
                width=2,
                justify="center"
            )
            entry.pack(side="left", padx=4, ipady=8)
            self.digit_entries.append(entry)
            
            # Bind events
            entry.bind("<KeyRelease>", lambda e, idx=i: self._on_key(e, idx))
            entry.bind("<BackSpace>", lambda e, idx=i: self._on_backspace(e, idx))
            entry.bind("<FocusIn>", lambda e, ent=entry: ent.select_range(0, "end"))
            # Paste support (Custom event handling often better on parent or specific entry)
            entry.bind("<Control-v>", self._on_paste)
            
    def focus_first(self):
        if self.digit_entries:
            self.digit_entries[0].focus_set()

    def get_otp(self):
        """Return current 6-digit code or empty string if incomplete"""
        return "".join([v.get() for v in self.digit_vars])

    def clear(self):
        for var in self.digit_vars:
            var.set("")
        self.focus_first()
        if self.on_change:
            self.on_change()

    def _on_key(self, event, idx):
        """Handle key input - move to next box on digit entry"""
        char = event.char
        if char.isdigit():
            # Set value
            self.digit_vars[idx].set(char)
            # Move to next
            if idx < 5:
                self.digit_entries[idx + 1].focus_set()
                # Select the content so typing overwrites
                self.digit_entries[idx + 1].select_range(0, tk.END)
            else:
                # Last digit - check for auto-submit
                self._check_auto_submit()
            return "break" # Prevent double entry
            
        elif not char.isdigit() and char and ord(char) > 31: # Ignore control chars
            # Clear non-digit input
            return "break"
        
        if self.on_change:
            self.on_change()
    
    def _on_backspace(self, event, idx):
        """Move to previous box on backspace if current is empty or just deleted"""
        # If current box has text, just clearing it is enough (handled by default backspace?)
        # Actually better to clear and stay, OR verify logic.
        # Premium feel: Backspace always clears current. If empty, moves back.
        
        current_val = self.digit_vars[idx].get()
        if not current_val and idx > 0:
            self.digit_entries[idx - 1].focus_set()
            self.digit_entries[idx - 1].select_range(0, tk.END)
            # self.digit_vars[idx - 1].set("") # Optional: auto-clear previous?
            # Standard: Backspace moves focus, user presses again to delete.
            # OR: Backspace on empty moves back AND deletes.
            # Let's do: Move focus back.
            
        if self.on_change:
            self.on_change()
            
        if self.on_change:
            self.on_change()
        return None
    
    def _on_paste(self, event):
        """Handle paste - fill boxes from clipboard"""
        try:
            text = self.clipboard_get().strip()
            # If it's a recovery code (has dashes), trigger special callback if defined?
            # For now, just handle digits. logic for recovery code paste needs help from parent? 
            # We will handle standard 6 digits here.
            
            if text.isdigit() and len(text) == 6:
                for i, char in enumerate(text):
                    self.digit_vars[i].set(char)
                self.digit_entries[5].focus_set()
                self._check_auto_submit()
                
                if self.on_change:
                    self.on_change()
            return "break"
        except:
            pass
            
    def _check_auto_submit(self):
        """Auto-submit if all 6 digits entered"""
        otp = self.get_otp()
        if len(otp) == 6 and otp.isdigit():
            if self.on_complete:
                self.after(200, self.on_complete)



# Helper functions for easy replacement
def ask_otp(parent, title, prompt, ok_label="Verify", step=None, step_color=None):
    """Modern OTP dialog wrapper"""
    dlg = ModernOTPDialog(parent, title, prompt, ok_label=ok_label, step=step, step_color=step_color)
    parent.wait_window(dlg)
    return dlg.result

    
class ModernOTPDialog(ModernDialog):
    """Premium OTP input dialog with 6 separate digit boxes"""
    def __init__(self, parent, title="Authentication Required", prompt="Enter 6-digit OTP or Recovery Code:", ok_label="Verify & Continue", error_message=None, step=None, step_color=None):
        self.result = None
        self.ok_label = ok_label
        self.prompt_text = prompt
        self.initial_error = error_message
        super().__init__(parent, title, 420, 380, step=step, step_color=step_color)
        
        # Title
        title_lbl = tk.Label(
            self.container,
            text=title,
            font=font.Font(family="Segoe UI", size=14, weight="bold"),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg']
        )
        title_lbl.pack(anchor="w", pady=(0, 8))
        
        # Prompt
        prompt_lbl = tk.Label(
            self.container,
            text=prompt,
            font=font.Font(family="Segoe UI", size=10),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg_secondary'],
            wraplength=380,
            justify="left"
        )
        prompt_lbl.pack(anchor="w", pady=(0, 20))
        
        # OTP Frame (Replaced manual creation)
        self.otp_frame = OTPFrame(
            self.container,
            on_complete=self._ok,
            on_change=self._on_otp_change, # Bind new callback
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg'],
            entry_bg=self.theme_colors['entry_bg'],
            border_color=self.theme_colors['border'],
            focus_color=self.theme_colors['button_bg']
        )
        self.otp_frame.pack(pady=(0, 8))
        
        # Focus first box
        self.otp_frame.focus_first()
        
        # Source Hint
        hint_lbl = tk.Label(
            self.container,
            text="Enter the code from your authenticator app\nCode refreshes every 30 seconds.",
            font=font.Font(family="Segoe UI", size=9),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg_secondary']
        )
        hint_lbl.pack(pady=(8, 4))
        
        # Recovery code link
        recovery_lbl = tk.Label(
            self.container,
            text="Or paste a recovery code",
            font=font.Font(family="Segoe UI", size=9, underline=True),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['button_bg'],
            cursor="hand2"
        )
        recovery_lbl.pack(pady=(0, 8))
        recovery_lbl.bind("<Button-1>", lambda e: self._show_recovery_input())
        
        # Error Message (Reserved Space - Hidden by default)
        self.error_lbl = tk.Label(
            self.container,
            text="",
            font=font.Font(family="Segoe UI", size=9, weight="bold"),
            bg=self.theme_colors['bg_secondary'],
            fg="#e74c3c",  # Red
            height=1
        )
        self.error_lbl.pack(pady=(0, 8))
        
        # Buttons
        btn_frame = tk.Frame(self.container, bg=self.theme_colors['bg_secondary'])
        btn_frame.pack(side="bottom", fill="x", pady=(0, 0))
        
        self.ok_btn = tk.Button(
            btn_frame,
            text=ok_label,
            font=font.Font(family="Segoe UI", size=10, weight="bold"),
            bg="#95a5a6", # Start DISABLED (Gray)
            fg=self.theme_colors['button_fg'],
            state="disabled", # Start DISABLED
            relief="flat",
            bd=0,
            activebackground=self.theme_colors['button_hover'],
            activeforeground=self.theme_colors['button_fg'],
            cursor="arrow", # Not clickable
            command=self._ok,
            padx=20,
            pady=6
        )
        self.ok_btn.pack(side="right", padx=0)
        
        cancel_btn = tk.Button(
            btn_frame,
            text="Cancel",
            font=font.Font(family="Segoe UI", size=10),
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg'],
            relief="flat",
            bd=1,
            highlightbackground=self.theme_colors['border'],
            highlightthickness=1,
            activebackground=self.theme_colors['bg_secondary'],
            activeforeground=self.theme_colors['fg'],
            cursor="hand2",
            command=self._cancel,
            padx=16,
            pady=6
        )
        cancel_btn.pack(side="right", padx=(0, 12))
        
        self.bind("<Escape>", lambda e: self._cancel())
        self.bind("<Return>", lambda e: self._ok())
        
        # Paste support bubbling
        self.bind("<Control-v>", self._on_paste_dlg)

    def _on_paste_dlg(self, event):
        """Handle paste at dialog level (e.g. for recovery codes)"""
        try:
            text = self.clipboard_get().strip()
            if "-" in text and len(text) > 10:
                # Likely a recovery code
                self._show_recovery_input(text)
                return "break"
            # Otherwise see if it's digits for the frame
            if text.isdigit() and len(text) == 6:
                self.otp_frame._on_paste(event)
                return "break"
        except:
            pass

    
    def _on_otp_change(self):
        """Enable/Disable verify button based on input length"""
        otp = self.otp_frame.get_otp()
        if len(otp) == 6:
            self.ok_btn.config(
                state="normal",
                bg=self.theme_colors['button_bg'],
                cursor="hand2"
            )
        else:
            self.ok_btn.config(
                state="disabled",
                bg="#95a5a6", # Gray
                cursor="arrow"
            )

    def _show_recovery_input(self, prefill=""):
        """Show a regular input for recovery codes"""
        from gui.modern_dialogs import ask_string
        recovery = ask_string(
            self, 
            "Use Recovery Code", 
            "Enter your 16-character recovery code:", 
            placeholder="XXXX-XXXX-XXXX-XXXX",
            ok_label="Recover & Continue"
        )
        if recovery:
            self.result = recovery
            self.destroy()

    def _ok(self):
        """Submit OTP"""
        otp = self.otp_frame.get_otp()
        
        if len(otp) < 6:
             # Just shake or do nothing if button is disabled (Enter key protection)
             return
             
        self.result = otp
        self.destroy()
    
    def _cancel(self):
        """Cancel and close"""
        self.result = None
        self.destroy()


# Helper functions for easy replacement
def ask_string(parent, title, prompt, password=False, allow_empty=True, ok_label="OK", danger=False, warning=None, validation_match=None, placeholder=None, step=None, step_color=None):
    """Modern replacement for simpledialog.askstring"""
    dialog = ModernInputDialog(parent, title, prompt, password, allow_empty=allow_empty, ok_label=ok_label, danger=danger, warning=warning, validation_match=validation_match, placeholder=placeholder, step=step, step_color=step_color)
    parent.wait_window(dialog)
    return dialog.result


def ask_yesno(parent, title, message, icon="⚠", icon_color="#f39c12", yes_label="Yes", no_label="No"):
    """Modern replacement for messagebox.askyesno"""
    # Calculate height based on message length - ensure enough space for buttons
    lines = message.count('\n') + 1
    # Base: 120 (icon + padding) + 40 (buttons) + 20 (message per line)
    # INCREASED BASE HEIGHT AGAIN +40px
    height = max(380, 240 + (lines * 25))  
    dlg = ModernConfirmDialog(parent, title, message, width=540, height=height, icon=icon, icon_color=icon_color, yes_label=yes_label, no_label=no_label)
    parent.wait_window(dlg)
    return dlg.result


class ModernMessageDialog(ModernDialog):
    """Modern replacement for messagebox.showinfo/error"""
    
    def __init__(self, parent, title, message, type="info", width=420, height=280, ok_label="OK"): # Increased default size
        super().__init__(parent, title, width, height)
        
        # Icon
        icon_text = "ℹ"
        icon_color = self.theme_colors['button_bg']
        if type == "error":
            icon_text = "❌"
            icon_color = "#e74c3c"
        elif type == "warning":
            icon_text = "⚠"
            icon_color = "#f39c12"
        elif type == "success":
            icon_text = "✅"
            icon_color = "#27ae60"
        elif type == "security":
            icon_text = "🛡️"
            icon_color = "#3498db" # Identity Blue
            
        icon_lbl = tk.Label(
            self.container,
            text=icon_text,
            font=font.Font(family="Segoe UI", size=32),
            bg=self.theme_colors['bg_secondary'],
            fg=icon_color
        )
        icon_lbl.pack(pady=(0, 16))
        
        # Message
        msg_lbl = tk.Label(
            self.container,
            text=message,
            font=font.Font(family="Segoe UI", size=11),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg'],
            wraplength=width-48,
            justify="center"
        )
        msg_lbl.pack(fill="both", expand=True)
        
        # Button Frame - Stick to bottom with large padding
        btn_frame = tk.Frame(self.container, bg=self.theme_colors['bg_secondary'])
        btn_frame.pack(side="bottom", fill="x", pady=(24, 30)) # 30px bottom padding safety
        
        ok_btn = tk.Button(
            btn_frame,
            text=ok_label,
            font=font.Font(family="Segoe UI", size=10, weight="bold"),
            bg=self.theme_colors['button_bg'],
            fg=self.theme_colors['button_fg'],
            relief="flat",
            bd=0,
            activebackground=self.theme_colors['button_hover'],
            activeforeground=self.theme_colors['button_fg'],
            cursor="hand2",
            command=self.destroy,
            padx=32,
            pady=14,
            width=12
        )
        ok_btn.pack() # Center button
        
        # Key bindings
        self.bind("<Return>", lambda e: self.destroy())
        self.bind("<Escape>", lambda e: self.destroy())


def show_error(parent, title, message):
    """Modern replacement for messagebox.showerror"""
    # Calculate height
    lines = message.count('\n') + 1
    height = max(360, 240 + (lines * 25)) # Increased height 
    dlg = ModernMessageDialog(parent, title, message, type="error", width=540, height=height)
    parent.wait_window(dlg)


class ModernGeneratedPasswordDialog(ModernDialog):
    """Dialog specifically for showing generated passwords with mask/reveal"""
    
    def __init__(self, parent, password, icon="🔐", icon_color="#3498db"):
        self.result = False
        self.password = password
        super().__init__(parent, "Generated Password", 500, 360)
        
        # Content Frame
        content_frame = tk.Frame(self.container, bg=self.theme_colors['bg_secondary'])
        content_frame.pack(fill="both", expand=True)
        
        # Icon
        icon_label = tk.Label(
            content_frame,
            text=icon,
            font=font.Font(family="Segoe UI", size=32),
            bg=self.theme_colors['bg_secondary'],
            fg=icon_color
        )
        icon_label.pack(pady=(0, 16))
        
        # Password Container (Centered)
        pwd_frame = tk.Frame(
            content_frame, 
            bg=self.theme_colors['entry_bg'],
            highlightthickness=1,
            highlightbackground=self.theme_colors['border'],
            highlightcolor=self.theme_colors['button_bg'],
            bd=0
        )
        pwd_frame.pack(fill="x", padx=40, pady=(0, 20))
        
        # Password Field
        self.pwd_var = tk.StringVar(value=password)
        self.show_pwd = False
        
        # Toggle Button (Right)
        self.toggle_btn = tk.Button(
            pwd_frame,
            text="👁",
            font=("Segoe UI", 12),
            bg=self.theme_colors['entry_bg'],
            fg=self.theme_colors['button_bg'],
            bd=0,
            relief="flat",
            activebackground=self.theme_colors['entry_bg'],
            activeforeground=self.theme_colors['fg'],
            cursor="hand2",
            command=self._toggle_password
        )
        self.toggle_btn.pack(side="right", padx=(0, 8), pady=4)
        
        # Entry (Left)
        self.pwd_entry = tk.Entry(
            pwd_frame,
            textvariable=self.pwd_var,
            font=font.Font(family="Segoe UI", size=14, weight="bold"),
            bg=self.theme_colors['entry_bg'],
            fg=self.theme_colors['fg'],
            bd=0,
            relief="flat",
            highlightthickness=0,
            justify="center",
            state="readonly",
            readonlybackground=self.theme_colors['entry_bg'],
            show="●"
        )
        self.pwd_entry.pack(side="left", fill="x", expand=True, padx=(12, 0), pady=8)
        
        # Message
        msg_lbl = tk.Label(
            content_frame,
            text=f"Copy password to clipboard?\nThe clipboard will be cleared automatically after 45 seconds.",
            font=font.Font(family="Segoe UI", size=11),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg'],
            justify="center"
        )
        msg_lbl.pack(pady=(0, 0))
        
        # Buttons
        btn_frame = tk.Frame(self.container, bg=self.theme_colors['bg_secondary'])
        btn_frame.pack(side="bottom", fill="x", pady=(0, 0))
        
        yes_btn = tk.Button(
            btn_frame,
            text="Copy & Auto-Clear",
            font=font.Font(family="Segoe UI", size=11, weight="bold"),
            bg=self.theme_colors['button_bg'],
            fg=self.theme_colors['button_fg'],
            relief="flat",
            bd=0,
            activebackground=self.theme_colors['button_hover'],
            activeforeground=self.theme_colors['button_fg'],
            cursor="hand2",
            command=self._yes,
            padx=24,
            pady=10
        )
        yes_btn.pack(side="right", padx=(12, 0))
        
        no_btn = tk.Button(
            btn_frame,
            text="Cancel",
            font=font.Font(family="Segoe UI", size=11),
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg'],
            relief="flat",
            bd=1,
            highlightbackground=self.theme_colors['border'],
            highlightthickness=1,
            activebackground=self.theme_colors['bg_secondary'],
            activeforeground=self.theme_colors['fg'],
            cursor="hand2",
            command=self._no,
            padx=24,
            pady=10
        )
        no_btn.pack(side="right")
        
        self.bind("<Return>", lambda e: self._yes())
        self.bind("<Escape>", lambda e: self._no())

    def _toggle_password(self):
        self.show_pwd = not self.show_pwd
        if self.show_pwd:
            self.pwd_entry.config(show="")
            self.toggle_btn.config(text="👁", fg=self.theme_colors['button_bg'])
        else:
            self.pwd_entry.config(show="●")
            self.toggle_btn.config(text="🙈", fg=self.theme_colors['fg_secondary'])

    def _yes(self):
        self.result = True
        self.destroy()

    def _no(self):
        self.result = False
        self.destroy()

def show_generated_password_dialog(parent, password):
    """Show the modern generated password dialog"""
    dlg = ModernGeneratedPasswordDialog(parent, password)
    parent.wait_window(dlg)
    return dlg.result





def show_info(parent, title, message, ok_label="OK", type="info"):
    """Modern replacement for messagebox.showinfo"""
    lines = message.count('\n') + 1
    height = max(360, 240 + (lines * 25)) # Increased height
    dlg = ModernMessageDialog(parent, title, message, type=type, width=540, height=height, ok_label=ok_label)
    parent.wait_window(dlg)


def show_warning(parent, title, message, ok_label="OK"):
    """Modern replacement for messagebox.showwarning"""
    lines = message.count('\n') + 1
    height = max(360, 240 + (lines * 25)) # Increased height
    dlg = ModernMessageDialog(parent, title, message, type="warning", width=540, height=height, ok_label=ok_label)
    parent.wait_window(dlg)

from gui.toast import show_toast
def ask_otp(parent, title, prompt, ok_label="Verify", step=None, step_color=None):
    """Modern OTP dialog wrapper"""
    dlg = ModernOTPDialog(parent, title, prompt, ok_label=ok_label, step=step, step_color=step_color)
    parent.wait_window(dlg)
    return dlg.result
