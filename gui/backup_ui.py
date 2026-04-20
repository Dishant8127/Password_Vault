from tkinter import filedialog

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
def manual_backup(self):
    if self.fake_mode:
        return

    try:
        path = auto_export_backup(self.fernet)
        rotate_backups(BACKUP_DIR, BACKUP_KEEP)
        
        backup_msg = "Backup saved to OneDrive"
        if "OneDrive" not in BACKUP_DIR:
            backup_msg = f"Backup saved: {BACKUP_DIR.split('/')[-1]}"
        
        show_toast(
            self.root,
            backup_msg,
            "info",
            image="icon_backup.png",
            duration=3000
        )
    except Exception as e:
        show_toast(
            self.root,
            f"❌ Backup failed: {str(e)[:50]}",
            "warning",
            duration=4000
        )


def gui_export(self):
    if self.fake_mode:
        return

    out = filedialog.asksaveasfilename(
        title="Export Encrypted Vault",
        defaultextension=".vault",
        filetypes=[("Vault file", "*.vault")]
    )

    if not out:
        return

    try:
        export_encrypted_file(self.fernet, out)
        show_toast(
            self.root,
            f"✅ Vault exported successfully",
            "success",
            duration=3000
        )
    except Exception as e:
        show_toast(
            self.root,
            f"❌ Export failed: {str(e)[:50]}",
            "warning",
            duration=4000
        )


def gui_import(self):
    if self.fake_mode:
        return

    infile = filedialog.askopenfilename(
        title="Import Encrypted Vault",
        filetypes=[("Vault file", "*.vault")]
    )

    if not infile:
        return

    try:
        count = import_encrypted_file(self.fernet, infile)
        
        self.data_stale = True
        refresh_list(self)
        try:
            auto_export_backup(self.fernet)
            rotate_backups(BACKUP_DIR, BACKUP_KEEP)
        except:
            pass
            
        show_toast(
            self.root,
            f"✅ Imported {count} entries",
            "success",
            duration=3000
        )
    except Requires2FAError:
        otp_dlg = ModernOTPDialog(
            self.root,
            "Backup is 2FA Protected",
            "This backup requires 2FA to be imported.\nEnter its 6-digit OTP or a Recovery Code:"
        )
        self.root.wait_window(otp_dlg)
        otp = otp_dlg.result
        
        if not otp:
            return
            
        try:
            count = import_encrypted_file(self.fernet, infile, otp_code=otp)
            self.data_stale = True
            refresh_list(self)
            try:
                auto_export_backup(self.fernet)
                rotate_backups(BACKUP_DIR, BACKUP_KEEP)
            except:
                pass
                
            show_toast(
                self.root,
                f"✅ Imported {count} entries",
                "success",
                duration=3000
            )
        except Invalid2FAError:
            show_toast(
                self.root,
                "❌ Invalid backup OTP code.",
                "warning",
                duration=4000
            )
        except Exception as e:
            show_toast(
                self.root,
                f"❌ Import failed: {str(e)[:50]}",
                "warning",
                duration=4000
            )
            
    except Exception as e:
        show_toast(
            self.root,
            f"❌ Import failed: {str(e)[:50]}",
            "warning",
            duration=4000
        )

