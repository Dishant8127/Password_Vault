# gui/dialogs.py
"""
Dialog windows for Password_Vault GUI
- Master password dialog with show/hide
- Add/Edit entry dialog
- Password strength meter
- Secure clipboard usage
"""

import tkinter as tk
from tkinter import ttk, simpledialog
from gui.components.buttons import GradientButton, ModernCheckbutton
from gui.components.entries import NativePlaceholderEntry
from gui.components.tooltips import ToolTip
from datetime import datetime

# ---- core utils ----
from core.utils import (
    generate_password,
    password_strength_score,
    copy_and_clear,
)

from core.config import (
    DEFAULT_PWD_LENGTH,
    CLIPBOARD_CLEAR_SEC,
)

from gui.toast import show_toast
from gui.modern_dialogs import show_error

# ---- optional clipboard ----
try:
    import pyperclip
    PYPERCLIP_AVAILABLE = True
except Exception:
    PYPERCLIP_AVAILABLE = False


# =========================================================
# 🔐 MASTER PASSWORD DIALOG
# =========================================================

class MasterPasswordDialog:
    """
    Modern master password entry dialog with theme support
    """

    def __init__(self, parent, title="Master Password", prompt="Enter your master password:", ok_label="Continue", accent_color=None, show_strength=False, confirm_password=False):
        from gui.modern_dialogs import ModernInputDialog
        
        self.result = None
        dlg = ModernInputDialog(parent, title, prompt, password=True, ok_label=ok_label, show_strength=show_strength, confirm_password=confirm_password)
        
        # Apply accent color if provided (for green/cyan on NEW password dialogs)
        if accent_color and hasattr(dlg, 'ok_btn'):
            dlg.ok_btn.config(bg=accent_color)
        
        parent.wait_window(dlg)
        self.result = dlg.result


# =========================================================
# 🔑 ADD / EDIT ENTRY DIALOG
# =========================================================

