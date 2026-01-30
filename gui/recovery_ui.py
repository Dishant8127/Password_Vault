# gui/recovery_ui.py

from gui.modern_dialogs import show_warning
from tkinter import filedialog
from gui.modern_dialogs import show_info, show_error, ask_yesno, ask_string

from core.otp import generate_recovery_codes
from core.database import save_recovery_codes, load_security_value
from core.recovery_pdf import export_recovery_codes_pdf


def regenerate_recovery_codes(self):
    """
    Regenerate OTP recovery codes securely.
    Old codes are INVALIDATED immediately.
    """

    # 🔐 Only for real vault
    if self.fake_mode:
        show_warning(
            self.root,
            "Not allowed",
            "Recovery codes are not available in decoy vault."
        )
        return

    # 🔐 2FA must be enabled
    enc_otp = load_security_value("otp_secret")
    if not enc_otp:
        show_error(
            self.root,
            "2FA Required",
            "Enable Two-Factor Authentication (OTP) first."
        )
        return

    # 🔐 Confirm master password
    pw = ask_string(
        self.root,
        "Confirm",
        "Enter master password to continue:",
        password=True,
        ok_label="Verify Password"
    )

    if pw is None:
        return  # user cancelled

    if pw != self.master_password:
        show_error(
            self.root,
            "Denied",
            "Incorrect master password."
        )
        return

    # ⚠️ Strong warning
    confirm = ask_yesno(
        self.root,
        "Warning",
        "This will INVALIDATE all existing recovery codes.\n\n"
        "Do you want to continue?",
        yes_label="Continue Anyway",
        no_label="Cancel"
    )

    if not confirm:
        return

    # � Generate & save new recovery codes
    codes = generate_recovery_codes()
    save_recovery_codes(codes)  # old codes wiped inside function

    prompt_save_recovery_codes(self, codes)


def auto_regenerate_recovery_codes(self):
    """
    Called when last recovery code is used.
    Automatically generates new codes and prompts user to save them.
    """
    # Generate & save new recovery codes
    codes = generate_recovery_codes()
    save_recovery_codes(codes)

    show_info(
        self.root,
        "New Recovery Codes",
        "Your last recovery code was used.\n\n"
        "New codes have been automatically generated for your security.\n"
        "Please save them now."
    )

    prompt_save_recovery_codes(self, codes)


import tkinter as tk
from tkinter import ttk, font
from gui.theme import get_theme, get_theme_colors, apply_title_bar_theme
from gui.modern_dialogs import show_info, show_error, ask_yesno, ask_string

