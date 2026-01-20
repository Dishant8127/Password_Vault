# gui/otp_controller.py

import tkinter as tk
from tkinter import simpledialog, filedialog
from gui.modern_dialogs import show_info, show_error, show_warning, ask_yesno, ask_string

from core.otp import (
    generate_otp_secret,
    verify_otp,
    generate_qr_png,
    generate_recovery_codes,
)

from core.crypto import encrypt_entry, decrypt_entry
from core.database import (
    save_security_value,
    load_security_value,
    delete_security_key,
    save_recovery_codes,
)

from core.recovery_pdf import export_recovery_codes_pdf


def setup_otp_entry(entry, otp_var, on_verify):
    """
    - Only digits allowed
    - Max 6 digits
    - Auto-verify on 6 digits
    - Cursor auto-focus
    """
    def only_digits(*args):
        value = otp_var.get()
        otp_var.set("".join(ch for ch in value if ch.isdigit())[:6])

    def auto_verify(*args):
        if len(otp_var.get()) == 6:
            on_verify()

    otp_var.trace_add("write", only_digits)
    otp_var.trace_add("write", auto_verify)

    entry.focus_set()



# =====================================================
# ENABLE OTP (2FA) — FIXED UI (QR + OTP SIDE BY SIDE)
# =====================================================
def enable_otp(self):

    if self.fake_mode:
        show_warning(
            self.root,
            "Not allowed",
            "OTP cannot be enabled in decoy vault."
        )
        return

    if load_security_value("otp_secret"):
        show_info(
            self.root,
            "OTP",
            "OTP already enabled."
        )
        return

    # Generate OTP secret
    secret = generate_otp_secret()

    # ---------------- OTP SETUP WINDOW ----------------
    # ---------------- OTP SETUP WINDOW ----------------
    from gui.theme import get_theme, get_theme_colors, apply_title_bar_theme
    from tkinter import font
    
    theme_colors = get_theme_colors()

    # Generate QR with THEME COLORS
    qr_png = generate_qr_png(
        "Dishant", 
        "Password_Vault", 
        secret, 
        fg=theme_colors['fg'], 
        bg=theme_colors['bg_secondary']
    )
    
    win = tk.Toplevel(self.root)
    win.withdraw()  # Hide to prevent flash
    win.title("Enable Two-Factor Authentication")
    win.transient(self.root)
    win.grab_set()
    win.resizable(False, False)
    win.configure(bg=theme_colors['bg_secondary'])
    apply_title_bar_theme(win, get_theme() == "dark")

    # Center window (IMPORTANT FIX)
    w, h = 800 , 570
    sw = win.winfo_screenwidth()
    sh = win.winfo_screenheight()
    win.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
    win.deiconify()  # Show now

    container = tk.Frame(win, padx=15, pady=15, bg=theme_colors['bg_secondary'])
    container.pack(fill="both", expand=True)

    # ⭐ CRITICAL FIX ⭐
    container.grid_columnconfigure(0, weight=1)
    container.grid_columnconfigure(1, weight=1)

    # -------- LEFT : QR CODE --------
    left = tk.Frame(container, bg=theme_colors['bg_secondary'])
    left.grid(row=0, column=0, padx=15, pady=10, sticky="n")

    img = tk.PhotoImage(data=qr_png)
    qr_label = tk.Label(left, image=img)
    qr_label.image = img
    qr_label.pack()

    tk.Label(
        left,
        text="Scan this QR in your Authenticator app",
        justify="center",
        bg=theme_colors['bg_secondary'],
        fg=theme_colors['fg']
    ).pack(pady=8)

    # -------- RIGHT : OTP INPUT --------
    right = tk.Frame(container, bg=theme_colors['bg_secondary'])
    right.grid(row=0, column=1, padx=15, pady=10, sticky="n")

    tk.Label(
        right,
        text="Enter 6-digit OTP",
        font=("Segoe UI", 11, "bold"),
        bg=theme_colors['bg_secondary'],
        fg=theme_colors['fg']
    ).pack(anchor="w")

    otp_var = tk.StringVar()

    def only_digits(*args):
        value = otp_var.get()
        otp_var.set("".join(ch for ch in value if ch.isdigit())[:6])

    otp_var.trace_add("write", only_digits)

    otp_entry = tk.Entry(
        right,
        textvariable=otp_var,
        width=25,
        font=("Segoe UI", 11),
        bg=theme_colors['entry_bg'],
        fg=theme_colors['entry_fg'],
        insertbackground=theme_colors['entry_fg'],
        relief="flat",
        highlightthickness=1,
        highlightbackground=theme_colors['border'],
        highlightcolor=theme_colors['button_bg']
    )
    otp_entry.pack(pady=8, ipady=3)
    otp_entry.focus_set()

    tk.Label(
        right,
        text="Open Google / Microsoft Authenticator\nand enter the code shown",
        justify="left",
        foreground=theme_colors['fg_secondary'],
        bg=theme_colors['bg_secondary']
    ).pack(anchor="w", pady=(0, 10))

    def verify_and_finish():
        otp = otp_var.get().strip()

        if not verify_otp(secret, otp):
            # 🔐 AUTO WIPE (UI + memory best effort)
            otp_var.set("")
            otp = None
            otp_entry.delete(0, tk.END)
            otp_entry.focus_set()

            from gui.toast import show_toast
            show_toast(win, "❌ Invalid OTP. Please try again.", "warning", duration=3000)
            return

        # ✅ Correct OTP → clear sensitive ref
        otp = None

        # Save encrypted OTP secret
        enc = encrypt_entry(self.fernet, {"otp_secret": secret})
        save_security_value("otp_secret", enc)
        self.otp_enabled = True

        # -------- Recovery Codes --------
        codes = generate_recovery_codes()
        save_recovery_codes(codes)
        
        # 🔄 IMMEDIATE BACKUP (Persistence)
        try:
            from core.backup import auto_export_backup
            auto_export_backup(self.fernet)
        except Exception as e:
            print(f"Backup trigger failed: {e}")

        win.destroy()

        from gui.modern_dialogs import ask_yesno, ask_string
        from gui.toast import show_toast
        
        choice = ask_yesno(
            self.root,
            "Recovery Codes",
            "2FA enabled successfully.\n\n"
            "Do you want to SAVE recovery codes as a password-protected PDF?\n\n"
            "Strongly recommended."
        )

        pdf_saved = False
        if choice:
            out = filedialog.asksaveasfilename(
                title="Save Recovery Codes PDF",
                defaultextension=".pdf",
                filetypes=[("PDF file", "*.pdf")]
            )

            if out:
                pdf_pwd = ask_string(
                    self.root,
                    "PDF Password",
                    "Enter password for PDF (NOT master password):",
                    password=True
                )

                if pdf_pwd:
                    export_recovery_codes_pdf(codes, out, pdf_pwd)
                    pdf_saved = True
                    show_toast(
                        self.root,
                        "✅ Recovery codes saved securely. Store it OFFLINE.",
                        "success",
                        duration=4000
                    )
        
        # Show recovery codes dialog (always show, even if PDF was saved)
        from gui.modern_dialogs import ModernDialog
        from tkinter import font
        codes_dlg = ModernDialog(self.root, "Recovery Codes (SAVE NOW)", width=550, height=450)
        
        # Title
        title_font = font.Font(family="Segoe UI", size=14, weight="bold")
        title_label = tk.Label(
            codes_dlg.container,
            text="Recovery Codes",
            font=title_font,
            bg=codes_dlg.theme_colors['bg_secondary'],
            fg=codes_dlg.theme_colors['fg']
        )
        title_label.pack(anchor="w", pady=(0, 8))
        
        # Warning text
        warning_label = tk.Label(
            codes_dlg.container,
            text="⚠️ Save these codes securely! Each code can be used only once.",
            font=font.Font(family="Segoe UI", size=9),
            bg=codes_dlg.theme_colors['bg_secondary'],
            fg="#f39c12",
            wraplength=500,
            justify="left"
        )
        warning_label.pack(anchor="w", pady=(0, 12))
        
        # Codes display
        codes_frame = tk.Frame(
            codes_dlg.container,
            bg=codes_dlg.theme_colors['bg_card'],
            relief="flat",
            bd=1,
            highlightbackground=codes_dlg.theme_colors['border'],
            highlightthickness=1
        )
        codes_frame.pack(fill="both", expand=True, pady=(0, 16))
        
        codes_text = "\n".join(codes)
        codes_label = tk.Label(
            codes_frame,
            text=codes_text,
            font=font.Font(family="Courier New", size=11, weight="bold"),
            bg=codes_dlg.theme_colors['bg_card'],
            fg=codes_dlg.theme_colors['fg'],
            justify="left",
            wraplength=500,
            padx=16,
            pady=16
        )
        codes_label.pack(fill="both", expand=True)
        
        # Buttons
        btn_frame = tk.Frame(codes_dlg.container, bg=codes_dlg.theme_colors['bg_secondary'])
        btn_frame.pack(fill="x")
        
        def save_pdf_from_dialog():
            """Helper function to save PDF from dialog"""
            out = filedialog.asksaveasfilename(
                title="Save Recovery Codes PDF",
                defaultextension=".pdf",
                filetypes=[("PDF file", "*.pdf")]
            )
            
            if out:
                pdf_pwd = ask_string(
                    self.root,
                    "PDF Password",
                    "Enter password for PDF (NOT master password):",
                    password=True
                )
                
                if pdf_pwd:
                    export_recovery_codes_pdf(codes, out, pdf_pwd)
                    show_toast(
                        self.root,
                        "✅ Recovery codes saved securely. Store it OFFLINE.",
                        "success",
                        duration=4000
                    )
                    codes_dlg.destroy()
        
        if not pdf_saved:
            save_pdf_btn = tk.Button(
                btn_frame,
                text="💾 Save as PDF",
                font=font.Font(family="Segoe UI", size=10, weight="bold"),
                bg=codes_dlg.theme_colors['button_bg'],
                fg=codes_dlg.theme_colors['button_fg'],
                relief="flat",
                bd=0,
                activebackground=codes_dlg.theme_colors['button_hover'],
                activeforeground=codes_dlg.theme_colors['button_fg'],
                cursor="hand2",
                command=save_pdf_from_dialog,
                padx=24,
                pady=8
            )
            save_pdf_btn.pack(side="left", padx=(0, 8))
        
        close_btn = tk.Button(
            btn_frame,
            text="Close",
            font=font.Font(family="Segoe UI", size=10),
            bg=codes_dlg.theme_colors['bg_card'],
            fg=codes_dlg.theme_colors['fg'],
            relief="flat",
            bd=1,
            highlightbackground=codes_dlg.theme_colors['border'],
            highlightthickness=1,
            activebackground=codes_dlg.theme_colors['bg_secondary'],
            activeforeground=codes_dlg.theme_colors['fg'],
            cursor="hand2",
            command=codes_dlg.destroy,
            padx=24,
            pady=8
        )
        close_btn.pack(side="right")
        
        # Bind Enter to close
        codes_dlg.bind("<Return>", lambda e: codes_dlg.destroy())
        codes_dlg.focus_set()
        
        self.root.wait_window(codes_dlg)

        show_toast(self.root, "✅ Two-factor authentication enabled", "success", duration=3000)

    # 🚀 Auto verify when 6 digits entered
    def auto_verify(*args):
        if len(otp_var.get()) == 6:
            verify_and_finish()

    otp_var.trace_add("write", auto_verify)

    tk.Button(
        right,
        text="Verify OTP",
        width=20,
        command=verify_and_finish,
        font=("Segoe UI", 10),
        bg=theme_colors['button_bg'],
        fg=theme_colors['button_fg'],
        relief="flat",
        bd=0,
        activebackground=theme_colors['button_hover'],
        activeforeground=theme_colors['button_fg'],
        cursor="hand2",
        pady=5
    ).pack(pady=10)

    win.wait_window()


