# gui/otp_controller.py

import tkinter as tk
from tkinter import simpledialog, filedialog
import tkinter as tk
from tkinter import simpledialog, filedialog
from gui.modern_dialogs import show_info, show_error, show_warning, ask_yesno, ask_string, OTPFrame, ask_otp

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

    # Step 1 Label
    tk.Label(
        left,
        text="Step 1 of 2 – Scan QR",
        font=("Segoe UI", 10, "bold"),
        bg=theme_colors['bg_secondary'],
        fg=theme_colors['fg']
    ).pack(pady=(0, 10))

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

    # Step 2 Label
    tk.Label(
        right,
        text="Step 2 of 2 – Verify code",
        font=("Segoe UI", 10, "bold"),
        bg=theme_colors['bg_secondary'],
        fg=theme_colors['fg']
    ).pack(anchor="w", pady=(0, 10))

    tk.Label(
        right,
        text="Enter 6-digit OTP",
        font=("Segoe UI", 11, "bold"),
        bg=theme_colors['bg_secondary'],
        fg=theme_colors['fg']
    ).pack(anchor="w")

    # ----- REPLACED WITH OTP FRAME -----
    otp_frame = OTPFrame(
        right,
        bg=theme_colors['bg_secondary'],
        fg=theme_colors['fg'],
        entry_bg=theme_colors['entry_bg'],
        border_color=theme_colors['border'],
        focus_color=theme_colors['button_bg']
    )
    otp_frame.pack(pady=8)
    
    # Auto-submit support
    def auto_submit_callback():
        verify_and_finish()
    otp_frame.on_complete = auto_submit_callback
    
    otp_frame.focus_first()

    tk.Label(
        right,
        text="Open Google / Microsoft Authenticator\nand enter the code shown",
        justify="left",
        foreground=theme_colors['fg_secondary'],
        bg=theme_colors['bg_secondary']
    ).pack(anchor="w", pady=(0, 10))

    def verify_and_finish():
        otp = otp_frame.get_otp()

        if not verify_otp(secret, otp):
            # 🔐 AUTO WIPE (UI + memory best effort)
            otp_frame.clear()
            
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

        win.destroy()

        from gui.modern_dialogs import ModernDialog
        from gui.toast import show_toast
        
        # Enhanced Recovery Dialog
        codes_dlg = ModernDialog(self.root, "Recovery Codes (Action Required)", width=600, height=650)
        
        # 1. Title & Shield
        header_frame = tk.Frame(codes_dlg.container, bg=codes_dlg.theme_colors['bg_secondary'])
        header_frame.pack(fill="x", pady=(0, 16))
        
        tk.Label(
            header_frame,
            text="🛡️ Recovery Codes",
            font=("Segoe UI", 16, "bold"),
            bg=codes_dlg.theme_colors['bg_secondary'],
            fg="#3498db" if get_theme() == "dark" else "#2980b9"
        ).pack(side="left")

        # 2. Warning Description
        tk.Label(
            codes_dlg.container,
            text="Save these codes securely immediately. They are the ONLY way to access your account if you lose your authenticator. Each code can function once.",
            font=("Segoe UI", 10),
            bg=codes_dlg.theme_colors['bg_secondary'],
            fg=codes_dlg.theme_colors['fg'],
            wraplength=550,
            justify="left"
        ).pack(anchor="w", pady=(0, 16))
        
        # 3. Code Display area
        code_frame = tk.Frame(codes_dlg.container, bg=codes_dlg.theme_colors['bg_card'], padx=20, pady=20, relief="flat", bd=1)
        code_frame.pack(fill="both", expand=True, pady=(0, 16))
        
        code_font = font.Font(family="Consolas", size=14, weight="bold")
        
        for i, code in enumerate(codes):
            row = tk.Frame(code_frame, bg=codes_dlg.theme_colors['bg_card'])
            row.pack(fill="x", pady=6)
            
            tk.Label(
                row, 
                text=f"{i+1}.", 
                font=("Segoe UI", 10), 
                bg=codes_dlg.theme_colors['bg_card'], 
                fg=codes_dlg.theme_colors['fg_secondary'],
                width=3
            ).pack(side="left")
            
            tk.Label(
                row, 
                text=code, 
                font=code_font, 
                bg=codes_dlg.theme_colors['bg_card'], 
                fg=codes_dlg.theme_colors['fg'],
                width=24
            ).pack(side="left")
        
        # 4. Action Buttons (PDF & Copy)
        action_frame = tk.Frame(codes_dlg.container, bg=codes_dlg.theme_colors['bg_secondary'])
        action_frame.pack(fill="x", pady=(0, 20))
        
        def copy_codes():
            try:
                import pyperclip
                pyperclip.copy(codes_text)
                show_toast(codes_dlg, "✅ Copied all codes to clipboard", "success")
            except ImportError:
                # Fallback
                self.root.clipboard_clear()
                self.root.clipboard_append(codes_text)
                show_toast(codes_dlg, "✅ Copied to clipboard", "success")

        def save_pdf():
            out = filedialog.asksaveasfilename(
                title="Save Recovery Codes PDF",
                defaultextension=".pdf",
                filetypes=[("PDF file", "*.pdf")],
                parent=codes_dlg
            )
            if out:
                from gui.modern_dialogs import ask_string
                pdf_pwd = ask_string(
                    codes_dlg,
                    "PDF Password",
                    "Enter password for PDF (NOT master password):",
                    password=True,
                    ok_label="Encrypt & Download"
                )
                if pdf_pwd:
                    export_recovery_codes_pdf(codes, out, pdf_pwd)
                    show_toast(codes_dlg, "✅ Saved PDF securely", "success")

        tk.Button(
            action_frame,
            text="📋 Copy All Codes",
            command=copy_codes,
            font=("Segoe UI", 10),
            bg=codes_dlg.theme_colors['bg_card'],
            fg=codes_dlg.theme_colors['fg'],
             relief="flat",
            bd=1,
            highlightbackground=codes_dlg.theme_colors['border'],
            highlightthickness=1,
            padx=16, pady=8, cursor="hand2"
        ).pack(side="left", padx=(0, 12))

        tk.Button(
            action_frame,
            text="💾 Download PDF...",
            command=save_pdf,
            font=("Segoe UI", 10),
            bg=codes_dlg.theme_colors['bg_card'],
            fg=codes_dlg.theme_colors['fg'],
             relief="flat",
            bd=1,
            highlightbackground=codes_dlg.theme_colors['border'],
            highlightthickness=1,
            padx=16, pady=8, cursor="hand2"
        ).pack(side="left")

        # 5. Confirmation Checkbox
        confirm_var = tk.BooleanVar(value=False)
        
        confirm_cb = tk.Checkbutton(
            codes_dlg.container,
            text="I have saved these codes securely",
            variable=confirm_var,
            font=("Segoe UI", 11, "bold"),
            bg=codes_dlg.theme_colors['bg_secondary'],
            fg=codes_dlg.theme_colors['fg'],
            selectcolor=codes_dlg.theme_colors['bg_secondary'],
            activebackground=codes_dlg.theme_colors['bg_secondary'],
            activeforeground=codes_dlg.theme_colors['fg'],
            command=lambda: toggle_done()
        )
        confirm_cb.pack(anchor="w", pady=(0, 16))
        
        # 6. Done Button (Disabled by default)
        done_btn = tk.Button(
            codes_dlg.container,
            text="Done",
            font=("Segoe UI", 10, "bold"),
            bg="#95a5a6", # Start disabled
            fg=codes_dlg.theme_colors['button_fg'],
            relief="flat",
            state="disabled",
            cursor="arrow",
            command=codes_dlg.destroy,
            padx=32, pady=10
        )
        done_btn.pack(anchor="e")
        
        def toggle_done():
            if confirm_var.get():
                done_btn.config(
                    state="normal", 
                    bg=codes_dlg.theme_colors['button_bg'],
                    cursor="hand2"
                )
            else:
                done_btn.config(
                    state="disabled", 
                    bg="#95a5a6",
                    cursor="arrow"
                )

        # Remove default bindings to force checkbox
        codes_dlg.unbind("<Return>")
        # Block closing without confirmation? Maybe too aggressive, but 'Done' is the main way.
        codes_dlg.protocol("WM_DELETE_WINDOW", lambda: show_toast(codes_dlg, "⚠️ Please confirm you saved codes", "warning"))

        def safe_close():
             if confirm_var.get():
                codes_dlg.destroy()
             else:
                show_toast(codes_dlg, "⚠️ Please confirm you saved codes", "warning")
        
        codes_dlg.protocol("WM_DELETE_WINDOW", safe_close)
        done_btn.config(command=safe_close) # Double ensure

        self.root.wait_window(codes_dlg)

        show_toast(self.root, "✅ Two-factor authentication enabled", "success", duration=3000)

    # Verify Button (Disabled by default)
    verify_btn = tk.Button(
        right,
        text="Verify OTP",
        width=20,
        command=verify_and_finish,
        font=("Segoe UI", 10),
        bg="#95a5a6", # Start DISABLED
        fg=theme_colors['button_fg'],
        relief="flat",
        bd=0,
        state="disabled",
        activebackground=theme_colors['button_hover'],
        activeforeground=theme_colors['button_fg'],
        cursor="arrow",
        pady=5
    )
    verify_btn.pack(pady=10)

    # Link OTPFrame change to button state
    def on_otp_change():
        if len(otp_frame.get_otp()) == 6:
            verify_btn.config(state="normal", bg=theme_colors['button_bg'], cursor="hand2")
        else:
            verify_btn.config(state="disabled", bg="#95a5a6", cursor="arrow")
    
    otp_frame.on_change = on_otp_change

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
        "Type DISABLE to confirm:",
        step="Step 1/3",
        step_color="#e74c3c", # Red for danger/warning
        ok_label="Confirm Disable",
        warning="⚠️ Disabling two-factor authentication reduces your account security.\nYou can re-enable OTP at any time."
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
        password=True,
        step="Step 2/3",
        step_color="#3498db", # Blue for identity
        ok_label="Verify Password"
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
            otp_input = ask_otp(
                self.root,
                "OTP Verification",
                "Enter 6-digit OTP:",
                step="Step 3/3",
                step_color="#9b59b6", # Purple for security/2FA
                ok_label="Verify OTP"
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

    # 🔄 IMMEDIATE BACKUP (Persistence)
    # Ensure backup also removes OTP secret
    try:
        from core.backup import auto_export_backup
        auto_export_backup(self.fernet)
    except Exception as e:
        print(f"Backup trigger failed: {e}")

    show_info(
        self.root,
        "OTP Disabled",
        "Two-factor authentication disabled.\n\n"
        "We recommend enabling OTP again for maximum security.",
        ok_label="Done",
        type="success"
    )
