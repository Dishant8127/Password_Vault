# gui/backup_ui.py

from tkinter import filedialog

from core.config import BACKUP_DIR, BACKUP_KEEP
from core.backup import (
    auto_export_backup,
    rotate_backups,
    export_encrypted_file,
    import_encrypted_file,
)

from gui.vault_actions import refresh_list
from gui.toast import show_toast


# -----------------------------------------------------
# BACKUP / RESTORE
# -----------------------------------------------------
def manual_backup(self):
    if self.fake_mode:
        return
    try:
        path = auto_export_backup(self.fernet)
        rotate_backups(BACKUP_DIR, BACKUP_KEEP)
        
        # Check if backup is in OneDrive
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
        refresh_list(self)
        show_toast(
            self.root,
            f"✅ Imported {count} entries",
            "success",
            duration=3000
        )
    except Exception as e:
        show_toast(
            self.root,
            f"❌ Import failed: {str(e)[:50]}",
            "warning",
            duration=4000
        )

