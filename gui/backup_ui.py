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
from gui.modern_dialogs import ModernOTPDialog

# -----------------------------------------------------
# BACKUP / RESTORE
# -----------------------------------------------------
def manual_backup(root_window, fernet):
    try:
        path = auto_export_backup(fernet)
        rotate_backups(BACKUP_DIR, BACKUP_KEEP)
        
        backup_msg = "Backup saved to OneDrive"
        if "OneDrive" not in BACKUP_DIR:
            backup_msg = f"Backup saved: {BACKUP_DIR.split('/')[-1]}"
        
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
            f"❌ Backup failed: {str(e)[:50]}",
            "warning",
            duration=4000
        )

def gui_export(root_window, fernet):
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
    infile, _ = QFileDialog.getOpenFileName(
        root_window,
        "Import Encrypted Vault",
        "",
        "Vault file (*.vault)"
    )

    if not infile:
        return

    try:
        count = import_encrypted_file(fernet, infile)
        
        if controller:
            controller.data_stale = True
            refresh_list(controller)
            
        try:
            auto_export_backup(fernet)
            rotate_backups(BACKUP_DIR, BACKUP_KEEP)
        except:
            pass
            
        show_toast(
            root_window,
            f"✅ Imported {count} entries",
            "success",
            duration=3000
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
            count = import_encrypted_file(fernet, infile, otp_code=otp)
            
            if controller:
                controller.data_stale = True
                refresh_list(controller)
                
            try:
                auto_export_backup(fernet)
                rotate_backups(BACKUP_DIR, BACKUP_KEEP)
            except:
                pass
                
            show_toast(
                root_window,
                f"✅ Imported {count} entries",
                "success",
                duration=3000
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
            
    except Exception as e:
        show_toast(
            root_window,
            f"❌ Import failed: {str(e)[:50]}",
            "warning",
            duration=4000
        )


def gui_csv_import(root_window, fernet, controller=None):
    """Import from Chrome / Firefox / Bitwarden CSV export."""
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
    except ValueError as e:
        show_toast(root_window, f"❌ {e}", "warning", duration=5000)
    except Exception as e:
        show_toast(
            root_window,
            f"❌ CSV import failed: {str(e)[:60]}",
            "warning",
            duration=4000
        )
