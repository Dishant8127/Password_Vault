"""
Secret Key setup / recovery UI.

Deliberately built from the SAME dialog primitives already used elsewhere
(ModernDialog, ModernInputDialog's helpers, show_error/show_info/ask_yesno) so this
feature does not introduce a new visual style.
"""
import hmac

from PyQt6.QtWidgets import QVBoxLayout, QHBoxLayout, QLabel, QFrame, QLineEdit
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont

from gui.modern_dialogs import ModernDialog, show_error, show_info, show_warning, ask_yesno, ask_string
from gui.theme import get_theme, get_theme_colors
from gui.components.buttons import ModernButton
from core import secretkey
from core.database import get_kdf_params, load_salt, DB_FILE
from core.rekey import enable_secret_key, SecretKeyNotCached


def _win(controller):
    return getattr(controller, "root_window", None) or getattr(controller, "root", None)


def _clean_key_text(text) -> str:
    return "".join(ch for ch in str(text or "").upper() if ch.isalnum())


def kit_confirmation_matches(secret_text, typed, count=8) -> bool:
    """Did the person really copy the key? They must re-type its last `count` characters."""
    expected = _clean_key_text(secret_text)[-count:]
    given = _clean_key_text(typed)
    return len(given) >= count and hmac.compare_digest(given[-count:], expected)


def emergency_kit_matches(local_secret: bytes, typed_text) -> bool:
    """Does the key the person holds equal the key this device actually uses?"""
    try:
        typed = secretkey.parse_secret(typed_text)
    except secretkey.SecretKeyError:
        return False
    return hmac.compare_digest(typed, local_secret)


class EmergencyKitDialog(ModernDialog):
    """
    mode="setup": shown once while enabling the Secret Key; the person must re-type the last
                  8 characters before they can continue (a plain "I saved it" click is not enough).
    mode="view":  shown again later (after re-authentication) from Settings.
    """

    def __init__(self, parent, secret_text, mode="setup"):
        super().__init__(parent, "Your Emergency Kit", width=560, height=510 if mode == "setup" else 440)
        self.secret_text = secret_text
        self.mode = mode
        self.acknowledged = False
        self._build()

    def _build(self):
        colors = self.theme_colors
        layout = self.container_layout

        headline = ("\u26a0\ufe0f Save this somewhere SAFE and OFFLINE. It is shown only once."
                    if self.mode == "setup" else
                    "\U0001F5DD\ufe0f Your Secret Key. Keep it offline and never share it.")
        warn = QLabel(headline)
        warn.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        warn.setWordWrap(True)
        warn.setStyleSheet("color: #EF4444; border: none; background: transparent;")
        layout.addWidget(warn)

        box = QFrame()
        box.setStyleSheet(
            f"background-color: {colors['bg_card']}; border: 1px solid {colors['button_bg']}; border-radius: 8px;"
        )
        box_layout = QVBoxLayout(box)
        box_layout.setContentsMargins(18, 16, 18, 16)
        code_lbl = QLabel(self.secret_text)
        code_lbl.setFont(QFont("Consolas", 15, QFont.Weight.Bold))
        code_lbl.setWordWrap(True)
        code_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        code_lbl.setStyleSheet(f"color: {colors['fg']}; border: none; background: transparent;")
        box_layout.addWidget(code_lbl)
        layout.addWidget(box)

        desc = QLabel(
            "Without the master password AND this key, nobody can open the vault - "
            "including you. Write it down, or print it, and keep it away from this computer. "
            "Losing both the key and every device that already remembers it locks the vault forever."
        )
        desc.setWordWrap(True)
        desc.setFont(QFont("Segoe UI", 9))
        desc.setStyleSheet(f"color: {colors['fg_secondary']}; border: none; background: transparent;")
        layout.addWidget(desc)

        self.confirm_input = None
        if self.mode == "setup":
            prompt = QLabel("To confirm you saved it, type the LAST 8 characters of the key:")
            prompt.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
            prompt.setWordWrap(True)
            prompt.setStyleSheet(f"color: {colors['fg']}; border: none; background: transparent;")
            layout.addWidget(prompt)
            self.confirm_input = QLineEdit()
            self.confirm_input.setPlaceholderText("XXXX-XXXX")
            self.confirm_input.setFont(QFont("Consolas", 12))
            self.confirm_input.setStyleSheet(
                f"background-color: {colors['entry_bg']}; color: {colors['entry_fg']}; "
                f"border: 1px solid {colors['entry_border']}; border-radius: 6px; padding: 6px 10px;"
            )
            layout.addWidget(self.confirm_input)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_row.setSpacing(8)
        copy_btn = ModernButton(self, text="\U0001F4CB Copy", command=self._copy, width=112, height=38)
        btn_row.addWidget(copy_btn)
        save_btn = ModernButton(self, text="\U0001F4BE Save PDF", command=self._save_pdf, width=130, height=38)
        btn_row.addWidget(save_btn)
        label = "Confirm & Continue" if self.mode == "setup" else "Close"
        done_btn = ModernButton(self, text=label, command=self._confirm, width=190, height=38)
        btn_row.addWidget(done_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)

    def _copy(self):
        from gui.toast import copy_with_feedback
        copy_with_feedback(self, self.secret_text, item_label="Secret key", timeout=30)

    def _save_pdf(self):
        """Save an AES-256 encrypted PDF, using a caller-chosen filename."""
        from PyQt6.QtWidgets import QFileDialog

        path, _ = QFileDialog.getSaveFileName(
            self, "Save Emergency Kit PDF", "Password_Vault_Emergency_Kit.pdf", "PDF file (*.pdf)"
        )
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"

        password = ask_string(
            self, "Protect Emergency Kit PDF",
            "Set a strong password to encrypt this PDF. Keep it separately from the PDF:",
            password=True, ok_label="Encrypt && Save", placeholder="Choose a strong PDF password"
        )
        if not password:
            return
        from core.utils import is_master_password_acceptable
        if not is_master_password_acceptable(password):
            show_error(
                self, "PDF password is too weak",
                "Choose a strong password that meets the app's master-password rules."
            )
            return
        confirm = ask_string(
            self, "Confirm PDF Password", "Enter the PDF password again:",
            password=True, ok_label="Save PDF", placeholder="Repeat the PDF password"
        )
        if confirm is None:
            return
        if password != confirm:
            show_error(self, "Passwords do not match", "The PDF was not saved. Please try again.")
            return

        try:
            from core.recovery_pdf import export_emergency_kit_pdf
            export_emergency_kit_pdf(self.secret_text, path, password)
            show_info(self, "Emergency Kit saved", f"Encrypted PDF saved to:\n{path}")
        except Exception as exc:
            show_error(self, "Could not save PDF", str(exc))

    def _confirm(self):
        if self.mode != "setup":
            self.accept()
            return
        if kit_confirmation_matches(self.secret_text, self.confirm_input.text()):
            self.acknowledged = True
            self.accept()
        else:
            show_error(self, "Does not match",
                       "Those characters do not match the end of the key. "
                       "Check your saved copy and try again.")


