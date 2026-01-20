# gui/vault_actions.py

import sqlite3
from tkinter import simpledialog
from gui.modern_dialogs import ask_yesno
from gui.toast import show_toast

from core.database import (
    DB_FILE,
    fetch_all_entries,
    add_entry_db,
    update_entry_db,
    delete_entry_db,
)

from core.crypto import encrypt_entry, decrypt_entry

# Optional decoy support
try:
    from core.decoy import safe_decrypt_fake
except ImportError:
    safe_decrypt_fake = None

from core.utils import (
    copy_and_clear,
    generate_password,
    utc_to_ist_display,
    time_ago,
    mask_login,
    password_strength_score,
    get_strength_display,
)

from core.config import (
    BACKUP_DIR,
    BACKUP_KEEP,
    CLIPBOARD_CLEAR_SEC,
)

from core.backup import auto_export_backup, rotate_backups
from gui.dialogs import AddEditDialog
from gui.toast import show_toast
from gui.auth_controller import reset_idle_timer
import hashlib


# -----------------------------------------------------
# SEARCH / LIST
# -----------------------------------------------------
def clear_search(self):
    self.search_var.set("")
    if hasattr(self, 'category_filter_var'):
        self.category_filter_var.set("All")
    if hasattr(self, 'favorites_only_var'):
        self.favorites_only_var.set(False)
    refresh_list(self)


def refresh_list(self):
    # 🔐 HARD GUARD: never lock during refresh
    if hasattr(self, "_is_refreshing") and self._is_refreshing:
        return

    self._is_refreshing = True
    
    try:
        # Disable idle timer temporarily to be safe from event backlog
        was_locked_id = getattr(self, "lock_after_id", None)
        if was_locked_id:
            try:
                 self.root.after_cancel(was_locked_id)
                 self.lock_after_id = None
            except Exception:
                 pass

        for r in self.tree.get_children():
            self.tree.delete(r)

        rows = fetch_all_entries(fake=self.fake_mode)
        search_term = self.search_var.get().lower() if hasattr(self, 'search_var') else ""
        category_filter = getattr(self, 'category_filter_var', None)
        selected_category = category_filter.get() if category_filter else "All"
        favorites_only = getattr(self, 'favorites_only_var', None)
        show_favorites_only = favorites_only.get() if favorites_only else False
        
        # Collect entries with their favorite status for sorting
        entries_data = []

        # Initialize cache if strictly necessary (though best done in __init__)
        if not hasattr(self, 'entry_cache'):
            self.entry_cache = {}

        for id_, _, blob in rows:
            try:
                # Check cache first (Instant load for existing items)
                cached = self.entry_cache.get(id_)
                if cached and cached['blob'] == blob:
                    payload = cached['payload']
                else:
                    # Decrypt and update cache
                    payload = (
                        safe_decrypt_fake(self.fernet, blob)
                        if self.fake_mode and safe_decrypt_fake
                        else decrypt_entry(self.fernet, blob)
                    )
                    self.entry_cache[id_] = {'blob': blob, 'payload': payload}
            except Exception:
                continue
            
            # Filter by favorites only
            if show_favorites_only:
                if not payload.get("favorite", False):
                    continue
            
            # Filter by category (default to "Personal" if not set)
            if selected_category != "All":
                entry_category = payload.get("category") or "Personal"
                if entry_category != selected_category:
                    continue
            
            # Smart search - matches Service, Username, Notes, and Tags
            if search_term:
                service = payload.get("service", "").lower()
                login = payload.get("login", "").lower()
                notes = payload.get("notes", "").lower()
                tags = payload.get("tags", [])
                
                # Convert tags to string for searching
                if isinstance(tags, list):
                    tags_str = " ".join([tag.lower() for tag in tags if tag])
                else:
                    tags_str = str(tags).lower() if tags else ""
                
                # Check if search term matches any field
                matches = (
                    search_term in service or
                    search_term in login or
                    search_term in notes or
                    search_term in tags_str
                )
                
                if not matches:
                    continue
            
            # Store entry data for sorting
            is_favorite = payload.get("favorite", False)
            entries_data.append({
                "id": id_,
                "blob": blob,
                "payload": payload,
                "is_favorite": is_favorite
            })
        
        # Sort: favorites first, then by service name
        entries_data.sort(key=lambda x: (not x["is_favorite"], x["payload"].get("service", "").lower()))
        
        # Insert entries (favorites first)
        match_count = 0
        for entry_data in entries_data:
            payload = entry_data["payload"]
            id_ = entry_data["id"]
            is_favorite = entry_data["is_favorite"]
            
            # Get values
            favorite = "⭐" if is_favorite else ""
            service = payload.get("service", "")
            login = mask_login(payload.get("login", ""))
            password = payload.get("password", "")
            strength_score = password_strength_score(password)
            strength_emoji, strength_str = get_strength_display(strength_score)
            strength_display = f"{strength_emoji} {strength_str}"
            
            # Use updated_at if available, otherwise created_at
            updated_time = payload.get("updated_at") or payload.get("created_at", "")
            updated = time_ago(updated_time)

            # Select icon based on score
            icon = self.icons.get('dot_red')
            if strength_score >= 80:
                icon = self.icons.get('dot_green')
            elif strength_score >= 50:
                icon = self.icons.get('dot_yellow')

            self.tree.insert(
                "",
                "end",
                iid=str(id_),
                text=strength_str,
                image=icon,
                values=(
                    id_,
                    favorite,
                    service,
                    login,
                    updated,
                ),
            )
            match_count += 1
        
            # Update result count if label exists
            if hasattr(self, 'result_count_label'):
                if match_count == 0:
                    self.result_count_label.config(text="No results found")
                elif search_term or selected_category != "All":
                    self.result_count_label.config(text=f"Showing {match_count} result{'s' if match_count != 1 else ''}")
                else:
                    self.result_count_label.config(text=f"Total: {match_count} password{'s' if match_count != 1 else ''}")
    
    finally:
        self._is_refreshing = False
        
        # Restart idle timer (Correctly calling the imported function)
        try:
            reset_idle_timer(self)
        except Exception:
            pass


