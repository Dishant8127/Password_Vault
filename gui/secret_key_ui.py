"""
Secret Key setup / recovery UI.

Deliberately built from the SAME dialog primitives already used elsewhere
(ModernDialog, ModernInputDialog's helpers, show_error/show_info/ask_yesno) so this
feature does not introduce a new visual style.
"""
from PyQt6.QtWidgets import QVBoxLayout, QHBoxLayout, QLabel, QFrame
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont

from gui.modern_dialogs import ModernDialog, show_error, show_info, show_warning, ask_yesno, ask_string
from gui.theme import get_theme, get_theme_colors
from gui.components.buttons import ModernButton
from core.utils import copy_and_clear
from core import secretkey
from core.database import get_kdf_params, load_salt, DB_FILE
from core.rekey import enable_secret_key


def _win(controller):
    return getattr(controller, "root_window", None) or getattr(controller, "root", None)


class EmergencyKitDialog(ModernDialog):
    """Shows the Secret Key exactly once, in the same style as other info dialogs."""

    def __init__(self, parent, secret_text):
        super().__init__(parent, "Your Emergency Kit", width=560, height=420)
        self.secret_text = secret_text
        self.acknowledged = False
        self._build()

    def _build(self):
        colors = self.theme_colors
        layout = self.container_layout

        warn = QLabel("⚠️ Save this somewhere SAFE and OFFLINE. It is shown only once.")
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

        btn_row = QHBoxLayout()
        copy_btn = ModernButton(self, text="📋 Copy", command=self._copy, width=140, height=38)
        btn_row.addWidget(copy_btn)
        btn_row.addStretch()
        done_btn = ModernButton(self, text="I've saved it - Continue", command=self._confirm,
                                width=220, height=38)
        btn_row.addWidget(done_btn)
        layout.addLayout(btn_row)

    def _copy(self):
        copy_and_clear(self.secret_text, timeout=30)

    def _confirm(self):
        if ask_yesno(
            self, "Confirm",
            "Have you saved the Secret Key somewhere safe and offline?",
            yes_label="Yes, I saved it", no_label="Not yet"
        ):
            self.acknowledged = True
            self.accept()


def _propagate_fernet(controller, new_f):
    """Every screen keeps its own `fernet`; all of them must switch to the new key at once."""
    controller.fernet = new_f
    if hasattr(controller, "findChildren"):
        from PyQt6.QtCore import QObject
        for obj in controller.findChildren(QObject):
            if hasattr(obj, "fernet"):
                try:
                    obj.fernet = new_f
                except RuntimeError:
                    pass


def _show_kit(controller, secret: bytes) -> bool:
    dlg = EmergencyKitDialog(_win(controller), secretkey.format_secret(secret))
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

    try:
        new_f = enable_secret_key(pw, controller.fernet, DB_FILE, get_kdf_params(), load_salt(), secret)
    except Exception as exc:
        show_error(win, "Failed", f"Could not enable the Secret Key: {exc}\nYour vault was not changed.")
        return

    _propagate_fernet(controller, new_f)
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
    show_info(win, "Secret Key enabled",
             "Your vault is now protected by your master password AND this Secret Key.")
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
