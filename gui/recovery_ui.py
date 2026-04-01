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

    if self.fake_mode:
        show_warning(
            self.root,
            "Not allowed",
            "Recovery codes are not available in decoy vault."
        )
        return

    enc_otp = load_security_value("otp_secret")
    if not enc_otp:
        show_error(
            self.root,
            "2FA Required",
            "Enable Two-Factor Authentication (OTP) first."
        )
        return

    pw = ask_string(
        self.root,
        "Master Password Verify",
        "Enter master password to continue:",
        password=True,
        ok_label="Verify Password",
        step="Security Check",
        step_color="#00BCD4"
    )

    if pw is None:
        return  

    if pw != self.master_password:
        show_error(
            self.root,
            "Denied",
            "Incorrect master password."
        )
        return

    confirm = ask_yesno(
        self.root,
        "Warning",
        "This will INVALIDATE all existing recovery codes.\n\n"
        "Do you want to continue?",
        yes_label="Continue Anyway",
        no_label="Cancel",
        accent_type="warning" # Orange button for warning
    )

    if not confirm:
        return

    codes = generate_recovery_codes()
    save_recovery_codes(codes)  

    prompt_save_recovery_codes(self, codes)


def auto_regenerate_recovery_codes(self):
    """
    Called when last recovery code is used.
    Automatically generates new codes and prompts user to save them.
    """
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
        
        self.attributes("-alpha", 0.0)
        
        self.transient(parent)
        self.grab_set()
        
        self._create_ui()
        self._center_window()
        
        def safe_reveal():
            self.update()
            apply_title_bar_theme(self, self.theme == "dark")
            self.attributes("-alpha", 1.0)
            
        self.after(50, safe_reveal)
        
    def _create_ui(self):
        header = tk.Frame(self, bg=self.colors['bg_card'], padx=20, pady=20)
        header.pack(fill="x")
        
        tk.Label(
            header, 
            text="⚠️ IMPORTANT", 
            font=("Segoe UI", 24, "bold"), 
            bg=self.colors['bg_card'], 
            fg="#EF4444"
        ).pack(anchor="w")

        tk.Frame(header, bg="#EF4444", height=4).pack(fill="x", pady=(4, 0), anchor="w")
        
        tk.Label(
            header, 
            text="These codes are shown ONLY ONCE.\nSave them now to avoid losing access.", 
            font=("Segoe UI", 10), 
            bg=self.colors['bg_card'], 
            fg=self.colors['fg_secondary'],
            justify="left"
        ).pack(anchor="w", pady=(8, 0))

        content = tk.Frame(self, bg=self.colors['bg_secondary'], padx=30, pady=20)
        content.pack(fill="both", expand=True)

        self.code_frame = tk.Frame(content, bg=self.colors['bg_card'], padx=20, pady=20, relief="flat", bd=1)
        self.code_frame.pack(fill="both", expand=True)
        
        code_font = font.Font(family="Consolas", size=14, weight="bold")
        
        for i, code in enumerate(self.codes):
            row = tk.Frame(self.code_frame, bg=self.colors['bg_card'])
            row.pack(fill="x", pady=4, padx=10) # Less pady, add padx
            
            tk.Label(
                row, 
                text=f"{i+1}.", 
                font=("Segoe UI", 11, "bold"), 
                bg=self.colors['bg_card'], 
                fg="#00BCD4", # Cyan for numbers
                width=4,
                anchor="e" # Right align number
            ).pack(side="left", padx=(0, 15))
            
            tk.Label(
                row, 
                text=code, 
                font=code_font, 
                bg=self.colors['bg_card'], 
                fg=self.colors['fg'],
                anchor="w" # Left align code
            ).pack(side="left")

        footer = tk.Frame(self, bg=self.colors['bg_card'], padx=20, pady=20)
        footer.pack(fill="x")
        
        actions_row = tk.Frame(footer, bg=self.colors['bg_card'])
        actions_row.pack(fill="x", pady=(0, 15))

        from gui.components.buttons import ModernButton
        self.btn_copy = ModernButton(
            actions_row,
            text="📋 Copy All Codes",
            command=self._copy_all,
            bg_color="#333333" if self.colors.get('bg') == "#121212" else "#e2e6ea",
            hover_color="#4d4d4d" if self.colors.get('bg') == "#121212" else "#dae0e5",
            fg_color="white" if self.colors.get('bg') == "#121212" else "#2c3e50",
            width=200,
            height=45
        )
        self.btn_copy.pack(side="left", fill="x", expand=True, padx=(0, 12))

        self.btn_save = ModernButton(
            actions_row,
            text="📥 Download PDF",
            command=self._save_pdf,
            bg_color=self.colors['button_bg'],
            hover_color=self.colors['button_hover'],
            width=200,
            height=45
        )
        self.btn_save.pack(side="left", fill="x", expand=True)
        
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
        
        self.btn_done = ModernButton(
            footer,
            text="I'm Done",
            command=self.destroy,
            bg_color="#333333" if self.colors.get('bg') == "#121212" else "#e2e6ea",
            hover_color="#4d4d4d" if self.colors.get('bg') == "#121212" else "#dae0e5",
            fg_color="white" if self.colors.get('bg') == "#121212" else "#2c3e50",
            width=400,
            height=50
        )
        self.btn_done.pack(fill="x")
        self.btn_done.set_state("disabled")

    def _center_window(self):
        from gui.dpi_scaler import scale
        base_w, base_h = 600, 680
        self.width = scale(base_w)
        self.height = scale(base_h)
        
        try:
            parent_x = self.master.winfo_rootx()
            parent_y = self.master.winfo_rooty()
            parent_w = self.master.winfo_width()
            parent_h = self.master.winfo_height()
            
            x = parent_x + (parent_w // 2) - (self.width // 2)
            y = parent_y + (parent_h // 2) - (self.height // 2)
        except Exception:
            sw = self.winfo_screenwidth()
            sh = self.winfo_screenheight()
            x = (sw - self.width) // 2
            y = (sh - self.height) // 2
            
        self.geometry(f"{self.width}x{self.height}+{int(x)}+{int(y)}")

    def _check_status(self):
        if self.var_confirm.get():
             self.btn_done.set_state("normal")
             self.btn_done.set_colors(self.colors['button_bg'], self.colors['button_hover'])
        else:
             self.btn_done.set_state("disabled")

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
                "PDF Security",
                "Set a password to encrypt this PDF document:",
                password=True,
                ok_label="Encrypt & Download",
                placeholder="Not your master password"
            )
            if pdf_pwd:
                try:
                    export_recovery_codes_pdf(self.codes, out, pdf_pwd)
                    show_info(self, "Saved", "PDF Saved Securely.", ok_label="Done", type="success")
                    self.var_confirm.set(True) 
                    self._check_status()
                except Exception as e:
                    show_error(self, "Error", str(e))


def prompt_save_recovery_codes(self, codes):
    """
    Show Strict Recovery Dialog
    """
    dlg = RecoveryCodesDialog(self.root, codes)
    self.root.wait_window(dlg)
    
    codes = None