# -----------------------------------------------------
# DUPLICATE PASSWORD DETECTION
# -----------------------------------------------------
def check_duplicate_password(self, password, exclude_id=None):
    """
    Check if password is already used in other accounts.
    Returns list of service names using the same password.
    
    Args:
        password: Password to check
        exclude_id: Entry ID to exclude from check (for edits)
    
    Returns:
        List of service names using the same password
    """
    if not password:
        return []
    
    # Hash password for comparison (more secure than plain text comparison)
    password_hash = hashlib.sha256(password.encode()).hexdigest()
    
    duplicates = []
    # Optimized: Use cache if available
    if hasattr(self, 'entry_cache') and self.entry_cache:
        # User cache which is O(1) loop instead of DB decrypt O(N)
        for id_, data in self.entry_cache.items():
            if exclude_id and id_ == exclude_id:
                continue
            
            payload = data.get('payload', {})
            entry_password = payload.get("password", "")
            if entry_password:
                 entry_hash = hashlib.sha256(entry_password.encode()).hexdigest()
                 if entry_hash == password_hash:
                     service = payload.get("service", "Unknown")
                     duplicates.append(service)
        return duplicates

    # Fallback to DB (slow) if cache empty
    rows = fetch_all_entries(fake=self.fake_mode)
    
    for id_, _, blob in rows:
        # Skip the entry being edited
        if exclude_id and id_ == exclude_id:
            continue
        
        try:
            payload = (
                safe_decrypt_fake(self.fernet, blob)
                if self.fake_mode and safe_decrypt_fake
                else decrypt_entry(self.fernet, blob)
            )
            
            entry_password = payload.get("password", "")
            if entry_password:
                entry_hash = hashlib.sha256(entry_password.encode()).hexdigest()
                if entry_hash == password_hash:
                    service = payload.get("service", "Unknown")
                    duplicates.append(service)
        except Exception:
            continue
    
    return duplicates


# -----------------------------------------------------
# PERFORMANCE HELPERS
# -----------------------------------------------------

    
    # Update cache explicitly so next refresh is faster
    # We need to encrypt it to blob if we want to cache it properly? 
    # Actually we can just wait for next refresh to fill cache or cache the payload now.
    # But cache stores {blob, payload}. We don't have the blob here unless we encrypt.
    # It's fine, cache is for read.


import threading
def run_backup_silent(self):
    """
    Run backup in a background thread to prevent UI freeze.
    """
    def _target():
        try:
            auto_export_backup(self.fernet)
            rotate_backups(BACKUP_DIR, BACKUP_KEEP)
            
            # Optional: Update UI or toast from main thread if needed
            def sync_status():
                 if hasattr(self, 'root') and self.root:
                     self.root.title("Encrypted Password Vault — Backup synced")
            
            self.root.after(0, sync_status)
        except Exception:
            pass

    threading.Thread(target=_target, daemon=True).start()