# =====================================================
# DISABLE OTP (UNCHANGED LOGIC)
# =====================================================

def disable_otp(self):
    if self.fake_mode:
        show_warning(
            self.root,
            "Not allowed",
            "Security settings disabled in decoy vault."
        )
        return

    # =================================================
    # 1. CONFIRMATION ("DISABLE")
    # =================================================
    confirm_text = ask_string(
        self.root,
        "Disable OTP",
        "Type DISABLE to confirm:"
    )

    if confirm_text is None:
        return  # User closed/cancelled

    if confirm_text != "DISABLE":
        show_error(
            self.root,
            "Denied",
            "Confirmation text mismatch."
        )
        return

    # =================================================
    # 2. MASTER PASSWORD CHECK
    # =================================================
    mp_input = ask_string(
        self.root,
        "Master Password",
        "Re-enter master password:",
        password=True
    )

    if mp_input is None:
        return  # User closed/cancelled

    if mp_input != self.master_password:
        show_error(
            self.root,
            "Denied",
            "Wrong master password."
        )
        return

    # =================================================
    # 3. VERIFY OTP (SECURITY REQUIREMENT)
    # =================================================
    enc_secret = load_security_value("otp_secret")
    if not enc_secret:
        show_error(
            self.root,
            "Error",
            "OTP is not enabled."
        )
        return

    # Skip OTP check if using recovery login (already verified)
    # Handle direct access or via controller (for SecurityHealthScreen)
    is_recovery_login = getattr(self, 'used_recovery_login', False)
    if not is_recovery_login and hasattr(self, 'controller'):
        is_recovery_login = getattr(self.controller, 'used_recovery_login', False)
        
    if not is_recovery_login:
        secret = None
        try:
            data = decrypt_entry(self.fernet, enc_secret)
            secret = data.get("otp_secret")
        except Exception:
            from gui.toast import show_toast
            show_toast(self.root, "⚠️ OTP Data Corrupted - Force Disabling", "warning", duration=4000)

        if secret:
            otp_input = ask_string(
                self.root,
                "OTP Verification",
                "Enter 6-digit OTP:",
                password=False 
            )

            if otp_input is None:
                return  # User closed/cancelled

            if not verify_otp(secret, otp_input):
                show_error(
                    self.root,
                    "Denied",
                    "Invalid OTP. Please try again."
                )
                return

    # =================================================
    # 4. DISABLE OTP
    # =================================================
    delete_security_key("otp_secret")
    self.used_recovery_login = False
    self.otp_enabled = False

    show_info(
        self.root,
        "OTP Disabled",
        "Two-factor authentication disabled.\n"
        "You can now set up a NEW OTP."
    )
