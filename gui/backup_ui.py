from PyQt6.QtWidgets import QFileDialog

from core.config import BACKUP_DIR, BACKUP_KEEP
from core.backup import (
    auto_export_backup,
    rotate_backups,
    export_encrypted_file,
    import_encrypted_file,
    Requires2FAError,
    Invalid2FAError
)

from gui.vault_actions import refresh_list
from gui.toast import show_toast
from gui.auth_controller import verify_user_identity
from gui.modern_dialogs import ModernOTPDialog, ask_string, ask_yesno
from gui.secret_key_ui import recover_with_secret_key
from core.crypto import SecretKeyRequired

# -----------------------------------------------------
# BACKUP / RESTORE
# -----------------------------------------------------
def manual_backup(root_window, fernet):
    try:
        path = auto_export_backup(fernet)
        if path is None:
            show_toast(root_window, "Cloud backup is disabled until a Secret Key is added.",
                       "warning", duration=5000)
            return
        rotate_backups(BACKUP_DIR, BACKUP_KEEP)
        
        backup_msg = "Backup saved to OneDrive"
        if "OneDrive" not in BACKUP_DIR:
            backup_msg = "Backup saved"
        
        show_toast(
            root_window,
            backup_msg,
            "info",
            image="icon_backup.png",
            duration=3000
        )
    except Exception as e:
        show_toast(
            root_window,
            "❌ Backup failed. Check that the backup folder is writable.",
            "warning",
            duration=4000
        )

def _reauth(controller, action):
    """Master password (+ 2FA when enabled) before anything leaves or enters the vault."""
    if controller is None:
        return True
    return verify_user_identity(controller, action)


def gui_export(root_window, fernet, controller=None):
    if not _reauth(controller, "export your vault"):
        return
    out, _ = QFileDialog.getSaveFileName(
        root_window,
        "Export Encrypted Vault",
        "",
        "Vault file (*.vault)"
    )

    if not out:
        return

    if not out.endswith(".vault"):
        out += ".vault"

    try:
        export_encrypted_file(fernet, out)
        show_toast(
            root_window,
            f"✅ Vault exported successfully",
            "success",
            duration=3000
        )
    except Exception as e:
        show_toast(
            root_window,
            f"❌ Export failed: {str(e)[:50]}",
            "warning",
            duration=4000
        )