# -----------------------------------------------------
# CRUD
# -----------------------------------------------------
def add_dialog(self):
    dlg = AddEditDialog(self.root, None, self.fernet)
    # Defer processing to prevent UI freeze on close
    if dlg.result:
        def process_result():
            # Force immediate UI loop update to close dialog visually
            self.root.update_idletasks()
            
            password = dlg.result.get("password", "")
            
            # Check for weak password
            if password:
                from core.utils import password_strength_score
                strength = password_strength_score(password)
                if strength < 50:
                    show_toast(
                        self.root,
                        "⚠ Weak password detected",
                        "warning",
                        duration=4000
                    )
                
                # Check for duplicate password
                duplicates = check_duplicate_password(self, password)
                if duplicates:
                    count = len(duplicates)
                    services = ", ".join(duplicates[:3])  # Show first 3
                    if count > 3:
                        services += f" and {count - 3} more"
                    show_toast(
                        self.root,
                        f"⚠ This password is already used in {count} account{'s' if count > 1 else ''}: {services}",
                        "warning",
                        duration=5000
                    )
            
            # 1. DB Insert (Main Thread - fast enough for single insert)
            # Access underlying DB add to get ID? 
            # add_entry_db doesn't return ID currently.
            # We need ID for the treeview.
            # Let's Modify add_entry_db to return ID or query it.
            # actually add_entry_db in core/database.py uses simple insert.
            # We can query 'last_insert_rowid()'.
            
            # For now, let's just insert into DB. 
            # To get ID we might need to modify core or query MAX(id).
            # Querying MAX(id) is safe enough here since we are single user.
            
            # 1. DB Insert (Main Thread - fast enough for single insert)
            new_id = add_entry_db(self.fernet, dlg.result, fake=self.fake_mode)
            
            # (Old SELECT MAX(id) logic removed)

            # 2. Refresh List (Ensure consistency)
            refresh_list(self)
            
            # 3. Highlight New Entry
            try:
                self.tree.see(str(new_id))
                self.tree.selection_set(str(new_id))
                self.tree.focus(str(new_id))
            except Exception:
                pass

            # 4. Background Backup
            if not self.fake_mode:
                run_backup_silent(self)

            show_toast(
                self.root,
                "✅ Entry added successfully",
                "success",
                duration=2000
            )

        # Process immediately to prevent visual "blimp"/flash
        process_result()


def edit_selected(self):
    entry_id = get_selected_id(self)
    if not entry_id:
        return

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    table = "fake_entries" if self.fake_mode else "entries"
    c.execute(f"SELECT data FROM {table} WHERE id = ?", (entry_id,))
    blob = c.fetchone()[0]
    conn.close()

    payload = (
        safe_decrypt_fake(self.fernet, blob)
        if self.fake_mode and safe_decrypt_fake
        else decrypt_entry(self.fernet, blob)
    )

    dlg = AddEditDialog(self.root, payload, self.fernet)
    if dlg.result:
        password = dlg.result.get("password", "")
        
        # Check for weak password
        if password:
            from core.utils import password_strength_score
            strength = password_strength_score(password)
            if strength < 50:
                show_toast(
                    self.root,
                    "⚠ Weak password detected",
                    "warning",
                    duration=4000
                )
            
            # Check for duplicate password (exclude current entry)
            duplicates = check_duplicate_password(self, password, exclude_id=entry_id)
            if duplicates:
                count = len(duplicates)
                services = ", ".join(duplicates[:3])  # Show first 3
                if count > 3:
                    services += f" and {count - 3} more"
                show_toast(
                    self.root,
                    f"⚠ This password is already used in {count} account{'s' if count > 1 else ''}: {services}",
                    "warning",
                    duration=5000
                )
        
        update_entry_db(
            entry_id,
            encrypt_entry(self.fernet, dlg.result),
            fake=self.fake_mode,
        )
        
        # Refresh list to ensure consistency
        refresh_list(self)
        
        # Restore selection
        try:
            self.tree.see(str(entry_id))
            self.tree.selection_set(str(entry_id))
            self.tree.focus(str(entry_id))
        except Exception:
            pass
        
        # Remove from cache to force reload next time if needed
        if hasattr(self, 'entry_cache') and entry_id in self.entry_cache:
            del self.entry_cache[entry_id]

        if not self.fake_mode:
             run_backup_silent(self)

        show_toast(
            self.root,
            "✅ Entry updated successfully",
            "success",
            duration=2000
        )


def delete_selected(self):
    entry_id = get_selected_id(self)
    if not entry_id:
        return

    from gui.modern_dialogs import ask_string
    confirm = ask_string(self.root, "Confirm Deletion", "Type DELETE to confirm:")
    if confirm != "DELETE":
        return

    delete_entry_db(entry_id, fake=self.fake_mode)
    
    # Refresh list to ensure consistency and update counts
    refresh_list(self)
    
    # Remove from cache
    if hasattr(self, 'entry_cache') and entry_id in self.entry_cache:
        del self.entry_cache[entry_id]
        
    if not self.fake_mode:
         run_backup_silent(self)

    show_toast(
        self.root,
        "🗑️ Entry deleted",
        "success",
        duration=2000
    )


