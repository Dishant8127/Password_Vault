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
        super().__init__(parent)
        self.withdraw()  
        
        from gui.dpi_scaler import scale
        sh = self.winfo_screenheight()
        sw = self.winfo_screenwidth()
        
        self.width = scale(width)
        self.height = scale(height)
        
        # Clamp to 90% of screen height to prevent clipping on 150% scaled laptops
        if self.height > sh * 0.9:
            self.height = int(sh * 0.9)
        if self.width > sw * 0.9:
            self.width = int(sw * 0.9)
            
        if self.width < scale(300): self.width = scale(300)
        
        set_app_icon(self)
        
        self.title(title)
        if parent.winfo_viewable():
            self.transient(parent)
        self.grab_set()
        self.resizable(True, True) 
        
        self.current_theme = get_theme()
        self.theme_colors = get_theme_colors(self.current_theme)
        
        self.configure(bg=self.theme_colors['bg_secondary'])
        
        self.center_coords = (0, 0)
        self._center_window(self.width, self.height)
        self.minsize(self.width, self.height)
        
        self._apply_theme()
        
        self.container = tk.Frame(
            self,
            bg=self.theme_colors['bg_secondary'],
            padx=24,
            pady=24
        )
        self.container.pack(fill="both", expand=True)
        
        
        if step:
            fg_color = step_color if step_color else "#00BCD4" # Use consistent Cyan
            
            step_lbl = tk.Label(
                self.container,
                text=step,
                font=font.Font(family="Segoe UI", size=10, weight="bold"),
                bg=self.theme_colors['bg_secondary'],
                fg=fg_color 
            )
            step_lbl.pack(anchor="w", pady=(0, 6))
            
        self.update()
        apply_title_bar_theme(self, self.current_theme == "dark")
        self.deiconify()  
        
        self.attributes("-alpha", 0.0)
        self._animate_open(self.width, self.height)
        
        self.lift()
        self.focus_force()

    def _animate_open(self, target_width, target_height):
        """Animate dialog opening (Scale 0.97 -> 1.0, Opacity 0 -> 1)"""
        try:
            self.attributes("-alpha", 0.0)
            start_scale = 0.97
            duration = 150 
            steps = 10
            interval = duration // steps
            
            center_x, center_y = self.center_coords
            
            def _anim_step(step):
                if step > steps:
                    self.geometry(f"{target_width}x{target_height}+{self.winfo_x()}+{self.winfo_y()}")
                    self.attributes("-alpha", 1.0)
                    apply_title_bar_theme(self, self.current_theme == "dark")
                    return
                
                progress = step / steps
                progress = 1 - (1 - progress) * (1 - progress)
                
                current_scale = start_scale + (1.0 - start_scale) * progress
                w = int(target_width * current_scale)
                h = int(target_height * current_scale)
                
                x = center_x - (w // 2)
                y = center_y - (h // 2)
                
                self.geometry(f"{w}x{h}+{x}+{y}")
                self.attributes("-alpha", progress)
                
                self.after(interval, lambda: _anim_step(step + 1))
            
            _anim_step(0)
        except Exception:
            self.geometry(f"{target_width}x{target_height}")
            self.attributes("-alpha", 1.0)
    
    def _center_window(self, width, height):
        """Center window relative to parent if visible, else screen"""
        self.update_idletasks()
        
        parent = self.master
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        
        if parent and parent.winfo_viewable():
            # Center on parent window
            pw = parent.winfo_width()
            ph = parent.winfo_height()
            px = parent.winfo_rootx()
            py = parent.winfo_rooty()
            
            x = px + (pw - width) // 2
            y = py + (ph - height) // 2
        else:
            # Fallback to screen center
            x = (sw - width) // 2
            y = (sh - height) // 2
            
        # Screen bounds clamping
        if x < 0: x = 0
        if y < 0: y = 0
        if x + width > sw: x = sw - width
        if y + height > sh: y = sh - height
            
        self.center_coords = (x + width // 2, y + height // 2)
        self.geometry(f"{width}x{height}+{int(x)}+{int(y)}")
    
    def _apply_theme(self):
        """Apply theme to ttk widgets"""
        try:
            style = ttk.Style(self)
            style.theme_use('clam')
            
            style.configure(
                'TFrame',
                background=self.theme_colors['bg_secondary']
            )
            style.configure(
                'TLabel',
                background=self.theme_colors['bg_secondary'],
                foreground=self.theme_colors['fg']
            )
            style.configure(
                'TEntry',
                fieldbackground=self.theme_colors['entry_bg'],
                foreground=self.theme_colors['entry_fg'],
                insertcolor=self.theme_colors['entry_fg'],
                borderwidth=1,
                relief='flat'
            )
            style.configure(
                'TCombobox',
                fieldbackground=self.theme_colors['entry_bg'],
                foreground=self.theme_colors['entry_fg'],
                insertcolor=self.theme_colors['entry_fg']
            )
            
            # Apply to Combobox listbox
            self.option_add('*TCombobox*Listbox.background', self.theme_colors['entry_bg'])
            self.option_add('*TCombobox*Listbox.foreground', self.theme_colors['entry_fg'])
        except Exception:
            pass





class ModernConfirmDialog(ModernDialog):
    """Modern confirmation dialog"""
    
    def __init__(self, parent, title, message, width=480, height=300, icon="⚠", icon_color="#f39c12", yes_label="Yes", no_label="No", accent_type="primary"):
        self.result = False
        super().__init__(parent, title, width, height)
        
        content_frame = tk.Frame(self.container, bg=self.theme_colors['bg_secondary'])
        content_frame.pack(fill="both", expand=True, pady=(0, 16))
        
        icon_label = tk.Label(
            content_frame,
            text=icon,
            font=font.Font(family="Segoe UI", size=32),
            bg=self.theme_colors['bg_secondary'],
            fg=icon_color
        )
        icon_label.pack(pady=(0, 12))
        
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
        
        btn_frame = tk.Frame(self.container, bg=self.theme_colors['bg_secondary'])
        btn_frame.pack(fill="x", pady=(0, 0))
        
        from gui.components.buttons import ModernButton
        yes_btn = ModernButton(
            btn_frame,
            text=yes_label,
            command=self._yes,
            bg_color=self.theme_colors['button_bg'] if accent_type == "primary" else "#e74c3c",
            hover_color=self.theme_colors['button_hover'] if accent_type == "primary" else "#c0392b",
            width=140,
            height=45
        )
        yes_btn.pack(side="right", padx=(12, 0))
        
        no_btn = ModernButton(
            btn_frame,
            text=no_label,
            command=self._no,
            bg_color="#333333" if self.theme_colors.get('bg') == "#121212" else "#e2e6ea",
            hover_color="#4d4d4d" if self.theme_colors.get('bg') == "#121212" else "#dae0e5",
            fg_color="white" if self.theme_colors.get('bg') == "#121212" else "#2c3e50",
            width=120,
            height=45
        )
        no_btn.pack(side="right")
        
        self.bind("<Return>", lambda e: self._yes())
        self.bind("<Escape>", lambda e: self._no())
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
    def __init__(self, parent, title, prompt, password=False, width=450, height=None, allow_empty=True, ok_label="OK", danger=False, warning=None, validation_match=None, placeholder=None, show_strength=False, confirm_password=False, step=None, step_color=None):
        if height is None:
            prompt_lines = prompt.count('\n') + 1
            height = 220 + (prompt_lines * 35) # Increased baseline for more breathing room
            
        if not allow_empty or validation_match:
            height += 50
            
        if show_strength:
            height += 90
            
        if confirm_password:
            height += 90
            
        if warning:
            w_lines = warning.count('\n') + 1
            # Add significant height for warnings
            height += 60 + (w_lines * 25)
            
        if step:
            height += 40
            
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
        
        
        if danger:
            title = f"🚨 {title}" 
            self.configure(bg="#e74c3c") 
            self.container.pack_configure(padx=2, pady=2) 
            
            accent_line = tk.Frame(self.container, bg="#e74c3c", height=3)
            accent_line.pack(side="top", fill="x")
        
        title_font = font.Font(family="Segoe UI", size=14, weight="bold")
        title_label = tk.Label(
            self.container,
            text=title,
            font=title_font,
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg']
        )
        title_label.pack(anchor="w", pady=(4, 8), padx=4)
        
        if warning:
            # Scaled wrapping based on window width
            wrap_val = self.width - 60 if hasattr(self, 'width') else 380
            
            warn_lbl = tk.Label(
                self.container,
                text=warning,
                font=font.Font(family="Segoe UI", size=10, weight="bold"),
                bg=self.theme_colors['bg_secondary'],
                fg="#e67e22", # Use consistent Orange
                wraplength=wrap_val,
                justify="left"
            )
            warn_lbl.pack(anchor="w", pady=(0, 12), padx=4)
        
        wrap_prompt = self.width - 60 if hasattr(self, 'width') else 380
        prompt_label = tk.Label(
            self.container,
            text=prompt,
            font=font.Font(family="Segoe UI", size=10),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg_secondary'],
            wraplength=wrap_prompt,
            justify="left"
        )
        prompt_label.pack(anchor="w", pady=(0, 16), padx=4)
        
        input_frame = tk.Frame(
            self.container, 
            bg=self.theme_colors['entry_bg'],
            highlightthickness=1,
            highlightbackground=self.theme_colors['border'],
            highlightcolor=self.theme_colors.get('button_bg', '#00BCD4'),
            bd=0
        )
        input_frame.pack(fill="x", pady=(0, 24), padx=4, ipady=4) # Added ipady to frame, not child
        
        self.error_label = tk.Label(
            self.container,
            text="",
            font=font.Font(family="Segoe UI", size=9),
            bg=self.theme_colors['bg_secondary'],
            fg="#e74c3c", 
        )
        
        if show_strength:
            str_frame = tk.Frame(self.container, bg=self.theme_colors['bg_secondary'])
            str_frame.pack(fill="x", pady=(0, 16), padx=4)
            
            self.str_text = tk.Label(
                str_frame,
                text="Strength: None",
                font=font.Font(family="Segoe UI", size=9, weight="bold"),
                bg=self.theme_colors['bg_secondary'],
                fg=self.theme_colors['fg_secondary']
            )
            self.str_text.pack(side="left")
            
            self.str_bar = tk.Canvas(
                str_frame,
                height=6,
                bg=self.theme_colors['border'],
                highlightthickness=0,
                bd=0
            )
            self.str_bar.pack(side="left", fill="x", expand=True, padx=12)
            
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
        
        if password:
            self.show_pwd = False
            self.toggle_btn = tk.Button(
                input_frame,
                text="👁",
                font=("Segoe UI", 13), # Larger icon
                bg=self.theme_colors['entry_bg'], 
                fg=self.theme_colors.get('button_bg', '#00BCD4'), 
                bd=0,
                relief="flat",
                activebackground=self.theme_colors['entry_bg'],
                activeforeground=self.theme_colors['fg'],
                cursor="hand2",
                command=self._toggle_password
            )
            self.toggle_btn.pack(side="right", padx=(4, 8)) # More padding
        
        if self.validation_match:
            self.status_icon = tk.Label(
                input_frame,
                text="",
                font=("Segoe UI", 12),
                bg=self.theme_colors['entry_bg'],
                fg="#e74c3c", 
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
                insertbackground=self.theme_colors['fg'], 
                relief="flat",
                highlightthickness=0,
                show=entry_show
            )
        self.input_entry.pack(side="left", fill="x", expand=True, padx=(8, 0)) # Standard pack
        self.input_entry.focus_set()

        btn_frame = tk.Frame(self.container, bg=self.theme_colors['bg_secondary'])
        btn_frame.pack(side="bottom", fill="x", pady=(10, 20)) 
        
        ok_bg = self.theme_colors['button_bg']
        ok_fg = "#ffffff"
        ok_hover = self.theme_colors['button_hover']
        
        if self.danger:
            ok_bg = "#e74c3c" # Red
            ok_fg = "#ffffff"
            ok_hover = "#c0392b"

        from gui.components.buttons import ModernButton
        self.ok_btn = ModernButton(
            btn_frame,
            text=self.ok_label,
            command=self._ok,
            bg_color=ok_bg,
            hover_color=ok_hover,
            width=200, # Balanced width
            height=45
        )
        self.ok_btn.pack(side="right", padx=(10, 0)) # Add space between buttons
        
        self.disabled_bg = "#2a2a2a" if self.theme_colors.get('bg') == "#121212" else "#e0e0e0"
        self.disabled_fg = "#666666" if self.theme_colors.get('bg') == "#121212" else "#a0a0a0"
        
        if self.validation_match:
             self.ok_btn.set_state("disabled")
             self.input_var.trace_add("write", self._validate_input)
        
        cancel_bg = "#3a3a3a" if self.theme_colors.get('bg') == "#121212" else "#e2e6ea"
        cancel_hover = "#555555" if self.theme_colors.get('bg') == "#121212" else "#dae0e5"
        cancel_fg = "white" if self.theme_colors.get('bg') == "#121212" else "#2c3e50"
        
        cancel_btn = ModernButton(
            btn_frame,
            text="Cancel",
            command=self._cancel,
            bg_color="#333333" if self.theme_colors.get('bg') == "#121212" else "#e2e6ea",
            hover_color="#4d4d4d" if self.theme_colors.get('bg') == "#121212" else "#dae0e5",
            fg_color="white" if self.theme_colors.get('bg') == "#121212" else "#2c3e50",
            width=120,
            height=45
        )
        cancel_btn.pack(side="right")
        
        if confirm_password:
            self.input_entry.bind("<Return>", lambda e: self._focus_confirm())
        else:
            self.input_entry.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self._cancel())

        if password:
             self.caps_lbl = tk.Label(
                 self.container,
                 text="⚠️ Caps Lock is ON",
                 font=font.Font(family="Segoe UI", size=8, weight="bold"),
                 bg=self.theme_colors['bg_secondary'],
                 fg="#f39c12"  
             )
             
             def check_caps(event):
                 try:
                     state = event.state
                     if isinstance(state, str):
                         if state.isdigit():
                             state = int(state)
                         else:
                             return 
                             
                     if state & 0x0002:
                         self.caps_lbl.place(in_=input_frame, relx=1.0, rely=1.0, y=4, anchor="ne")
                     else:
                         self.caps_lbl.place_forget()
                 except (TypeError, ValueError, AttributeError):
                     pass
                     
             self.input_entry.bind("<KeyPress>", check_caps, add="+")
             self.input_entry.bind("<FocusIn>", check_caps, add="+")

        def set_border(color, thickness):
            try:
                input_frame.config(highlightbackground=color, highlightthickness=thickness)
            except:
                pass

        self.input_entry.bind("<FocusIn>", lambda e: set_border(self.theme_colors.get('button_bg', '#00BCD4'), 1), add="+")
        self.input_entry.bind("<FocusOut>", lambda e: set_border(self.theme_colors['border'], 1), add="+")

        if confirm_password:
            lbl = tk.Label(
                self.container,
                text="Confirm Password:",
                font=font.Font(family="Segoe UI", size=10),
                bg=self.theme_colors['bg_secondary'],
                fg=self.theme_colors['fg_secondary']
            )
            lbl.pack(anchor="w", pady=(0, 4), padx=4)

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
            
            self.conf_error_lbl = tk.Label(
                self.container,
                text="",
                font=font.Font(family="Segoe UI", size=9),
                bg=self.theme_colors['bg_secondary'],
                fg="#e74c3c"
            )
            self.conf_error_lbl.pack(anchor="w", pady=(0, 8), padx=4)

            self.input_var.trace_add("write", self._validate_confirm)
            self.conf_var.trace_add("write", self._validate_confirm)
            
            self.conf_entry.bind("<Return>", lambda e: self._ok())
            
            self.ok_btn.set_state("disabled")

    def _validate_confirm(self, *args):
        """Ensure passwords match"""
        pwd = self.input_var.get()
        conf = self.conf_var.get()
        
        if not pwd or not conf:
            self.ok_btn.set_state("disabled")
            self.conf_error_lbl.config(text="")
            return

        if pwd == conf:
            self.ok_btn.set_state("normal")
            self.ok_btn.set_colors("#27ae60", "#2ecc71")
            self.conf_error_lbl.config(text="✓ Passwords match", fg="#27ae60")
        else:
            self.ok_btn.set_state("disabled")
            self.conf_error_lbl.config(text="✕ Passwords do not match", fg="#e74c3c")
    
    def _validate_input(self, *args):
        """Validate input matches requirements"""
        val = self.input_var.get()
        if hasattr(self.input_entry, 'placeholder') and val == self.input_entry.placeholder:
            val = ""

        if val == self.validation_match:
             bg_color = "#e74c3c" if self.danger else self.theme_colors['button_bg']
             hov_color = "#c0392b" if self.danger else self.theme_colors['button_hover']
             self.ok_btn.set_state("normal")
             self.ok_btn.set_colors(bg_color, hov_color)
             self.status_icon.config(text="✅", fg="#27ae60")
             self.input_entry.config(fg=self.theme_colors['fg'])
        else:
             self.ok_btn.set_state("disabled")
             if val:
                self.status_icon.config(text="❌", fg="#e74c3c")
             else:
                self.status_icon.config(text="")

    def _update_strength(self, *args):
        """Update strength bar when password changes"""
        pwd = self.input_var.get()
        if not pwd:
            self.str_text.config(text="Strength: None", fg=self.theme_colors['fg_secondary'])
            self.str_bar.delete("all")
            return
            
        from core.utils import password_strength_score
        score = password_strength_score(pwd)
        
        if score >= 85:
            strength_text = "Strong"
            color = "#27ae60"  
        elif score >= 65:
            strength_text = "Good"
            color = "#3498db"
        elif score >= 40:
            strength_text = "Fair"
            color = "#f39c12"  
        else:
            strength_text = "Weak"
            color = "#e74c3c"  
            
        self.str_text.config(text=f"Strength: {strength_text}", fg=color)
        
        self.str_bar.delete("all")
        width = self.str_bar.winfo_width()
        if width < 10: width = 200 
        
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

    def _focus_confirm(self):
        """Move focus to confirm password field"""
        if hasattr(self, 'conf_entry'):
            self.conf_entry.focus_set()

    def _ok(self):
        """OK button clicked"""
        value = self.input_var.get().strip()
        
        if not self.allow_empty and not value:
            self.error_label.config(text="Enter your password")
            if not self.error_label.winfo_viewable():
                self.error_label.pack(after=self.input_entry.master, anchor="w", padx=4, pady=(0, 16))
            return

        if self.confirm_password:
            conf = self.conf_var.get().strip() if hasattr(self, 'conf_var') else ""
            if not conf:
                if hasattr(self, 'conf_entry'):
                    self.conf_entry.focus_set()
                if hasattr(self, 'conf_error_lbl'):
                    self.conf_error_lbl.config(text="⚠️ Please confirm your password", fg="#f39c12")
                return
            if value != conf:
                if hasattr(self, 'conf_error_lbl'):
                    self.conf_error_lbl.config(text="❌ Passwords do not match", fg="#e74c3c")
                return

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
                font=font.Font(family="Segoe UI", size=22, weight="bold"), # Slightly larger
                bg="#2a2a2a" if self.entry_bg == self.theme_bg else self.entry_bg, # Lighten if same as bg
                fg=self.theme_fg,
                insertbackground=self.theme_fg,
                relief="flat",
                highlightthickness=1,
                highlightbackground=self.border_color,
                highlightcolor=self.focus_color,
                width=2,
                justify="center"
            )
            entry.pack(side="left", padx=6, ipady=10) # More padding
            self.digit_entries.append(entry)
            
            entry.bind("<KeyRelease>", lambda e, idx=i: self._on_key(e, idx))
            entry.bind("<BackSpace>", lambda e, idx=i: self._on_backspace(e, idx))
            entry.bind("<FocusIn>", lambda e, ent=entry: ent.select_range(0, "end"))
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
            self.digit_vars[idx].set(char)
            if idx < 5:
                self.digit_entries[idx + 1].focus_set()
                self.digit_entries[idx + 1].select_range(0, tk.END)
            else:
                self._check_auto_submit()
            return "break" 
            
        elif not char.isdigit() and char and ord(char) > 31: 
            return "break"
        
        if self.on_change:
            self.on_change()
    
    def _on_backspace(self, event, idx):
        """Move to previous box on backspace if current is empty or just deleted"""
        current_val = self.digit_vars[idx].get()
        if not current_val and idx > 0:
            self.digit_entries[idx - 1].focus_set()
            self.digit_entries[idx - 1].select_range(0, tk.END)
            
        if self.on_change:
            self.on_change()
            
        if self.on_change:
            self.on_change()
        return None
    
    def _on_paste(self, event):
        """Handle paste - fill boxes from clipboard"""
        try:
            text = self.clipboard_get().strip()
            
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
        super().__init__(parent, title, 450, 480, step=step, step_color=step_color)
        
        title_lbl = tk.Label(
            self.container,
            text=title,
            font=font.Font(family="Segoe UI", size=14, weight="bold"),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg']
        )
        title_lbl.pack(anchor="w", pady=(0, 8))
        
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
        
        self.otp_frame = OTPFrame(
            self.container,
            on_complete=self._ok,
            on_change=self._on_otp_change, 
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg'],
            entry_bg=self.theme_colors['entry_bg'],
            border_color=self.theme_colors['border'],
            focus_color=self.theme_colors['button_bg']
        )
        self.otp_frame.pack(pady=(0, 8))
        
        self.otp_frame.focus_first()
        
        hint_lbl = tk.Label(
            self.container,
            text="Enter the code from your authenticator app\nCode refreshes every 30 seconds.",
            font=font.Font(family="Segoe UI", size=9),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg_secondary']
        )
        hint_lbl.pack(pady=(8, 4))
        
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
        
        self.error_lbl = tk.Label(
            self.container,
            text="",
            font=font.Font(family="Segoe UI", size=9, weight="bold"),
            bg=self.theme_colors['bg_secondary'],
            fg="#e74c3c",  # Red
            height=1
        )
        self.error_lbl.pack(pady=(0, 8))
        
        btn_frame = tk.Frame(self.container, bg=self.theme_colors['bg_secondary'])
        btn_frame.pack(side="bottom", fill="x", pady=(0, 0))
        
        from gui.components.buttons import ModernButton
        self.ok_btn = ModernButton(
            btn_frame,
            text=ok_label,
            command=self._ok,
            bg_color=self.theme_colors['button_bg'],
            hover_color=self.theme_colors['button_hover'],
            width=220,
            height=45
        )
        self.ok_btn.pack(side="right")
        self.ok_btn.set_state("disabled")
        
        from gui.components.buttons import ModernButton
        cancel_btn = ModernButton(
            btn_frame,
            text="Cancel",
            command=self._cancel,
            bg_color="#333333" if self.theme_colors.get('bg') == "#121212" else "#e2e6ea",
            hover_color="#4d4d4d" if self.theme_colors.get('bg') == "#121212" else "#dae0e5",
            fg_color="white" if self.theme_colors.get('bg') == "#121212" else "#2c3e50",
            width=120,
            height=45
        )
        cancel_btn.pack(side="right", padx=(0, 12))
        
        self.bind("<Escape>", lambda e: self._cancel())
        self.bind("<Return>", lambda e: self._ok())
        
        self.bind("<Control-v>", self._on_paste_dlg)

    def _on_paste_dlg(self, event):
        """Handle paste at dialog level (e.g. for recovery codes)"""
        try:
            text = self.clipboard_get().strip()
            if "-" in text and len(text) > 10:
                self._show_recovery_input(text)
                return "break"
            if text.isdigit() and len(text) == 6:
                self.otp_frame._on_paste(event)
                return "break"
        except:
            pass

    
    def _on_otp_change(self):
        """Enable/Disable verify button based on input length"""
        otp = self.otp_frame.get_otp()
        if len(otp) == 6:
            self.ok_btn.set_state("normal")
        else:
            self.ok_btn.set_state("disabled")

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
             return
             
        self.result = otp
        self.destroy()
    
    def _cancel(self):
        """Cancel and close"""
        self.result = None
        self.destroy()


def ask_string(parent, title, prompt, password=False, allow_empty=True, ok_label="OK", danger=False, warning=None, validation_match=None, placeholder=None, step=None, step_color=None):
    """Modern replacement for simpledialog.askstring"""
    dialog = ModernInputDialog(parent, title, prompt, password, allow_empty=allow_empty, ok_label=ok_label, danger=danger, warning=warning, validation_match=validation_match, placeholder=placeholder, step=step, step_color=step_color)
    parent.wait_window(dialog)
    return dialog.result


def ask_yesno(parent, title, message, icon="⚠", icon_color="#f39c12", yes_label="Yes", no_label="No", accent_type="primary"):
    """Modern replacement for messagebox.askyesno"""
    lines = message.count('\n') + 1
    height = max(380, 240 + (lines * 25))  
    dlg = ModernConfirmDialog(parent, title, message, width=480, height=height, icon=icon, icon_color=icon_color, yes_label=yes_label, no_label=no_label, accent_type=accent_type)
    parent.wait_window(dlg)
    return dlg.result


class ModernMessageDialog(ModernDialog):
    """Modern replacement for messagebox.showinfo/error"""
    
    def __init__(self, parent, title, message, type="info", width=420, height=280, ok_label="OK"): # Increased default size
        super().__init__(parent, title, width, height)
        
        icon_text = "ℹ"
        icon_color = self.theme_colors['button_bg']
        if type == "error":
            icon_text = "❌"
            icon_color = "#e74c3c"
        elif type == "warning":
            icon_text = "⚠"
            icon_color = "#f39c12"
        elif type == "success":
            icon_text = "✓"
            icon_color = "#27ae60"
        elif type == "security":
            icon_text = "🛡️"
            icon_color = "#3498db" 
            
        icon_lbl = tk.Label(
            self.container,
            text=icon_text,
            font=font.Font(family="Segoe UI", size=32),
            bg=self.theme_colors['bg_secondary'],
            fg=icon_color
        )
        icon_lbl.pack(pady=(0, 16))
        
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
        
        btn_frame = tk.Frame(self.container, bg=self.theme_colors['bg_secondary'])
        btn_frame.pack(side="bottom", fill="x", pady=(24, 30)) 
        
        from gui.components.buttons import ModernButton
        ok_btn = ModernButton(
            btn_frame,
            text=ok_label,
            command=self.destroy,
            bg_color=self.theme_colors['button_bg'],
            hover_color=self.theme_colors['button_hover'],
            width=140,
            height=45
        )
        ok_btn.pack() 
        
        self.bind("<Return>", lambda e: self.destroy())
        self.bind("<Escape>", lambda e: self.destroy())


def show_error(parent, title, message, ok_label="OK"):
    """Modern replacement for messagebox.showerror"""
    lines = message.count('\n') + 1
    height = max(360, 240 + (lines * 25)) 
    dlg = ModernMessageDialog(parent, title, message, type="error", width=480, height=height, ok_label=ok_label)
    parent.wait_window(dlg)


class ModernGeneratedPasswordDialog(ModernDialog):
    """Dialog specifically for showing generated passwords with mask/reveal"""
    
    def __init__(self, parent, password, icon="🔐", icon_color="#3498db"):
        self.result = False
        self.password = password
        super().__init__(parent, "Generated Password", width=500, height=420)
        
        content_frame = tk.Frame(self.container, bg=self.theme_colors['bg_secondary'])
        content_frame.pack(fill="both", expand=True)
        
        icon_label = tk.Label(
            content_frame,
            text=icon,
            font=font.Font(family="Segoe UI", size=32),
            bg=self.theme_colors['bg_secondary'],
            fg=icon_color
        )
        icon_label.pack(pady=(0, 16))
        
        pwd_frame = tk.Frame(
            content_frame, 
            bg=self.theme_colors['entry_bg'],
            highlightthickness=1,
            highlightbackground=self.theme_colors['border'],
            highlightcolor=self.theme_colors['button_bg'],
            bd=0
        )
        pwd_frame.pack(fill="x", padx=40, pady=(0, 20))
        
        self.pwd_var = tk.StringVar(value=password)
        self.show_pwd = False
        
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
        
        msg_lbl = tk.Label(
            content_frame,
            text=f"Copy password to clipboard?\nThe clipboard will be cleared automatically after 15 seconds.",
            font=font.Font(family="Segoe UI", size=11),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg'],
            justify="center"
        )
        msg_lbl.pack(pady=(0, 0))
        
        btn_frame = tk.Frame(self.container, bg=self.theme_colors['bg_secondary'])
        btn_frame.pack(side="bottom", fill="x", pady=(0, 0))
        
        from gui.components.buttons import ModernButton
        yes_btn = ModernButton(
            btn_frame,
            text="Copy & Auto-Clear",
            command=self._yes,
            bg_color=self.theme_colors['button_bg'],
            hover_color=self.theme_colors['button_hover'],
            width=200,
            height=45
        )
        yes_btn.pack(side="right", padx=(12, 0))
        
        no_btn = ModernButton(
            btn_frame,
            text="Cancel",
            command=self._no,
            bg_color="#333333" if self.theme_colors.get('bg') == "#121212" else "#e2e6ea",
            hover_color="#4d4d4d" if self.theme_colors.get('bg') == "#121212" else "#dae0e5",
            fg_color="white" if self.theme_colors.get('bg') == "#121212" else "#2c3e50",
            width=120,
            height=45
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
    height = max(360, 240 + (lines * 25)) 
    dlg = ModernMessageDialog(parent, title, message, type=type, width=450, height=height, ok_label=ok_label)
    parent.wait_window(dlg)


def show_warning(parent, title, message, ok_label="OK"):
    """Modern replacement for messagebox.showwarning"""
    lines = message.count('\n') + 1
    height = max(360, 240 + (lines * 25)) 
    dlg = ModernMessageDialog(parent, title, message, type="warning", width=450, height=height, ok_label=ok_label)
    parent.wait_window(dlg)

from gui.toast import show_toast
def ask_otp(parent, title, prompt, ok_label="Verify", step=None, step_color=None):
    """Modern OTP dialog wrapper"""
    dlg = ModernOTPDialog(parent, title, prompt, ok_label=ok_label, step=step, step_color=step_color)
    parent.wait_window(dlg)
    return dlg.result