def gui_import(root_window, fernet, controller=None):
    if not _reauth(controller, "import a vault file"):
        return
    infile, _ = QFileDialog.getOpenFileName(
        root_window,
        "Import Encrypted Vault",
        "",
        "Vault file (*.vault)"
    )

    if not infile:
        return

    # The backup file carries its own KDF salt / master password, so ask for
    # the password it was created with instead of assuming the current vault key.
    backup_password = ask_string(
        root_window, "Backup Password",
        "Enter the master password this backup file was created with:",
        password=True, allow_empty=False
    )
    if not backup_password:
        return

    # The backup also holds the settings that were active when it was made
    # (2FA, alert email, SMTP, auto-lock, categories, theme).
    restore_settings = ask_yesno(
        root_window, "Restore Settings Too?",
        "This backup also contains everything else from that time:\n"
        "settings (2FA, alert email, SMTP, auto-lock, categories, theme),\n"
        "password history, decoy vault and audit/login history.\n\n"
        "Restore them as well?",
        yes_label="Passwords + Settings",
        no_label="Passwords Only",
        accent_type="info"
    )

    secret_key = None
    try:
        count, skipped = import_encrypted_file(fernet, infile, backup_password=backup_password,
                                               restore_settings=restore_settings, secret_key=secret_key)
        
        if controller:
            controller.data_stale = True
            refresh_list(controller)
            
        try:
            auto_export_backup(fernet)
            rotate_backups(BACKUP_DIR, BACKUP_KEEP)
        except Exception:
            pass
            
        msg = f"✅ Imported {count} new entries"
        if skipped:
            msg += f" · {skipped} already in your vault"
        show_toast(
            root_window,
            msg,
            "success",
            duration=4000
        )
    except Requires2FAError:
        otp_dlg = ModernOTPDialog(
            root_window,
            "Backup is 2FA Protected",
            "This backup requires 2FA to be imported.\nEnter its 6-digit OTP or a Recovery Code:"
        )
        otp_dlg.exec()
        otp = getattr(otp_dlg, 'result', None)
        
        if not otp:
            return
            
        try:
            count, skipped = import_encrypted_file(fernet, infile, otp_code=otp, backup_password=backup_password,
                                                    restore_settings=restore_settings)
            
            if controller:
                controller.data_stale = True
                refresh_list(controller)
                
            try:
                auto_export_backup(fernet)
                rotate_backups(BACKUP_DIR, BACKUP_KEEP)
            except Exception:
                pass
                
            msg = f"✅ Imported {count} new entries"
            if skipped:
                msg += f" · {skipped} already in your vault"
            show_toast(
                root_window,
                msg,
                "success",
                duration=4000
            )
        except Invalid2FAError:
            show_toast(
                root_window,
                "❌ Invalid backup OTP code.",
                "warning",
                duration=4000
            )
        except Exception as e:
            show_toast(
                root_window,
                f"❌ Import failed: {str(e)[:50]}",
                "warning",
                duration=4000
            )
            
    except SecretKeyRequired:
        secret_key = recover_with_secret_key(root_window, "This backup was protected with a Secret Key.")
        if not secret_key:
            return
        try:
            count, skipped = import_encrypted_file(fernet, infile, backup_password=backup_password,
                                                   restore_settings=restore_settings, secret_key=secret_key)
            if controller:
                controller.data_stale = True
                refresh_list(controller)
            try:
                auto_export_backup(fernet)
                rotate_backups(BACKUP_DIR, BACKUP_KEEP)
            except Exception:
                pass
            msg = f"✅ Imported {count} new entries"
            if skipped:
                msg += f" · {skipped} already in your vault"
            show_toast(root_window, msg, "success", duration=4000)
        except Exception as e:
            show_toast(root_window, f"❌ Import failed: {str(e)[:50]}", "warning", duration=4000)
    except ValueError:
        show_toast(
            root_window,
            "❌ Incorrect master password for this backup",
            "warning",
            duration=4000
        )
    except Exception as e:
        show_toast(
            root_window,
            f"❌ Import failed: {str(e)[:50]}",
            "warning",
            duration=4000
        )


def gui_csv_import(root_window, fernet, controller=None):
    """Import from Chrome / Firefox / Bitwarden CSV export."""
    if not _reauth(controller, "import passwords"):
        return
    infile, _ = QFileDialog.getOpenFileName(
        root_window,
        "Import from Browser / Bitwarden",
        "",
        "CSV files (*.csv)"
    )
    if not infile:
        return

    try:
        from core.csv_import import import_csv
        count, fmt = import_csv(fernet, infile, fake=getattr(controller, 'fake_mode', False))

        if controller:
            controller.data_stale = True
            refresh_list(controller)

        fmt_names = {"chrome": "Chrome", "firefox": "Firefox", "bitwarden": "Bitwarden"}
        label = fmt_names.get(fmt, fmt.title())
        show_toast(
            root_window,
            f"✅ Imported {count} entries from {label}",
            "success",
            duration=3500
        )
        if ask_yesno(
            root_window, "Delete the CSV file?",
            "That CSV file contains your passwords in PLAIN TEXT. Delete it now?\n\n"
            "(Best effort: copies on SSDs, in cloud-synced folders or in the Recycle Bin may remain.)",
            yes_label="Delete it now", no_label="Keep it", accent_type="danger"
        ):
            from core.utils import secure_delete
            if not secure_delete(infile):
                show_toast(root_window, "Could not delete the file. Delete it manually.", "warning", duration=4000)
    except ValueError as e:
        show_toast(root_window, f"❌ {e}", "warning", duration=5000)
    except Exception as e:
        show_toast(
            root_window,
            f"❌ CSV import failed: {str(e)[:60]}",
            "warning",
            duration=4000
        )
