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


class ModernDialog(tk.Toplevel):
    """Base class for modern dialogs with theme support"""
    
    def __init__(self, parent, title="Dialog", width=400, height=200):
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
        
        # Ensure window is on top and focused
        self.deiconify()  # Show window now that theme is applied
        self.lift()
        self.focus_force()
    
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
    
    def __init__(self, parent, title, prompt, password=False, width=450, height=180):
        self.result = None
        self.password = password
        super().__init__(parent, title, width, height)
        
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
            text="OK",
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
    
    def __init__(self, parent, title, message, width=450, height=250):
        self.result = False
        super().__init__(parent, title, width, height)
        
        # Main content area (top part)
        content_frame = tk.Frame(self.container, bg=self.theme_colors['bg_secondary'])
        content_frame.pack(fill="both", expand=True, pady=(0, 16))
        
        # Icon
        icon_label = tk.Label(
            content_frame,
            text="⚠",
            font=font.Font(family="Segoe UI", size=32),
            bg=self.theme_colors['bg_secondary'],
            fg="#f39c12"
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
            text="Yes",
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
            text="No",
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
    def __init__(self, parent, title, prompt, password=False, width=450, height=None, allow_empty=True):
        # dynamic height based on prompt
        if height is None:
            lines = prompt.count('\n') + 1
            height = 360 + (lines * 25)
            
        if not allow_empty:
            height += 40
            
        self.prompt_text = prompt
        self.is_password = password
        self.allow_empty = allow_empty
        self.result = None
        super().__init__(parent, title, width, height)
        
        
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
        
        self.input_var = tk.StringVar()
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
        ok_btn = tk.Button(
            btn_frame,
            text="OK",
            font=font.Font(family="Segoe UI", size=10, weight="bold"),
            bg=self.theme_colors['button_bg'],
            fg=self.theme_colors['button_fg'],
            relief="flat",
            bd=0,
            activebackground=self.theme_colors['button_hover'],
            activeforeground=self.theme_colors['button_fg'],
            cursor="hand2",
            command=self._ok,
            padx=20,
            pady=6
        )
        ok_btn.pack(side="right", padx=0)
        
        # Cancel Button (Left of OK)
        cancel_btn = tk.Button(
            btn_frame,
            text="Cancel",
            font=font.Font(family="Segoe UI", size=10),
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg'],
            relief="flat",
            bd=1,
            # Ensure border is visible even in light mode
            highlightbackground="#bdc3c7" if self.current_theme == "light" else self.theme_colors['border'], 
            highlightthickness=1,
            activebackground=self.theme_colors['bg_secondary'],
            activeforeground=self.theme_colors['fg'],
            cursor="hand2",
            command=self._cancel,
            padx=16,
            pady=6
        )
        cancel_btn.pack(side="right", padx=(0, 12))
        
        # Bind Enter key
        self.input_entry.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self._cancel())

        # Focus Highlighting
        def set_border(color):
            try:
                input_frame.config(highlightbackground=color)
            except:
                pass

        self.input_entry.bind("<FocusIn>", lambda e: set_border(self.theme_colors['button_bg']))
        self.input_entry.bind("<FocusOut>", lambda e: set_border(self.theme_colors['border']))
    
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


class ModernOTPDialog(ModernInputDialog):
    """Modern OTP input dialog"""
    def __init__(self, parent, title="Authentication Required", prompt="Enter 6-digit OTP or Recovery Code:"):
        # Explicit height to ensure buttons fit
        super().__init__(parent, title, prompt, password=False, height=None)


# Helper functions for easy replacement
def ask_string(parent, title, prompt, password=False, allow_empty=True):
    """Modern replacement for simpledialog.askstring"""
    dialog = ModernInputDialog(parent, title, prompt, password, allow_empty=allow_empty)
    parent.wait_window(dialog)
    return dialog.result


def ask_yesno(parent, title, message):
    """Modern replacement for messagebox.askyesno"""
    # Calculate height based on message length - ensure enough space for buttons
    lines = message.count('\n') + 1
    # Base: 120 (icon + padding) + 40 (buttons) + 20 (message per line)
    # INCREASED BASE HEIGHT AGAIN +40px
    height = max(380, 240 + (lines * 25))  
    dlg = ModernConfirmDialog(parent, title, message, width=540, height=height)
    parent.wait_window(dlg)
    return dlg.result


class ModernMessageDialog(ModernDialog):
    """Modern replacement for messagebox.showinfo/error"""
    
    def __init__(self, parent, title, message, type="info", width=420, height=280): # Increased default size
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
            text="OK",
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


def show_info(parent, title, message):
    """Modern replacement for messagebox.showinfo"""
    lines = message.count('\n') + 1
    height = max(360, 240 + (lines * 25)) # Increased height
    dlg = ModernMessageDialog(parent, title, message, type="info", width=540, height=height)
    parent.wait_window(dlg)


def show_warning(parent, title, message):
    """Modern replacement for messagebox.showwarning"""
    lines = message.count('\n') + 1
    height = max(360, 240 + (lines * 25)) # Increased height
    dlg = ModernMessageDialog(parent, title, message, type="warning", width=540, height=height)
    parent.wait_window(dlg)

from gui.toast import show_toast