def _post_change(self):
    if not self.fake_mode:
        try:
            auto_export_backup(self.fernet)
            rotate_backups(BACKUP_DIR, BACKUP_KEEP)
            # Show toast for auto-backup (only if OneDrive detected)
            if "OneDrive" in BACKUP_DIR:
                show_toast(
                    self.root,
                    "Auto-backup saved to OneDrive",
                    "info",
                    duration=2000
                )
        except Exception:
            pass  # Silent fail for auto-backup
    refresh_list(self)


# -----------------------------------------------------
# HELPERS
# -----------------------------------------------------
def get_selected_id(self):
    sel = self.tree.selection()
    return int(self.tree.item(sel[0])["values"][0]) if sel else None

def view_selected(self):
    entry_id = get_selected_id(self)
    if not entry_id:
        return

    import tkinter as tk
    from tkinter import ttk

    # fetch encrypted data
    import sqlite3
    from core.database import DB_FILE
    from core.crypto import decrypt_entry

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    table = "fake_entries" if self.fake_mode else "entries"
    c.execute(f"SELECT data FROM {table} WHERE id = ?", (entry_id,))
    blob = c.fetchone()[0]
    conn.close()

    payload = decrypt_entry(self.fernet, blob)

    # ---------------- UI ----------------
    # Single popup policy: Close existing if open
    if getattr(self, 'details_window', None) and self.details_window.winfo_exists():
        self.details_window.destroy()

    win = tk.Toplevel(self.root)
    self.details_window = win
    win.title("Entry Details")
    win.resizable(False, False)
    
    # Make modal (block interaction with main window)
    win.transient(self.root)
    win.grab_set()
    win.focus_force()
    
    # Bind Exit Keys
    win.bind("<Return>", lambda e: win.destroy())
    win.bind("<Escape>", lambda e: win.destroy())

    # Apply Title Bar Theme
    from gui.theme import get_theme, apply_title_bar_theme, THEMES
    current_theme = get_theme()
    win.update() # Ensure HWND valid
    apply_title_bar_theme(win, current_theme == "dark")
    
    # Fix Window Background (prevents white footer)
    bg_color = THEMES[current_theme]["bg"]
    win.configure(bg=bg_color)

    frm = ttk.Frame(win, padding=10)
    frm.pack(fill="both", expand=True)

    row = 0
    password_value = payload.get("password", "")
    password_var = tk.StringVar(value="********")

    for key, value in payload.items():
        ttk.Label(frm, text=f"{key}:").grid(row=row, column=0, sticky="w", pady=3)

        if key == "password":
            ttk.Label(frm, textvariable=password_var).grid(row=row, column=1, sticky="w")

            def toggle_password():
                if password_var.get() == "********":
                    password_var.set(password_value)

                    # ⏱ Auto-hide after 10 seconds
                    def auto_hide():
                        if password_var.get() == password_value:
                            password_var.set("********")

                    win.after(10_000, auto_hide)

                else:
                    password_var.set("********")

            ttk.Button(frm, text="Show / Hide", command=toggle_password).grid(
                row=row, column=2, padx=6
            )

            ttk.Button(
                frm,
                text="Copy",
                command=lambda: copy_and_clear(password_value)
            ).grid(row=row, column=3, padx=6)

        else:
            ttk.Label(frm, text=str(value)).grid(row=row, column=1, sticky="w", columnspan=3)

        row += 1

    ttk.Button(win, text="Close", command=win.destroy).pack(pady=6)


def copy_password_selected(self):
    entry_id = get_selected_id(self)
    if not entry_id:
        return

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    table = "fake_entries" if self.fake_mode else "entries"
    c.execute(f"SELECT data FROM {table} WHERE id = ?", (entry_id,))
    blob = c.fetchone()[0]
    conn.close()

    payload = (
        safe_decrypt_fake(self.fernet, blob)
        if self.fake_mode and safe_decrypt_fake
        else decrypt_entry(self.fernet, blob)
    )

    copy_and_clear(payload.get("password", ""))
    show_toast(
        self.root,
        f"Password copied ({CLIPBOARD_CLEAR_SEC}s)",
        "success",
        duration=2000
    )


# -----------------------------------------------------
# PASSWORD GENERATOR
# -----------------------------------------------------
def show_generated(self):
    pwd = generate_password()
    if ask_yesno(
        self.root,
        "Generated Password",
        f"{pwd}\n\nCopy to clipboard?"
    ):
        copy_and_clear(pwd)