def _show_kit(controller, secret: bytes) -> bool:
    dlg = EmergencyKitDialog(_win(controller), secretkey.format_secret(secret), mode="setup")
    dlg.exec()
    return dlg.acknowledged


def enable_secret_key_flow(controller):
    """Settings -> Security -> 'Add a Secret Key'."""
    win = _win(controller)
    if getattr(controller, "fake_mode", False):
        show_warning(win, "Not available", "The Secret Key cannot be changed from the decoy vault.")
        return
    if get_kdf_params().get("sk"):
        show_info(win, "Already enabled", "A Secret Key is already protecting this vault.")
        return
    ok, why = secretkey.storage_available()
    if not ok:                                   # check BEFORE showing the Emergency Kit
        show_error(win, "Cannot enable Secret Key", why)
        return

    pw = ask_string(win, "Confirm Master Password",
                    "Enter your master password to continue:", password=True, ok_label="Continue")
    if pw is None or pw == "":
        return
    from gui.auth_controller import _verify_entered_master_password
    if not _verify_entered_master_password(pw):
        show_error(win, "Denied", "Incorrect master password.")
        return

    if not ask_yesno(
        win, "Add a Secret Key?",
        "A Secret Key is a second, random key that is mixed into your vault's encryption. "
        "It is never stored in the database or in any backup file, so someone who only steals "
        "those files cannot even attempt to guess your password.\n\n"
        "You will see it ONCE on the next screen. Losing it (and every device that already "
        "has it saved) means the vault can never be opened again - not even by you.",
        yes_label="Show me the key", no_label="Cancel"
    ):
        return

    secret = secretkey.generate_secret()
    if not _show_kit(controller, secret):
        show_warning(win, "Cancelled", "Secret Key setup was cancelled. Nothing was changed.")
        return

    cached = True
    try:
        new_f = enable_secret_key(pw, controller.fernet, DB_FILE, get_kdf_params(), load_salt(), secret)
    except SecretKeyNotCached as partial:
        new_f, cached = partial.fernet, False        # vault IS protected now; continue with the NEW key
    except Exception as exc:
        show_error(win, "Failed", f"Could not enable the Secret Key: {exc}\nYour vault was not changed.")
        return

    from gui.auth_controller import propagate_fernet
    propagate_fernet(controller, new_f)
    # Settings cards are cached after the page is first opened. Refresh the page
    # now so the "Add a Secret Key" action disappears immediately after setup.
    settings_view = getattr(controller, "views", {}).get("settings")
    if settings_view is not None and hasattr(settings_view, "refresh"):
        settings_view.refresh()
    try:
        from core.backup import auto_export_backup
        auto_export_backup(new_f)
    except Exception:
        pass
    if cached:
        show_info(win, "Secret Key enabled",
                 "Your vault is now protected by your master password AND this Secret Key.")
    else:
        show_warning(win, "Secret Key enabled - keep your kit",
                    "Your vault IS now protected by your master password AND the Secret Key, but this "
                    "device could not save the key (an antivirus or sync program may have locked the "
                    "file). You will be asked for the Emergency Kit key at your next sign-in. Keep it safe.")
    try:
        from gui.backup_cleanup import offer_stale_backup_cleanup
        offer_stale_backup_cleanup(win, "adding the Secret Key")
    except Exception:
        pass