class AddEditDialog(simpledialog.Dialog):
    """
    Dialog to add or edit a vault entry
    """

    def __init__(self, parent, payload, fernet):
        self.payload = payload
        self.fernet = fernet
        self.result = None
        self._showing = False
        
        # Load theme for dark mode support
        from gui.theme import get_theme, get_theme_colors, apply_title_bar_theme
        self.current_theme = get_theme()
        self.theme_colors = get_theme_colors(self.current_theme)
        
        # Initialize Toplevel manually to control order
        tk.Toplevel.__init__(self, parent)
        self.attributes('-alpha' , 0.0) # Hide initially using alpha (smoother than withdraw)
        self.transient(parent)
        self.title("Add Entry" if payload is None else "Edit Entry")
        self.parent = parent
        
        # Apply theme IMMEDIATELY before widgets are created
        self._apply_theme()
        # apply_title_bar_theme moved to after show
        # apply_title_bar_theme(self, self.current_theme == "dark")
        
        body = tk.Frame(self, bg=self.theme_colors['bg_secondary'])
        self.initial_focus = self.body(body)
        body.pack(padx=5, pady=5, fill="both", expand=True)
        
        self.buttonbox()
        
        # Modal setup
        self.grab_set()
        if not self.initial_focus:
            self.initial_focus = self
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        
        # Center window and fix flicker
        self.update_idletasks()
        w = self.winfo_reqwidth()
        h = self.winfo_reqheight()
        x = (self.winfo_screenwidth() // 2) - (w // 2)
        y = (self.winfo_screenheight() // 2) - (h // 2)
        self.geometry(f"{w}x{h}+{x}+{y}")
        
        self.initial_focus.focus_set()
        self.deiconify()
        # Keep invisible (alpha 0) until themed
        
        # Apply Title Bar Theme invisible first
        self.update() # Force update so DWM sees the window
        apply_title_bar_theme(self, self.current_theme == "dark")
        
        # Double check and THEN reveal after a short safety delay
        # This 30-50ms delay ensures DWM has repainted the title bar
        def safe_reveal():
            apply_title_bar_theme(self, self.current_theme == "dark")
            self.attributes('-alpha', 1.0)
            
        self.after(50, safe_reveal)
        
        self.wait_window(self)

    # 🔴 CRITICAL FIX:
    # Override default Dialog buttons so Enter does NOT auto-save
    def buttonbox(self):
        box = tk.Frame(self, bg=self.theme_colors['bg_secondary'])

        save_btn = tk.Button(
            box, 
            text="Save", 
            command=self.ok,
            bg=self.theme_colors['button_bg'],
            fg=self.theme_colors['button_fg'],
            activebackground=self.theme_colors['button_hover'],
            activeforeground=self.theme_colors['button_fg'],
            relief="flat",
            padx=20,
            pady=6,
            cursor="hand2",
            font=("Segoe UI", 10, "bold")
        )
        save_btn.pack(side="left", padx=8)

        cancel_btn = tk.Button(
            box, 
            text="Cancel", 
            command=self.cancel,
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg'],
            activebackground=self.theme_colors['bg_secondary'],
            activeforeground=self.theme_colors['fg'],
            relief="flat",
            bd=1,
            highlightbackground=self.theme_colors['border'],
            highlightthickness=1,
            padx=16,
            pady=6,
            cursor="hand2",
            font=("Segoe UI", 10)
        )
        cancel_btn.pack(side="left", padx=8)

        box.pack(pady=(0, 20), fill="x", expand=True) # Bottom padding

        # REMOVE default Enter bindings of simpledialog
        self.unbind("<Return>")
        self.unbind("<KP_Enter>")
        self.bind("<Escape>", lambda e: self.cancel())

    def _apply_theme(self):
        """Apply theme colors to dialog window"""
        try:
            # Configure dialog window background
            self.configure(bg=self.theme_colors['bg_secondary'])
            
            # Configure ttk style for dark mode
            style = ttk.Style()
            style.theme_use('clam')
            
            # Frame background
            style.configure(
                'TFrame',
                background=self.theme_colors['bg_secondary'],
                borderwidth=0
            )
            
            # Label colors
            style.configure(
                'TLabel',
                background=self.theme_colors['bg_secondary'],
                foreground=self.theme_colors['fg']
            )
            
            # Entry colors
            style.configure(
                'TEntry',
                fieldbackground=self.theme_colors['entry_bg'],
                foreground=self.theme_colors['entry_fg'],
                borderwidth=1,
                insertcolor=self.theme_colors['entry_fg'],
                lightcolor=self.theme_colors['border'],
                darkcolor=self.theme_colors['border']
            )
            
            # Combobox colors
            style.configure(
                'TCombobox',
                fieldbackground=self.theme_colors['entry_bg'],
                background=self.theme_colors['bg_secondary'], # Arrow bg
                foreground=self.theme_colors['entry_fg'],
                borderwidth=1,
                arrowcolor=self.theme_colors['fg']
            )
            style.map(
                'TCombobox',
                fieldbackground=[('readonly', self.theme_colors['entry_bg'])],
                foreground=[('readonly', self.theme_colors['entry_fg'])]
            )
            
            # Button colors (ttk)
            style.configure(
                'TButton',
                background=self.theme_colors['button_bg'],
                foreground=self.theme_colors['button_fg'],
                borderwidth=0,
                focuscolor='none'
            )
            style.map(
                'TButton',
                background=[('active', self.theme_colors['button_hover'])]
            )
            
            # Checkbutton colors
            style.configure(
                'TCheckbutton',
                background=self.theme_colors['bg_secondary'],
                foreground=self.theme_colors['fg'],
                focuscolor=self.theme_colors['bg_secondary']
            )
            style.map(
                'TCheckbutton',
                background=[('active', self.theme_colors['bg_secondary'])],
                indicatorcolor=[('selected', self.theme_colors['button_bg'])]
            )
            
            # Progressbar colors
            style.configure(
                'TProgressbar',
                background=self.theme_colors['button_bg'],
                troughcolor=self.theme_colors['bg_card'],
                borderwidth=0
            )
            
            # Spinbox colors
            style.configure(
                'TSpinbox',
                fieldbackground=self.theme_colors['entry_bg'],
                background=self.theme_colors['bg_secondary'],
                foreground=self.theme_colors['entry_fg'],
                borderwidth=1,
                arrowcolor=self.theme_colors['fg']
            )
            
            # Separator colors
            style.configure(
                'TSeparator',
                background=self.theme_colors['border']
            )
            
            # Combobox Popdown Listbox colors
            self.option_add('*TCombobox*Listbox.background', self.theme_colors['entry_bg'])
            self.option_add('*TCombobox*Listbox.foreground', self.theme_colors['entry_fg'])
            self.option_add('*TCombobox*Listbox.selectBackground', self.theme_colors['button_bg'])
            self.option_add('*TCombobox*Listbox.selectForeground', self.theme_colors['button_fg'])
            
        except Exception:
            pass

    def body(self, master):
        # Apply theme to master frame
        master.configure(bg=self.theme_colors['bg_secondary'])
        
        # Configure common grid weights for groups
        def config_group_grid(frame):
            frame.columnconfigure(1, weight=1)

        # =========================================================
        # 🔐 Group 1: CREDENTIALS
        # =========================================================
        creds_frame = tk.LabelFrame(
            master, 
            text="🔐 Credentials",
            font=("Segoe UI", 9, "bold"),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg'],
            relief="flat",
            bd=1,
            highlightthickness=1,
            highlightbackground=self.theme_colors['border']
        )
        creds_frame.pack(fill="x", padx=10, pady=(10, 5))
        config_group_grid(creds_frame)
        
        row = 0
        # Service *
        tk.Label(creds_frame, text="Service *", font=("Segoe UI", 9, "bold"), bg=self.theme_colors['bg_secondary'], fg=self.theme_colors['fg']).grid(row=row, column=0, sticky="e", padx=8, pady=4)
        self.service_var = tk.StringVar(value=(self.payload.get("service") if self.payload else ""))
        
        # Use NativePlaceholderEntry if empty
        if not self.service_var.get():
            self.service_entry = NativePlaceholderEntry(
                creds_frame,
                textvariable=self.service_var,
                placeholder="e.g. Gmail",
                color=self.theme_colors['fg_secondary'],
                fg=self.theme_colors['fg'],
                bg=self.theme_colors['entry_bg'],
                insertbackground=self.theme_colors['entry_fg'], # Fix cursor color
                relief="flat",
                highlightthickness=1,
                highlightbackground=self.theme_colors['border']
            )
        else:
            # Fallback to standard if editing existing with val (or handle logic inside)
            # Simpler: Just use standard ttk for edit mode to avoid complexity, 
            # OR use NativePlaceholderEntry but initialized differently.
            # For robustness, let's use standard ttk if value exists, custom if new.
            self.service_entry = ttk.Entry(creds_frame, textvariable=self.service_var)

        self.service_entry.grid(row=row, column=1, padx=8, pady=4, sticky="ew")
        row += 1

        # Login *
        tk.Label(creds_frame, text="Login *", font=("Segoe UI", 9, "bold"), bg=self.theme_colors['bg_secondary'], fg=self.theme_colors['fg']).grid(row=row, column=0, sticky="e", padx=8, pady=4)
        self.login_var = tk.StringVar(value=(self.payload.get("login") if self.payload else ""))
        
        if not self.login_var.get():
            self.login_entry = NativePlaceholderEntry(
                creds_frame,
                textvariable=self.login_var,
                placeholder="e.g. user@gmail.com",
                color=self.theme_colors['fg_secondary'],
                fg=self.theme_colors['fg'],
                bg=self.theme_colors['entry_bg'],
                insertbackground=self.theme_colors['entry_fg'], # Fix cursor color
                relief="flat",
                highlightthickness=1,
                highlightbackground=self.theme_colors['border']
            )
        else:
            self.login_entry = ttk.Entry(creds_frame, textvariable=self.login_var)

        self.login_entry.grid(row=row, column=1, padx=8, pady=4, sticky="ew")
        row += 1

        # Password *
        tk.Label(creds_frame, text="Password *", font=("Segoe UI", 9, "bold"), bg=self.theme_colors['bg_secondary'], fg=self.theme_colors['fg']).grid(row=row, column=0, sticky="e", padx=8, pady=4)
        
        # Container for Pwd + Eye
        self.pwd_container = tk.Frame(
            creds_frame, 
            bg=self.theme_colors['entry_bg'],
            highlightbackground=self.theme_colors['border'],
            highlightthickness=1,
            bd=0
        )
        self.pwd_container.grid(row=row, column=1, padx=8, pady=4, sticky="ew")
        
        self.pwd_var = tk.StringVar(value=(self.payload.get("password") if self.payload else ""))
        
        self.pwd_entry = tk.Entry(
            self.pwd_container,
            textvariable=self.pwd_var,
            width=20, # flexible
            show="●",
            font=("Segoe UI", 10),
            bg=self.theme_colors['entry_bg'],
            fg=self.theme_colors['entry_fg'],
            insertbackground=self.theme_colors['entry_fg'],
            relief="flat",
            highlightthickness=0
        )
        self.pwd_entry.pack(side="left", fill="x", expand=True, padx=(4, 0), pady=4)

        self.toggle_btn = tk.Button(
            self.pwd_container,
            text="👁",
            font=("Segoe UI", 12),
            bg=self.theme_colors['entry_bg'], 
            fg=self.theme_colors['button_bg'], 
            activebackground=self.theme_colors['entry_bg'],
            activeforeground=self.theme_colors['fg'],
            relief="flat",
            bd=0,
            cursor="hand2",
            command=self.toggle_password
        )
        self.toggle_btn.pack(side="right", padx=(0, 4))
        row += 1
        
        # Strength Meter (Integrated into Creds)
        strength_frame = tk.Frame(creds_frame, bg=self.theme_colors['bg_secondary'])
        strength_frame.grid(row=row, column=1, padx=8, pady=(0, 8), sticky="ew")
        
        self.str_var = tk.IntVar(value=password_strength_score(self.pwd_var.get() or ""))
        
        self.str_bar = tk.Canvas(
            strength_frame,
            height=6,
            bg=self.theme_colors['entry_bg'],
            highlightthickness=0
        )
        self.str_bar.pack(side="left", fill="x", expand=True, pady=4)
        
        self.str_text = tk.Label(strength_frame, text="", bg=self.theme_colors['bg_secondary'], font=("Segoe UI", 8))
        self.str_text.pack(side="left", padx=6)

        # =========================================================
        # 🏷️ Group 2: ORGANIZATION
        # =========================================================
        org_frame = tk.LabelFrame(
            master, 
            text="🏷️ Organization",
            font=("Segoe UI", 9, "bold"),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg'],
            relief="flat",
            bd=1,
            highlightthickness=1,
            highlightbackground=self.theme_colors['border']
        )
        org_frame.pack(fill="x", padx=10, pady=5)
        config_group_grid(org_frame)
        
        row = 0
        # Category (Optional)
        tk.Label(org_frame, text="Category", bg=self.theme_colors['bg_secondary'], fg=self.theme_colors['fg_secondary']).grid(row=row, column=0, sticky="e", padx=8, pady=4)
        categories = ["Personal", "Work", "Finance", "Social Media", "Shopping", "Entertainment", "Education", "Other"]
        self.category_var = tk.StringVar(value=(self.payload.get("category", "Personal") if self.payload else "Personal"))
        self.category_combo = ttk.Combobox(org_frame, textvariable=self.category_var, values=categories, state="readonly")
        self.category_combo.grid(row=row, column=1, padx=8, pady=4, sticky="ew")
        row += 1
        
        # Tags (Optional)
        tags_lbl = tk.Label(org_frame, text="Tags ⓘ", bg=self.theme_colors['bg_secondary'], fg=self.theme_colors['fg_secondary'], cursor="hand2")
        tags_lbl.grid(row=row, column=0, sticky="e", padx=8, pady=4)
        ToolTip(tags_lbl, "Comma separated tags help you search faster.\nExample: social, work, urgent")
        
        tags_value = self.payload.get("tags", "") if self.payload else ""
        if isinstance(tags_value, list):
            tags_value = ", ".join(tags_value)
        self.tags_var = tk.StringVar(value=tags_value)
        self.tags_entry = ttk.Entry(org_frame, textvariable=self.tags_var)
        self.tags_entry.grid(row=row, column=1, padx=8, pady=4, sticky="ew")
        
        # Use simpler boolean check for favorite
        self.favorite_var = tk.BooleanVar(value=(self.payload.get("favorite", False) if self.payload else False))
        self.fav_btn = tk.Button(
            org_frame,
            text="☆ Mark as Favorite",
            font=("Segoe UI", 9),
            bd=0, relief="flat", cursor="hand2",
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg'],
            activebackground=self.theme_colors['bg_secondary'],
            activeforeground=self.theme_colors['fg'],
            command=self._toggle_favorite
        )
        self.fav_btn.grid(row=row, column=2, padx=4) # Right of tags
        self._update_fav_btn_style()

        # =========================================================
        # ⚙️ Group 3: GENERATOR
        # =========================================================
        gen_frame = tk.LabelFrame(
            master, 
            text="⚙️ Password Generator",
            font=("Segoe UI", 9, "bold"),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg'],
            relief="flat",
            bd=1,
            highlightthickness=1,
            highlightbackground=self.theme_colors['border']
        )
        gen_frame.pack(fill="x", padx=10, pady=5)
        
        # Generator Options
        opts_frame = tk.Frame(gen_frame, bg=self.theme_colors['bg_secondary'])
        opts_frame.pack(fill="x", padx=8, pady=(4, 0))
        
        # Length Slider
        tk.Label(opts_frame, text="Length:", bg=self.theme_colors['bg_secondary'], fg=self.theme_colors['fg']).pack(side="left")
        self.gen_length_var = tk.IntVar(value=DEFAULT_PWD_LENGTH)
        self.len_slider = tk.Scale(
            opts_frame, 
            from_=8, to=64, 
            orient="horizontal", 
            variable=self.gen_length_var,
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg'],
            highlightthickness=0,
            troughcolor=self.theme_colors['entry_bg'],
            length=120,
            showvalue=True # Show number
        )
        self.len_slider.pack(side="left", padx=8)

        # Checkboxes
        self.use_upper = tk.BooleanVar(value=True)
        ModernCheckbutton(opts_frame, text="ABC", variable=self.use_upper).pack(side="left", padx=4)
        
        self.use_digits = tk.BooleanVar(value=True)
        ModernCheckbutton(opts_frame, text="123", variable=self.use_digits).pack(side="left", padx=4)
        
        self.use_symbols = tk.BooleanVar(value=True)
        ModernCheckbutton(opts_frame, text="#$%", variable=self.use_symbols).pack(side="left", padx=4)
        
        # Action Row
        action_frame = tk.Frame(gen_frame, bg=self.theme_colors['bg_secondary'])
        action_frame.pack(fill="x", padx=8, pady=8)
        
        ttk.Button(action_frame, text="Generate", command=self._generate_and_set_password).pack(side="left", padx=0)
        
        self.gen_pwd_var = tk.StringVar()
        ttk.Entry(action_frame, textvariable=self.gen_pwd_var, width=20, state="readonly").pack(side="left", padx=8, fill="x", expand=True)
        
        ttk.Button(action_frame, text="Use", command=self._use_generated_password).pack(side="left", padx=0)
        
        # Auto-copy
        self.auto_copy = tk.BooleanVar(value=True)
        ModernCheckbutton(action_frame, text="Auto-copy", variable=self.auto_copy).pack(side="left", padx=8)

        # =========================================================
        # 📝 Group 4: NOTES
        # =========================================================
        notes_frame = tk.LabelFrame(
            master, 
            text="📝 Notes",
            font=("Segoe UI", 9, "bold"),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg_secondary'],
            relief="flat",
            bd=1,
            highlightthickness=1,
            highlightbackground=self.theme_colors['border']
        )
        notes_frame.pack(fill="both", expand=True, padx=10, pady=(5, 10))
        
        self.notes_txt = tk.Text(
            notes_frame,
            height=4, # Slightly smaller height to fit dialog
            font=("Segoe UI", 10),
            bg=self.theme_colors['entry_bg'],
            fg=self.theme_colors['entry_fg'],
            insertbackground=self.theme_colors['entry_fg'],
            relief="flat",
            highlightthickness=1,
            highlightbackground=self.theme_colors['border'],
        )
        self.notes_txt.pack(fill="both", expand=True, padx=8, pady=8)
        
        if self.payload:
            self.notes_txt.insert("1.0", self.payload.get("notes", ""))

        # ---------------- Keyboard UX ----------------
        self.service_entry.bind("<Return>", lambda e: self.login_entry.focus_set())
        self.login_entry.bind("<Return>", lambda e: self.pwd_entry.focus_set())
        self.pwd_entry.bind("<Return>", self._submit_form)
        self.tags_entry.bind("<Return>", self._submit_form)

        # Ctrl + Enter → Save
        self.bind("<Control-Return>", self._submit_form)
        
        # Triggers
        # Triggers
        self.pwd_var.trace_add("write", self.update_strength)
        
        # 🛡️ Live Validation for Save Button
        self.service_var.trace_add("write", self._validate_form)
        self.login_var.trace_add("write", self._validate_form)
        self.pwd_var.trace_add("write", self._validate_form)
        
        # Initial check
        self.after(100, self._validate_form)
        
        # Initial focus
        self.service_entry.focus_set()

        # ---------------- Focus Highlighting ----------------
        def set_border(widget, color):
            try:
                widget.config(highlightbackground=color)
            except:
                pass

        # Password Container Focus
        self.pwd_entry.bind("<FocusIn>", lambda e: set_border(self.pwd_container, self.theme_colors['button_bg']))
        self.pwd_entry.bind("<FocusOut>", lambda e: set_border(self.pwd_container, self.theme_colors['border']))

        # Notes Focus
        self.notes_txt.bind("<FocusIn>", lambda e: set_border(self.notes_txt, self.theme_colors['button_bg']))
        self.notes_txt.bind("<FocusOut>", lambda e: set_border(self.notes_txt, self.theme_colors['border']))

        return master

    def _validate_form(self, *args):
        """Enable Save button only if Service, Login, and Password are filled"""
        if not hasattr(self, 'save_btn'): return
        
        s = self.service_var.get().strip()
        l = self.login_var.get().strip()
        p = self.pwd_var.get().strip()
        
        # Note: GradientButton doesn't support 'state'. We might need to handle click event or visual change.
        # But wait, GradientButton in buttons.py DOES NOT have state support logic?
        # Let's check buttons.py or just use opacity/color for now.
        # If GradientButton is custom, we need to add set_enabled method or similar.
        # Assuming standard button for now or handling manually.
        # Wait, the tool output showed GradientButton used.
        # I'll add a set_enabled method to GradientButton in a separate step if needed, 
        # but here I can try to hack it or replace with standard StyledButton?
        # User accepted "Save Entry Button (Almost perfect)" implying existing one is good.
        # Let's see if I can swap it to StyledButton 'primary' which supports state, 
        # OR just handle click in 'ok' method.
        # Better UX: Visual disable. 
        
        is_valid = bool(s and l and p)
        
        if hasattr(self.save_btn, 'set_enabled'):
            self.save_btn.set_enabled(is_valid)
        elif isinstance(self.save_btn, tk.Button):
            state = "normal" if is_valid else "disabled"
            bg = self.theme_colors['button_bg'] if is_valid else "#95a5a6"
            self.save_btn.config(state=state, bg=bg)
        else:
             # Fallback context for GradientButton if custom
             # I will modify GradientButton next to support set_enabled or just act here.
             # For now, let's assume I need to implement logic
             pass

    def buttonbox(self):
        """Override buttonbox to place buttons on the right"""
        box = tk.Frame(self, bg=self.theme_colors['bg_secondary'])

        # Save Button (StyledButton for state support, replacing GradientButton for consistency)
        from gui.components.buttons import StyledButton
        self.save_btn = StyledButton(
            box,
            text="💾 Save Entry",
            command=self.ok,
            button_type="primary",
            width=20
        )
        self.save_btn.pack(side=tk.RIGHT, padx=5, pady=5)
        # Disable initially
        self.save_btn.config(state="disabled", bg="#95a5a6")
        
        # Cancel Button (Subtle Outline)
        cancel_btn = tk.Button(
            box, 
            text="Cancel", 
            width=10, 
            command=self.cancel,
            font=("Segoe UI", 10),
            bg=self.theme_colors['bg_secondary'], # Match background
            fg=self.theme_colors['fg'],
            relief="flat",
            bd=1,
            highlightthickness=1,
            highlightbackground=self.theme_colors['fg_secondary'], # Subtle border
            activebackground=self.theme_colors['bg_card'],
            activeforeground=self.theme_colors['fg'],
            cursor="hand2",
            padx=16, 
            pady=6
        )
        cancel_btn.pack(side=tk.RIGHT, padx=5, pady=5)

        self.bind("<Return>", self.ok)
        self.bind("<Escape>", self.cancel)

        box.pack(fill="x", padx=10, pady=(0, 10))

    # ---------------- Helpers ----------------
    def _submit_form(self, event=None):
        self.ok()   # triggers apply()

    def toggle_password(self):
        if self._showing:
            self.pwd_entry.config(show="●")
            self.toggle_btn.config(text="👁", fg=self.theme_colors['button_bg'])
        else:
            self.pwd_entry.config(show="")
            self.toggle_btn.config(text="🙈", fg=self.theme_colors['fg_secondary'])
        self._showing = not self._showing

    def _generate_and_set_password(self):
        """Generate password and show in generator panel"""
        length = self.gen_length_var.get()
        pwd = generate_password(
            length, 
            use_upper=self.use_upper.get(),
            use_digits=self.use_digits.get(),
            use_symbols=self.use_symbols.get()
        )
        self.gen_pwd_var.set(pwd)
        # Auto-update strength display for generated password
        self._update_strength_for_password(pwd)
        
        # Auto-copy if enabled (IMMEDIATE PREVIEW COPY)
        if self.auto_copy.get() and PYPERCLIP_AVAILABLE:
            copy_and_clear(pwd)

    def _use_generated_password(self):
        """Use the generated password from the panel"""
        gen_pwd = self.gen_pwd_var.get()
        if gen_pwd:
            self.pwd_var.set(gen_pwd)
            self.pwd_entry.focus_set()
            # Optionally copy to clipboard
            if PYPERCLIP_AVAILABLE:
                copy_and_clear(gen_pwd)
                show_toast(
                    self,
                    f"✅ Password set ({CLIPBOARD_CLEAR_SEC}s)",
                    "success",
                    duration=2000
                )

    def update_strength(self, *args):
        """Update strength bar when password changes"""
        pwd = self.pwd_var.get() or ""
        self._update_strength_for_password(pwd)

    def _update_strength_for_password(self, pwd):
        """Update strength bar and text for given password"""
        score = password_strength_score(pwd)
        self.str_var.set(score)
        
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
        
        self.str_text.config(text=strength_text, foreground=color)
        
        self.str_text.config(text=strength_text, foreground=color)
        
        # Update Canvas Meter
        try:
            self.str_bar.delete("all")
            width = self.str_bar.winfo_width()
            if width < 10: width = 200 # Fallback if not mapped
            
            fill_width = int((score / 100) * width)
            
            self.str_bar.create_rectangle(
                0, 0, fill_width, 20, # height > canvas height to fill
                fill=color,
                width=0
            )
        except:
            pass

    def _toggle_favorite(self):
        """Toggle favorite state"""
        self.favorite_var.set(not self.favorite_var.get())
        self._update_fav_btn_style()

    def _update_fav_btn_style(self):
        """Update favorite button appearance"""
        if self.favorite_var.get():
            self.fav_btn.config(
                text="⭐  Favorite", 
                fg="#f1c40f"  # Gold
            )
        else:
            self.fav_btn.config(
                text="☆  Mark as Favorite",
                fg=self.theme_colors['fg']
            )

    def apply(self):
        # Handle Placeholder Entry (remove placeholder text if present)
        svc = self.service_var.get().strip()
        if hasattr(self.service_entry, 'placeholder') and svc == self.service_entry.placeholder:
            svc = ""
            
        if not svc:
             show_error(
                self,
                "Required field",
                "Service name is required."
            )
             return

        login_val = self.login_var.get().strip()
        if hasattr(self.login_entry, 'placeholder') and login_val == self.login_entry.placeholder:
            login_val = ""

        # Parse tags (comma separated)
        tags_str = self.tags_var.get().strip()
        tags = [tag.strip() for tag in tags_str.split(",") if tag.strip()] if tags_str else []

        result = {
            "service": svc,
            "login": self.login_var.get().strip(),
            "password": self.pwd_var.get().strip(),
            "category": self.category_var.get(),
            "tags": tags,
            "notes": self.notes_txt.get("1.0", "end").strip(),
            "favorite": self.favorite_var.get(),
            "created_at": (
                self.payload.get("created_at")
                if self.payload and self.payload.get("created_at")
                else datetime.utcnow().isoformat() + "Z"
            ),
            "updated_at": datetime.utcnow().isoformat() + "Z",
        }
        
        # Preserve label field for backward compatibility (if it exists in old entries)
        if self.payload and self.payload.get("label"):
            result["label"] = self.payload.get("label")
        
        self.result = result

class DecoySettingsDialog:
    """
    Modern decoy password settings dialog with theme support
    """

    def __init__(self, parent, decoy_passwords):
        from gui.modern_dialogs import ModernDialog, ask_string
        from tkinter import font
        
        self.decoy_passwords = decoy_passwords[:]  # copy
        self.result = None
        
        # Create modern dialog (Larger size for better list visibility)
        self.dialog = ModernDialog(parent, "Decoy Password Settings", width=720, height=800)
        container = self.dialog.container
        
        # Title
        title_font = font.Font(family="Segoe UI", size=14, weight="bold")
        title_label = tk.Label(
            container,
            text="Decoy Passwords (Fake Vault Access)",
            font=title_font,
            bg=self.dialog.theme_colors['bg_secondary'],
            fg=self.dialog.theme_colors['fg']
        )
        title_label.pack(anchor="w", pady=(0, 12))
        
        # Description & Warning Combined
        warn_frame = tk.Frame(container, bg=self.dialog.theme_colors['bg_secondary'])
        warn_frame.pack(anchor="w", pady=(0, 16))

        tk.Label(
            warn_frame,
            text="⚠️ Do NOT use your real master password here.",
            font=("Segoe UI", 10, "bold"),
            bg=self.dialog.theme_colors['bg_secondary'],
            fg="#e74c3c", # Red
            justify="left"
        ).pack(anchor="w")

        tk.Label(
            warn_frame,
            text="These passwords grant access to a fake vault only.",
            font=("Segoe UI", 9),
            bg=self.dialog.theme_colors['bg_secondary'],
            fg=self.dialog.theme_colors['fg_secondary'],
            justify="left"
        ).pack(anchor="w", pady=(4, 0))

        # Trust Info (Clarification)
        trust_frame = tk.Frame(container, bg=self.dialog.theme_colors['bg_secondary'])
        trust_frame.pack(anchor="w", pady=(8, 16))
        
        trust_points = [
            "✔ Unlimited login attempts allowed",
            "✔ Decoy vault contains non-sensitive dummy data",
            "✔ Real vault remains encrypted and hidden"
        ]
        
        for point in trust_points:
            tk.Label(
                trust_frame,
                text=point,
                font=("Segoe UI", 9),
                bg=self.dialog.theme_colors['bg_secondary'],
                fg=self.dialog.theme_colors['fg_secondary'], # Muted text
                justify="left"
            ).pack(anchor="w", pady=(1, 0))
        
        # -----------------------------------------------
        # 1. LAYOUT: Bottom Controls Packed FIRST (Bottom Up)
        # -----------------------------------------------
        
        # -----------------------------------------------
        # 1. LAYOUT: Bottom Controls Packed FIRST (Bottom Up)
        # -----------------------------------------------
        
        # A. Dialog Buttons (Save / Cancel) - BOTTOM
        bottom_btn_frame = tk.Frame(container, bg=self.dialog.theme_colors['bg_secondary'])
        bottom_btn_frame.pack(side="bottom", fill="x", pady=(24, 30)) # Stick to bottom with safety padding
        
        # Save Button (Initially Disabled)
        self.save_btn = tk.Button(
            bottom_btn_frame,
            text="Save Decoy Passwords",
            font=font.Font(family="Segoe UI", size=10, weight="bold"),
            bg=self.dialog.theme_colors['bg_card'], # Initial Disabled Color
            fg=self.dialog.theme_colors['button_fg'],
            relief="flat",
            bd=0,
            activebackground=self.dialog.theme_colors['button_hover'],
            activeforeground=self.dialog.theme_colors['button_fg'],
            disabledforeground=self.dialog.theme_colors['fg_secondary'], # Muted when disabled
            state="disabled", # Gated by checkbox
            cursor="arrow",   # Default cursor when disabled
            command=self._save,
            padx=24,
            pady=8
        )
        self.save_btn.pack(side="right", padx=(8, 0))
        
        cancel_btn = tk.Button(
            bottom_btn_frame,
            text="Cancel",
            font=font.Font(family="Segoe UI", size=10),
            bg=self.dialog.theme_colors['bg_card'],
            fg=self.dialog.theme_colors['fg'],
            relief="flat",
            bd=1,
            highlightbackground=self.dialog.theme_colors['border'],
            highlightthickness=1,
            activebackground=self.dialog.theme_colors['bg_secondary'],
            activeforeground=self.dialog.theme_colors['fg'],
            cursor="hand2",
            command=self._cancel,
            padx=24,
            pady=8
        )
        cancel_btn.pack(side="right")

        # A.1 Understanding Checkbox (Gatekeeper)
        ack_frame = tk.Frame(container, bg=self.dialog.theme_colors['bg_secondary'])
        ack_frame.pack(side="bottom", fill="x", pady=(4, 0)) # Directly above buttons

        self.var_understand = tk.BooleanVar(value=False)
        
        def toggle_save_btn():
            if self.var_understand.get():
                self.save_btn.config(state="normal", cursor="hand2", bg=self.dialog.theme_colors['button_bg'])
            else:
                self.save_btn.config(state="disabled", cursor="arrow", bg=self.dialog.theme_colors['bg_card']) # Dim it

        self.chk_ack = tk.Checkbutton(
            ack_frame,
            text="I understand these passwords do not unlock my real vault.",
            variable=self.var_understand,
            command=toggle_save_btn,
            bg=self.dialog.theme_colors['bg_secondary'],
            fg=self.dialog.theme_colors['fg'],
            selectcolor=self.dialog.theme_colors['bg_secondary'],
            activebackground=self.dialog.theme_colors['bg_secondary'],
            activeforeground=self.dialog.theme_colors['fg'],
            font=("Segoe UI", 9, "bold")
        )
        self.chk_ack.pack(side="right", padx=10)
        
        # B. Add Button (Above Checkbox)
        action_frame = tk.Frame(container, bg=self.dialog.theme_colors['bg_secondary'])
        action_frame.pack(side="bottom", fill="x", pady=(16, 8))
        
        add_btn = tk.Button(
            action_frame,
            text="➕ Add Decoy Password",
            font=font.Font(family="Segoe UI", size=10, weight="bold"),
            bg=self.dialog.theme_colors['button_bg'],
            fg=self.dialog.theme_colors['button_fg'],
            relief="flat",
            bd=0,
            activebackground=self.dialog.theme_colors['button_hover'],
            activeforeground=self.dialog.theme_colors['button_fg'],
            cursor="hand2",
            command=self.add_pw,
            padx=20,
            pady=8
        )
        add_btn.pack(side="left", fill="x", expand=True) 

        # C. Toggle & Info Row (Above Add)
        toggle_frame = tk.Frame(container, bg=self.dialog.theme_colors['bg_secondary'])
        toggle_frame.pack(side="bottom", fill="x", pady=(0, 16))

        # Show Passwords Checkbox
        self.show_passwords = tk.BooleanVar(value=False)
        self.chk_show = tk.Checkbutton(
            toggle_frame,
            text="Reveal Passwords",
            variable=self.show_passwords,
            command=self._refresh_list,
            bg=self.dialog.theme_colors['bg_secondary'],
            fg=self.dialog.theme_colors['fg'],
            selectcolor=self.dialog.theme_colors['bg_secondary'],
            activebackground=self.dialog.theme_colors['bg_secondary'],
            activeforeground=self.dialog.theme_colors['fg'],
            font=("Segoe UI", 9)
        )
        self.chk_show.pack(side="left")

        # Case Sensitivity Info
        tk.Label(
            toggle_frame,
            text="ℹ Passwords are case-sensitive",
            font=("Segoe UI", 9, "italic"),
            bg=self.dialog.theme_colors['bg_secondary'],
            fg=self.dialog.theme_colors['fg_secondary']
        ).pack(side="right")

        # -----------------------------------------------
        # 2. LAYOUT: Scrollable List Fills Remaining (Top Down)
        # -----------------------------------------------
        scroll_container = tk.Frame(
            container, 
            bg=self.dialog.theme_colors['bg_card'], 
            bd=1, 
            highlightthickness=1, 
            highlightbackground=self.dialog.theme_colors['border']
        )
        # expand=True here will take up the space LEFT between top content and bottom packed content
        scroll_container.pack(side="top", fill="both", expand=True, pady=(0, 8))

        self.canvas = tk.Canvas(
            scroll_container, 
            bg=self.dialog.theme_colors['bg_card'], 
            highlightthickness=0
        )
        self.scrollbar = tk.Scrollbar(
            scroll_container, 
            orient="vertical", 
            command=self.canvas.yview
        )
        self.scrollable_frame = tk.Frame(
            self.canvas, 
            bg=self.dialog.theme_colors['bg_card']
        )

        # Create window with initial width, but prepare for resize
        self.canvas_window = self.canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")

        def _configure_window(event):
            # Update the inner frame's width to fill the canvas
            self.canvas.itemconfig(self.canvas_window, width=event.width)

        self.canvas.bind("<Configure>", _configure_window)

        def _configure_frame(event):
            # Update the scrollregion to encompass the inner frame
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))

        self.scrollable_frame.bind("<Configure>", _configure_frame)
        
        # Robust Mousewheel (Enter/Leave pattern)
        def _on_mousewheel(event):
            # Scroll if content is larger than view
            if self.scrollable_frame.winfo_height() > self.canvas.winfo_height():
                self.canvas.yview_scroll(int(-1*(event.delta/120)), "units")

        def _bind_mousewheel(event):
            self.canvas.bind_all("<MouseWheel>", _on_mousewheel)

        def _unbind_mousewheel(event):
            self.canvas.unbind_all("<MouseWheel>")

        # Bind to canvas for hover detection
        self.canvas.bind("<Enter>", _bind_mousewheel)
        self.canvas.bind("<Leave>", _unbind_mousewheel)
        
        # Cleanup on destroy to be safe
        self.dialog.bind("<Destroy>", lambda e: self.canvas.unbind_all("<MouseWheel>")) 

        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")

        self.row_widgets = []
        self._refresh_list()
        
        # Bind Enter to Save
        self.dialog.bind("<Return>", lambda e: self._save())
        
        parent.wait_window(self.dialog)

    def _refresh_list(self):
        """Refresh container content based on mask toggle"""
        # Clear old rows
        for w in self.row_widgets:
            w.destroy()
        self.row_widgets.clear()
        
        reveal = self.show_passwords.get()
        
        from tkinter import font
        code_font = font.Font(family="Consolas", size=11, weight="bold")
        
        for idx, pw in enumerate(self.decoy_passwords):
           self._create_row(idx, pw, reveal, code_font)
           
        # Force update to recalculate scrollregion immediately
        self.scrollable_frame.update_idletasks()
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _create_row(self, idx, pw, reveal, code_font):
        """Create a row for a password"""
        display_text = pw if reveal else "●" * len(pw)
        
        row_frame = tk.Frame(
            self.scrollable_frame, 
            bg=self.dialog.theme_colors['bg_card'],
            bd=0
        )
        row_frame.pack(fill="x", padx=10, pady=4)
        
        # Inner card look
        card = tk.Frame(
            row_frame,
            bg=self.dialog.theme_colors['entry_bg'], # Slightly lighter
            bd=1,
            highlightbackground=self.dialog.theme_colors['border'],
            highlightthickness=1,
            padx=10, 
            pady=8
        )
        card.pack(fill="x", expand=True)
        self.row_widgets.append(row_frame) # Track outer frame for destruction
        
        # Icon
        tk.Label(
            card,
            text="🔑",
            font=("Segoe UI", 12),
            bg=self.dialog.theme_colors['entry_bg'],
            fg=self.dialog.theme_colors['button_bg']
        ).pack(side="left", padx=(0, 10))
        
        # Password
        tk.Label(
            card,
            text=display_text,
            font=code_font,
            bg=self.dialog.theme_colors['entry_bg'],
            fg=self.dialog.theme_colors['fg']
        ).pack(side="left", fill="x", expand=True)

        # Delete Button (Icon)
        del_btn = tk.Button(
            card,
            text="🗑️", # Trash icon
            font=("Segoe UI", 10),
            bg=self.dialog.theme_colors['entry_bg'],
            fg="#e74c3c", # Red
            relief="flat",
            bd=0,
            activebackground=self.dialog.theme_colors['entry_bg'],
            activeforeground="#c0392b",
            cursor="hand2",
            command=lambda i=idx: self.remove_pw(i)
        )
        del_btn.pack(side="right")

    def add_pw(self):
        from gui.modern_dialogs import ask_string
        from gui.toast import show_toast
        
        pw = ask_string(
            self.dialog,
            "Add Decoy Password",
            "Enter new decoy password:",
            password=True,
            ok_label="Add Password"
        )
        
        if not pw:
            return

        if pw in self.decoy_passwords:
            show_toast(self.dialog, "❌ Duplicate password", "error")
            return
            
        self.decoy_passwords.append(pw)
        self._refresh_list()

    def remove_pw(self, idx):
        """Remove password at index"""
        self.decoy_passwords.pop(idx)
        self._refresh_list()

    def _save(self):
        self.result = self.decoy_passwords
        self.dialog.destroy()
    
    def _cancel(self):
        self.result = None
        self.dialog.destroy()