class RecoveryCodesDialog(tk.Toplevel):
    """
    Strict dialog to force user to acknowledge saving recovery codes.
    """
    def __init__(self, parent, codes):
        super().__init__(parent)
        self.codes = codes
        self.result = False
        self.theme = get_theme()
        self.colors = get_theme_colors(self.theme)
        
        self.title("Backup Recovery Codes")
        self.geometry("600x680")
        self.resizable(False, False)
        self.configure(bg=self.colors['bg_secondary'])
        
        # 🐛 Fix: White Title Bar Issue
        # We must wait for window to be mapped before applying DWM attributes.
        # Hide initially
        self.attributes("-alpha", 0.0)
        
        # Modal
        self.transient(parent)
        self.grab_set()
        
        self._create_ui()
        self._center_window()
        
        # Apply Theme and Reveal safely
        def safe_reveal():
            self.update()
            apply_title_bar_theme(self, self.theme == "dark")
            self.attributes("-alpha", 1.0)
            
        self.after(50, safe_reveal)
        
    def _create_ui(self):
        # Header
        header = tk.Frame(self, bg=self.colors['bg_card'], padx=20, pady=20)
        header.pack(fill="x")
        
        tk.Label(
            header, 
            text="⚠️ IMPORTANT", 
            font=("Segoe UI", 24, "bold"), 
            bg=self.colors['bg_card'], 
            fg="#EF4444"
        ).pack(anchor="w")

        # Red Accent Line
        tk.Frame(header, bg="#EF4444", height=4).pack(fill="x", pady=(4, 0), anchor="w")
        
        tk.Label(
            header, 
            text="These codes are shown ONLY ONCE.\nSave them now to avoid losing access.", 
            font=("Segoe UI", 10), 
            bg=self.colors['bg_card'], 
            fg=self.colors['fg_secondary'],
            justify="left"
        ).pack(anchor="w", pady=(8, 0))

        # Codes Display
        content = tk.Frame(self, bg=self.colors['bg_secondary'], padx=30, pady=20)
        content.pack(fill="both", expand=True)

        self.code_frame = tk.Frame(content, bg=self.colors['bg_card'], padx=20, pady=20, relief="flat", bd=1)
        self.code_frame.pack(fill="both", expand=True)
        
        code_font = font.Font(family="Consolas", size=14, weight="bold")
        
        for i, code in enumerate(self.codes):
            row = tk.Frame(self.code_frame, bg=self.colors['bg_card'])
            row.pack(fill="x", pady=6)
            
            tk.Label(
                row, 
                text=f"{i+1}.", 
                font=("Segoe UI", 10), 
                bg=self.colors['bg_card'], 
                fg=self.colors['fg_secondary'],
                width=3
            ).pack(side="left")
            
            tk.Label(
                row, 
                text=code, 
                font=code_font, 
                bg=self.colors['bg_card'], 
                fg=self.colors['fg'],
                width=24
            ).pack(side="left")

        # Footer Actions
        footer = tk.Frame(self, bg=self.colors['bg_card'], padx=20, pady=20)
        footer.pack(fill="x")
        
        # Actions Frame
        actions_row = tk.Frame(footer, bg=self.colors['bg_card'])
        actions_row.pack(fill="x", pady=(0, 15))

        # 1A. Copy Action
        self.btn_copy = tk.Button(
            actions_row,
            text="📋 Copy All",
            font=("Segoe UI", 11),
            bg=self.colors['bg_secondary'],
            fg=self.colors['fg'],
            relief="flat",
            bd=1,
            highlightbackground=self.colors['border'],
            highlightthickness=1,
            padx=15, pady=10,
            cursor="hand2",
            command=self._copy_all
        )
        self.btn_copy.pack(side="left", fill="x", expand=True, padx=(0, 8))

        # 1B. Download PDF Action
        self.btn_save = tk.Button(
            actions_row,
            text="📥 Download PDF",
            font=("Segoe UI", 11, "bold"),
            bg="#3B82F6", # Blue
            fg="white",
            relief="flat",
            padx=15, pady=10,
            cursor="hand2",
            command=self._save_pdf
        )
        self.btn_save.pack(side="left", fill="x", expand=True)
        
        # 2. Confirmation Checkbox
        self.var_confirm = tk.BooleanVar(value=False)
        self.chk_confirm = tk.Checkbutton(
            footer,
            text="I have printed or saved these codes securely.",
            variable=self.var_confirm,
            font=("Segoe UI", 10),
            bg=self.colors['bg_card'],
            fg=self.colors['fg'],
            selectcolor=self.colors['bg_card'],
            activebackground=self.colors['bg_card'],
            activeforeground=self.colors['fg'],
            command=self._check_status
        )
        self.chk_confirm.pack(pady=(0, 15))
        
        # 3. Done Button (Disabled)
        self.btn_done = tk.Button(
            footer,
            text="I'm Done",
            font=("Segoe UI", 11),
            bg=self.colors['bg_secondary'],
            fg=self.colors['fg_secondary'],
            relief="flat",
            state="disabled",
            padx=20, pady=10,
            cursor="arrow",
            command=self.destroy
        )
        self.btn_done.pack(fill="x")

    def _center_window(self):
        self.update_idletasks()
        # Explicit dimensions from init
        width = 600
        height = 680
        
        try:
            # Try to center relative to parent (Main Window)
            parent_x = self.master.winfo_rootx()
            parent_y = self.master.winfo_rooty()
            parent_w = self.master.winfo_width()
            parent_h = self.master.winfo_height()
            
            x = parent_x + (parent_w // 2) - (width // 2)
            y = parent_y + (parent_h // 2) - (height // 2)
        except Exception:
            # Fallback to screen center
            sw = self.winfo_screenwidth()
            sh = self.winfo_screenheight()
            x = (sw - width) // 2
            y = (sh - height) // 2
            
        self.geometry(f"{width}x{height}+{int(x)}+{int(y)}")

    def _check_status(self):
        if self.var_confirm.get():
            self.btn_done.config(
                state="normal", 
                bg=self.colors['button_bg'], 
                fg=self.colors['button_fg'],
                cursor="hand2"
            )
        else:
            self.btn_done.config(
                state="disabled", 
                bg=self.colors['bg_secondary'], 
                fg=self.colors['fg_secondary'],
                cursor="arrow"
            )

    def _copy_all(self):
        codes_text = "\n".join(self.codes)
        try:
            from gui.toast import show_toast
            import pyperclip
            pyperclip.copy(codes_text)
            show_toast(self, "✅ Copied", "success", duration=2000)
        except ImportError:
            self.clipboard_clear()
            self.clipboard_append(codes_text)
            show_toast(self, "✅ Copied", "success", duration=2000)
        except Exception as e:
            show_error(self, "Error", f"Failed to copy: {e}")

    def _save_pdf(self):
        out = filedialog.asksaveasfilename(
            title="Save Recovery Codes PDF",
            defaultextension=".pdf",
            filetypes=[("PDF file", "*.pdf")]
        )
        if out:
            pdf_pwd = ask_string(
                self,
                "PDF Password",
                "Enter password for PDF (DO NOT use master password):",
                password=True,
                ok_label="Encrypt & Download"
            )
            if pdf_pwd:
                try:
                    export_recovery_codes_pdf(self.codes, out, pdf_pwd)
                    show_info(self, "Saved", "PDF Saved Securely.", ok_label="Done")
                    self.var_confirm.set(True) # Auto-check confirmation
                    self._check_status()
                except Exception as e:
                    show_error(self, "Error", str(e))


def prompt_save_recovery_codes(self, codes):
    """
    Show Strict Recovery Dialog
    """
    dlg = RecoveryCodesDialog(self.root, codes)
    self.root.wait_window(dlg)
    
    # After close, ensure memory is cleared (Python handles local vars, but good to be explicit)
    codes = None

