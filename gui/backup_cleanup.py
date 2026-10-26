"""Offer to delete older backup files that are still protected by the PREVIOUS key."""
from gui.modern_dialogs import ask_yesno, show_info
from core.backup import list_stale_backups, delete_backup_files
from core.config import BACKUP_DIR


def offer_stale_backup_cleanup(parent, reason):
    """reason: short text such as 'changing your master password'. Returns number deleted."""
    stale = list_stale_backups(BACKUP_DIR)
    if not stale:
        return 0
    names = "\n".join("  \u2022 " + p.replace("\\", "/").split("/")[-1] for p in stale[:8])
    more = f"\n  ...and {len(stale) - 8} more" if len(stale) > 8 else ""
    if not ask_yesno(
        parent, "Delete older backups?",
        f"After {reason}, these backup files are still protected only by your PREVIOUS key:\n\n"
        f"{names}{more}\n\nDelete them now? (Cloud version history, e.g. OneDrive, must be "
        "cleared separately.)",
        yes_label="Delete them", no_label="Keep for now", accent_type="danger",
    ):
        return 0
    removed = delete_backup_files(stale)
    show_info(parent, "Done", f"Deleted {removed} older backup file(s).")
    return removed
