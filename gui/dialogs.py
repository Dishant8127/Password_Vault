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

    def __init__(self, parent, title="Master Password"):
        from gui.modern_dialogs import ModernInputDialog
        
        self.result = None
        dlg = ModernInputDialog(parent, title, "Enter your master password:", password=True)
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
        
        row = 0
        
        # ---------------- Service ----------------
        ttk.Label(master, text="Service:").grid(row=row, column=0, sticky="e", padx=6, pady=4)
        self.service_var = tk.StringVar(
            value=(self.payload.get("service") if self.payload else "")
        )
        self.service_entry = ttk.Entry(master, textvariable=self.service_var, width=40)
        self.service_entry.grid(row=row, column=1, padx=6, pady=4, columnspan=3, sticky="ew")
        row += 1

        # ---------------- Username/Email ----------------
        ttk.Label(master, text="Login:").grid(row=row, column=0, sticky="e", padx=6, pady=4)
        self.login_var = tk.StringVar(
            value=(self.payload.get("login") if self.payload else "")
        )
        self.login_entry = ttk.Entry(master, textvariable=self.login_var, width=40)
        self.login_entry.grid(row=row, column=1, padx=6, pady=4, columnspan=3, sticky="ew")
        row += 1

        # ---------------- Password Section ----------------
        ttk.Label(master, text="Password:").grid(row=row, column=0, sticky="e", padx=6, pady=4)
        
        # Container frame acts as the "Entry Box" with border
        self.pwd_container = tk.Frame(
            master, 
            bg=self.theme_colors['entry_bg'],
            highlightbackground=self.theme_colors['border'],
            highlightthickness=1,
            bd=0
        )
        self.pwd_container.grid(row=row, column=1, padx=6, pady=4, columnspan=3, sticky="ew")
        
        self.pwd_var = tk.StringVar(
            value=(self.payload.get("password") if self.payload else "")
        )
        
        # Borderless Entry inside container
        self.pwd_entry = tk.Entry(
            self.pwd_container,
            textvariable=self.pwd_var,
            width=30,
            show="●",
            font=("Segoe UI", 10),
            bg=self.theme_colors['entry_bg'],
            fg=self.theme_colors['entry_fg'],
            insertbackground=self.theme_colors['entry_fg'],
            relief="flat",
            highlightthickness=0
        )
        self.pwd_entry.pack(side="left", fill="x", expand=True, padx=(4, 0), pady=4)

        # Flat Eye Button inside container
        self.toggle_btn = tk.Button(
            self.pwd_container,
            text="👁",
            font=("Segoe UI", 12),
            bg=self.theme_colors['entry_bg'], # Match entry bg
            fg=self.theme_colors['button_bg'], # Accent color
            activebackground=self.theme_colors['entry_bg'],
            activeforeground=self.theme_colors['fg'],
            relief="flat",
            bd=0,
            cursor="hand2",
            command=self.toggle_password
        )
        self.toggle_btn.pack(side="right", padx=(0, 4))
        row += 1

        # ---------------- Strength Bar (Live) ----------------
        strength_frame = ttk.Frame(master)
        strength_frame.grid(row=row, column=1, padx=6, pady=4, columnspan=3, sticky="ew")
        
        self.str_var = tk.IntVar(
            value=password_strength_score(self.pwd_var.get() or "")
        )
        self.str_label = ttk.Label(strength_frame, text="Strength:")
        self.str_label.pack(side="left", padx=(0, 6))
        
        self.str_bar = ttk.Progressbar(
            strength_frame,
            orient="horizontal",
            length=200,
            mode="determinate",
            variable=self.str_var,
            maximum=100
        )
        self.str_bar.pack(side="left", fill="x", expand=True)
        
        self.str_text = ttk.Label(strength_frame, text="")
        self.str_text.pack(side="left", padx=6)
        row += 1

        # ---------------- Category ----------------
        ttk.Label(master, text="Category:").grid(row=row, column=0, sticky="e", padx=6, pady=4)
        categories = ["Personal", "Work", "Finance", "Social Media", "Shopping", "Entertainment", "Education", "Other"]
        self.category_var = tk.StringVar(
            value=(self.payload.get("category", "Personal") if self.payload else "Personal")
        )
        self.category_combo = ttk.Combobox(
            master,
            textvariable=self.category_var,
            values=categories,
            width=37,
            state="readonly"
        )
        self.category_combo.grid(row=row, column=1, padx=6, pady=4, columnspan=3, sticky="ew")
        row += 1

        # ---------------- Tags ----------------
        ttk.Label(master, text="Tags:").grid(row=row, column=0, sticky="e", padx=6, pady=4)
        tags_value = self.payload.get("tags", "") if self.payload else ""
        if isinstance(tags_value, list):
            tags_value = ", ".join(tags_value)
        self.tags_var = tk.StringVar(value=tags_value)
        self.tags_entry = ttk.Entry(
            master,
            textvariable=self.tags_var,
            width=40
        )
        self.tags_entry.grid(row=row, column=1, padx=6, pady=4, columnspan=3, sticky="ew")
        ttk.Label(
            master,
            text="(comma separated)",
            font=("TkDefaultFont", 8)
        ).grid(row=row, column=4, sticky="w", padx=2)
        row += 1

        # ---------------- Password Generator Panel ----------------
        gen_sep = ttk.Separator(master, orient="horizontal")
        gen_sep.grid(row=row, column=0, columnspan=4, sticky="ew", padx=6, pady=8)
        row += 1

        gen_label = ttk.Label(master, text="🔑 Generate Password", font=("TkDefaultFont", 9, "bold"))
        gen_label.grid(row=row, column=0, columnspan=4, sticky="w", padx=6, pady=4)
        row += 1

        gen_frame = ttk.Frame(master)
        gen_frame.grid(row=row, column=0, columnspan=4, padx=6, pady=4, sticky="ew")
        
        ttk.Label(gen_frame, text="Length:").pack(side="left", padx=4)
        self.gen_length_var = tk.IntVar(value=DEFAULT_PWD_LENGTH)
        gen_length_spin = ttk.Spinbox(
            gen_frame,
            from_=8,
            to=64,
            textvariable=self.gen_length_var,
            width=8
        )
        gen_length_spin.pack(side="left", padx=4)
        
        gen_btn = ttk.Button(
            gen_frame,
            text="Generate",
            command=self._generate_and_set_password
        )
        gen_btn.pack(side="left", padx=8)
        
        self.gen_pwd_var = tk.StringVar()
        gen_pwd_entry = ttk.Entry(
            gen_frame,
            textvariable=self.gen_pwd_var,
            width=25,
            state="readonly"
        )
        gen_pwd_entry.pack(side="left", padx=4, fill="x", expand=True)
        
        gen_copy_btn = ttk.Button(
            gen_frame,
            text="Use",
            command=self._use_generated_password
        )
        gen_copy_btn.pack(side="left", padx=4)
        row += 1

        # ---------------- Favorite ----------------
        self.favorite_var = tk.BooleanVar(
            value=(self.payload.get("favorite", False) if self.payload else False)
        )
        self.fav_btn = tk.Button(
            master,
            text="☆ Mark as Favorite",
            font=("Segoe UI", 10),
            bd=0,
            relief="flat",
            cursor="hand2",
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg'],
            activebackground=self.theme_colors['bg_secondary'],
            activeforeground=self.theme_colors['fg'],
            command=self._toggle_favorite
        )
        self.fav_btn.grid(row=row, column=1, sticky="w", padx=6, pady=4)
        self._update_fav_btn_style()
        row += 1

        # ---------------- Notes ----------------
        ttk.Label(master, text="Notes:").grid(row=row, column=0, sticky="ne", padx=6, pady=4)
        self.notes_txt = tk.Text(
            master,
            width=50,
            height=6,
            font=("Segoe UI", 10),
            bg=self.theme_colors['entry_bg'],
            fg=self.theme_colors['entry_fg'],
            insertbackground=self.theme_colors['entry_fg'],
            selectbackground=self.theme_colors['button_bg'],
            selectforeground=self.theme_colors['button_fg'],
            relief="flat",
            highlightthickness=1,
            highlightbackground=self.theme_colors['border'],
            highlightcolor=self.theme_colors['button_bg']
        )
        self.notes_txt.grid(row=row, column=1, padx=6, pady=4, columnspan=3, sticky="ew")
        
        if self.payload:
            self.notes_txt.insert("1.0", self.payload.get("notes", ""))
        row += 1

        # Configure column weights
        master.columnconfigure(1, weight=1)
        
        # Make dialog fixed size
        self.after(100, lambda: self.resizable(False, False))

        # ---------------- Keyboard UX ----------------
        self.service_entry.bind("<Return>", lambda e: self.login_entry.focus_set())
        self.login_entry.bind("<Return>", lambda e: self.pwd_entry.focus_set())
        self.pwd_entry.bind("<Return>", self._submit_form)
        self.tags_entry.bind("<Return>", self._submit_form)

        # Ctrl + Enter → Save
        self.bind("<Control-Return>", self._submit_form)

        # Update strength dynamically
        self.pwd_var.trace_add("write", self.update_strength)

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

    def buttonbox(self):
        """Override buttonbox to place buttons on the right"""
        box = tk.Frame(self, bg=self.theme_colors['bg_secondary'])

        # Save Button (Rightmost)
        w = tk.Button(
            box, 
            text="Save", 
            width=10, 
            command=self.ok, 
            default=tk.ACTIVE,
            font=("Segoe UI", 10, "bold"),
            bg=self.theme_colors['button_bg'],
            fg=self.theme_colors['button_fg'],
            relief="flat",
            bd=0,
            activebackground=self.theme_colors['button_hover'],
            activeforeground=self.theme_colors['button_fg'],
            cursor="hand2",
            padx=16, 
            pady=6
        )
        w.pack(side=tk.RIGHT, padx=5, pady=5)
        
        # Cancel Button (Left of Save)
        w = tk.Button(
            box, 
            text="Cancel", 
            width=10, 
            command=self.cancel,
            font=("Segoe UI", 10),
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg'],
            relief="flat",
            bd=1,
            highlightthickness=1,
            highlightbackground=self.theme_colors['border'],
            activebackground=self.theme_colors['bg_secondary'],
            activeforeground=self.theme_colors['fg'],
            cursor="hand2",
            padx=16, 
            pady=6
        )
        w.pack(side=tk.RIGHT, padx=5, pady=5)

        self.bind("<Return>", self.ok)
        self.bind("<Escape>", self.cancel)

        box.pack(fill="x", padx=5, pady=5)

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
        pwd = generate_password(length)
        self.gen_pwd_var.set(pwd)
        # Auto-update strength display for generated password
        self._update_strength_for_password(pwd)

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
        
        # Update progress bar color (if possible)
        try:
            style = ttk.Style()
            style.configure(
                "TProgressbar",
                background=color,
                troughcolor="#e8e8e8"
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
        svc = self.service_var.get().strip()
        if not svc:
            show_error(
                self,
                "Required field",
                "Service name is required."
            )
            return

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
        
        # Create modern dialog
        self.dialog = ModernDialog(parent, "Decoy Password Settings", width=600, height=600)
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
        
        # Description
        desc_label = tk.Label(
            container,
            text="These passwords will open a fake vault instead of your real one.",
            font=font.Font(family="Segoe UI", size=9),
            bg=self.dialog.theme_colors['bg_secondary'],
            fg=self.dialog.theme_colors['fg_secondary'],
            wraplength=550,
            justify="left"
        )
        desc_label.pack(anchor="w", pady=(0, 16))
        
        # Listbox frame
        list_frame = tk.Frame(container, bg=self.dialog.theme_colors['bg_card'], relief="flat", bd=1, highlightbackground=self.dialog.theme_colors['border'], highlightthickness=1)
        list_frame.pack(fill="both", expand=True, pady=(0, 16))
        
        self.listbox = tk.Listbox(
            list_frame,
            width=40,
            height=8,
            bg=self.dialog.theme_colors['entry_bg'],
            fg=self.dialog.theme_colors['entry_fg'],
            selectbackground=self.dialog.theme_colors['button_bg'],
            selectforeground=self.dialog.theme_colors['button_fg'],
            borderwidth=0,
            font=font.Font(family="Segoe UI", size=10)
        )
        self.listbox.pack(fill="both", expand=True, padx=8, pady=8)

        for pw in self.decoy_passwords:
            self.listbox.insert("end", pw)

        # -----------------------------------------------
        # 1. Action Buttons (Add / Remove) - UPPER
        # -----------------------------------------------
        action_frame = tk.Frame(container, bg=self.dialog.theme_colors['bg_secondary'])
        action_frame.pack(fill="x", pady=(8, 0))
        
        add_btn = tk.Button(
            action_frame,
            text="➕ Add",
            font=font.Font(family="Segoe UI", size=10),
            bg=self.dialog.theme_colors['button_bg'],
            fg=self.dialog.theme_colors['button_fg'],
            relief="flat",
            bd=0,
            activebackground=self.dialog.theme_colors['button_hover'],
            activeforeground=self.dialog.theme_colors['button_fg'],
            cursor="hand2",
            command=self.add_pw,
            padx=16,
            pady=6
        )
        add_btn.pack(side="left", padx=(0, 8))
        
        remove_btn = tk.Button(
            action_frame,
            text="➖ Remove",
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
            command=self.remove_pw,
            padx=16,
            pady=6
        )
        remove_btn.pack(side="left")

        # -----------------------------------------------
        # 2. Dialog Buttons (Save / Cancel) - BOTTOM
        # -----------------------------------------------
        bottom_btn_frame = tk.Frame(container, bg=self.dialog.theme_colors['bg_secondary'])
        bottom_btn_frame.pack(side="bottom", fill="x", pady=(24, 30)) # Stick to bottom with safety padding
        
        save_btn = tk.Button(
            bottom_btn_frame,
            text="Save",
            font=font.Font(family="Segoe UI", size=10, weight="bold"),
            bg=self.dialog.theme_colors['button_bg'],
            fg=self.dialog.theme_colors['button_fg'],
            relief="flat",
            bd=0,
            activebackground=self.dialog.theme_colors['button_hover'],
            activeforeground=self.dialog.theme_colors['button_fg'],
            cursor="hand2",
            command=self._save,
            padx=24,
            pady=8
        )
        save_btn.pack(side="right", padx=(8, 0))
        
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
        
        # Bind Enter to Save
        self.dialog.bind("<Return>", lambda e: self._save())
        
        parent.wait_window(self.dialog)

    def add_pw(self):
        from gui.modern_dialogs import ask_string
        pw = ask_string(
            self.dialog,
            "Add Decoy Password",
            "Enter new decoy password:",
            password=True
        )
        if pw and pw not in self.decoy_passwords:
            self.decoy_passwords.append(pw)
            self.listbox.insert("end", pw)

    def remove_pw(self):
        sel = self.listbox.curselection()
        if sel:
            idx = sel[0]
            self.decoy_passwords.pop(idx)
            self.listbox.delete(idx)

    def _save(self):
        self.result = self.decoy_passwords
        self.dialog.destroy()
    
    def _cancel(self):
        self.result = None
        self.dialog.destroy()