def maybe_suggest_secret_key(controller, force=False):
    """
    One friendly, snoozable suggestion (first login, then at most once a week).
    Returns True if the setup flow was started.
    """
    import time
    from core.database import get_meta_value, set_meta_value
    win = _win(controller)
    if getattr(controller, "fake_mode", False) or get_kdf_params().get("sk"):
        return False
    try:
        until = float(get_meta_value("sk_nudge_snooze_until", 0) or 0)
    except (TypeError, ValueError):
        until = 0
    if not force and time.time() < until:
        return False
    if ask_yesno(
        win, "Make your vault much harder to steal?",
        "Add a Secret Key: a second, random key kept OUTSIDE your database and backups. "
        "Even if someone steals those files and knows (or guesses) your master password, "
        "they still cannot open them.\n\nYou will get a one-time Emergency Kit to store offline.",
        icon="\U0001F6E1", icon_color="#6D4AFF",
        yes_label="Set it up now", no_label="Remind me later", accent_type="primary",
    ):
        enable_secret_key_flow(controller)
        return True
    set_meta_value("sk_nudge_snooze_until", time.time() + 7 * 86400)
    return False


def recover_with_secret_key(parent, prompt_prefix=""):
    """
    Asks the person to type their Emergency Kit key. Returns bytes, or None if cancelled.
    Used when the local DPAPI-protected copy is missing (new PC, reinstalled Windows, ...).
    """
    while True:
        text = ask_string(
            parent, "Secret Key required",
            (prompt_prefix + "\n\n" if prompt_prefix else "") +
            "This vault is protected by a Secret Key. Enter the key from your Emergency Kit "
            "(format PV1-XXXX-XXXX-...):",
            password=False, ok_label="Continue", placeholder="PV1-XXXX-XXXX-XXXX-XXXX-XXXX-XXXX-XXXX"
        )
        if text is None:
            return None
        try:
            return secretkey.parse_secret(text)
        except secretkey.SecretKeyError as exc:
            show_error(parent, "Invalid Secret Key", str(exc))


def _not_on_this_device(win):
    show_warning(
        win, "Not stored on this device",
        "This device does not have the Secret Key saved. Use the Emergency Kit you saved "
        "when you set it up (sign in once and enter it when asked)."
    )


def show_emergency_kit_flow(controller):
    """Settings -> Secret Key -> Show Emergency Kit (master password + 2FA first)."""
    win = _win(controller)
    if getattr(controller, "fake_mode", False):
        return
    if not get_kdf_params().get("sk"):
        show_info(win, "Not enabled", "This vault does not use a Secret Key.")
        return
    from gui.auth_controller import verify_user_identity
    if not verify_user_identity(controller, "show your Emergency Kit"):
        return
    secret = secretkey.load_local_secret()
    if not secret:
        _not_on_this_device(win)
        return
    EmergencyKitDialog(win, secretkey.format_secret(secret), mode="view").exec()


def verify_emergency_kit_flow(controller):
    """Settings -> Secret Key -> Verify my copy: is the saved copy the REAL key?"""
    win = _win(controller)
    if getattr(controller, "fake_mode", False):
        return
    secret = secretkey.load_local_secret()
    if not secret:
        _not_on_this_device(win)
        return
    text = ask_string(
        win, "Verify your Emergency Kit",
        "Type or paste the key from your saved copy (PV1-XXXX-XXXX-...):",
        password=False, ok_label="Check", placeholder="PV1-XXXX-XXXX-XXXX-XXXX-XXXX-XXXX-XXXX"
    )
    if not text:
        return
    if emergency_kit_matches(secret, text):
        show_info(win, "Your copy is correct", "\u2705 This is the key that protects your vault.", type="success")
    else:
        show_error(win, "Does not match",
                   "This is NOT the key that protects your vault (or it has a typing mistake).\n\n"
                   "Use 'Show Emergency Kit' and correct your saved copy now.")
