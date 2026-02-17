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



        rows = fetch_all_entries(fake=self.fake_mode)
        raw_search = self.search_var.get().lower() if hasattr(self, 'search_var') else ""
        search_term = raw_search if raw_search != "search by service or email..." else ""
        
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
            
            # Filter by Old Passwords only
            old_passwords_only = getattr(self, 'old_passwords_only_var', None)
            show_old_only = old_passwords_only.get() if old_passwords_only else False
            
            if show_old_only:
                updated_str = payload.get("updated_at") or payload.get("created_at")
                from core.utils import is_password_old
                if not is_password_old(updated_str):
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
        
        # Prepare data for VaultList
        render_data = []
        match_count = 0
        
        for entry_data in entries_data:
            payload = entry_data["payload"]
            id_ = entry_data["id"]
            is_favorite = entry_data["is_favorite"]
            
            # Get values
            service = payload.get("service", "")
            login = mask_login(payload.get("login", ""))
            password = payload.get("password", "")
            strength_score = password_strength_score(password)
            strength_emoji, strength_str = get_strength_display(strength_score)
            
            # Use updated_at if available, otherwise created_at
            updated_time = payload.get("updated_at") or payload.get("created_at", "")
            updated = time_ago(updated_time)

            # Strength Color
            strength_color = "#e74c3c" # Red
            if strength_score >= 80:
                strength_color = "#27ae60" # Green
            elif strength_score >= 50:
                strength_color = "#f39c12" # Yellow

            # Format: 🟢 Strong (90%)
            render_data.append({
                "id": id_,
                "favorite": is_favorite,
                "service": service,
                "login": login,
                "password": password, # Passed for Quick Peek
                "updated": updated,
                "strength_text": f"{strength_emoji} {strength_str} ({strength_score}%)",
                "strength_color": strength_color
            })
            match_count += 1
        
        # Render to VaultList
        if hasattr(self, 'vault_list'):
             self.vault_list.render(render_data)
        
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
                self.vault_list.see(new_id)
                self.vault_list.handle_row_click(new_id)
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
        # Check if changes were actually made
        # We compare relevant fields from payload vs dlg.result
        # dlg.result contains: service, login, password, url, category, notes, tags (and maybe favorite)
        
        has_changes = False
        common_keys = ["service", "login", "password", "url", "category", "notes", "tags", "favorite"]
        
        for key in common_keys:
            old_val = payload.get(key)
            new_val = dlg.result.get(key)
            
            # Normalize: treat None and "" as same for string fields
            if old_val is None: old_val = ""
            if new_val is None: new_val = ""
            
            # Special handling for tags (list vs list)
            if key == "tags":
                if old_val != new_val:
                    has_changes = True
                    break
            else:
                 # Standard comparison
                 if str(old_val) != str(new_val):
                     has_changes = True
                     break
        
        if not has_changes:
             show_toast(
                self.root,
                "No changes made",
                "info",
                duration=2000
             )
             return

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
                    "⚠ This password is already used", # Shortened for toast
                    "warning",
                    duration=5000
                )
        
        # Preserve original creation date if missing in result (though encrypt_entry handles it usually)
        # We just pass the result to update_entry_db which updates 'updated_at'
        
        # Merge ID and other system fields just in case, though update_entry_db mainly needs the encrypted blob
        # Actually encrypt_entry creates a new blob.
        
        update_entry_db(
            entry_id,
            encrypt_entry(self.fernet, dlg.result),
            fake=self.fake_mode,
        )
        
        # Refresh list to ensure consistency
        refresh_list(self)
        
        # Restore selection
        try:
            self.vault_list.see(entry_id)
            self.vault_list.handle_row_click(entry_id)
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

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    table = "fake_entries" if self.fake_mode else "entries"
    c.execute(f"SELECT data FROM {table} WHERE id = ?", (entry_id,))
    row = c.fetchone()
    conn.close()
    
    if not row:
        return

    blob = row[0]
    payload = (
        safe_decrypt_fake(self.fernet, blob)
        if self.fake_mode and safe_decrypt_fake
        else decrypt_entry(self.fernet, blob)
    )
    
    service = payload.get("service", "Unknown Service")
    login = payload.get("login", "")
    
    # Contextual Message
    msg = f"You are about to permanently delete:\n🔐 {service}"
    if login:
        msg += f" – {login}"
    msg += "\n\nType DELETE to confirm:"

    from gui.modern_dialogs import ask_string
    confirm = ask_string(
        self.root, 
        "Confirm Deletion", 
        msg, 
        ok_label="Delete Permanently", 
        danger=True,
        warning="⚠️ This action is irreversible.\nThe password will be permanently removed from your vault.",
        validation_match="DELETE",
        placeholder="Type DELETE"
    )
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
    if hasattr(self, 'vault_list'):
         return self.vault_list.get_selected_id()
    # Fallback for legacy (if any)
    sel = self.tree.selection()
    return int(self.tree.item(sel[0])["values"][0]) if sel else None

def view_selected(self):
    entry_id = get_selected_id(self)
    if not entry_id:
        return

    import tkinter as tk
    from tkinter import ttk, font

    # fetch encrypted data
    import sqlite3
    from core.database import DB_FILE
    from core.crypto import decrypt_entry

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    table = "fake_entries" if self.fake_mode else "entries"
    c.execute(f"SELECT data FROM {table} WHERE id = ?", (entry_id,))
    row = c.fetchone()
    conn.close()
    
    if not row:
        from gui.modern_dialogs import show_error
        show_error(self.root, "Error", "Entry not found in database.")
        return
        
    blob = row[0]
    payload = decrypt_entry(self.fernet, blob)

    # ---------------- UI ----------------
    # Single popup policy: Close existing if open
    if getattr(self, 'details_window', None) and self.details_window.winfo_exists():
        self.details_window.destroy()

    from gui.theme import get_theme, apply_title_bar_theme, get_theme_colors
    current_theme = get_theme()
    colors = get_theme_colors(current_theme)

    win = tk.Toplevel(self.root)
    self.details_window = win
    win.title("Entry Details")
    win.resizable(False, False)
    win.configure(bg=colors['bg_secondary'])
    
    # Make modal
    win.transient(self.root)
    win.grab_set()
    win.focus_force()
    
    # Bind Exit Keys
    win.bind("<Return>", lambda e: win.destroy())
    win.bind("<Escape>", lambda e: win.destroy())

    # Apply Title Bar Theme
    win.update()
    apply_title_bar_theme(win, current_theme == "dark")

    # Main Container
    container = tk.Frame(win, bg=colors['bg_secondary'], padx=24, pady=20)
    container.pack(fill="both", expand=True)

    # ========================================
    # 🔐 CREDENTIAL INFORMATION
    # ========================================
    cred_title = tk.Label(
        container,
        text="🔐 Credential Information",
        font=font.Font(family="Segoe UI", size=12, weight="bold"),
        bg=colors['bg_secondary'],
        fg=colors['fg']
    )
    cred_title.pack(anchor="w", pady=(0, 12))

    cred_frame = tk.Frame(container, bg=colors['bg_card'], highlightthickness=1, highlightbackground=colors['border'])
    cred_frame.pack(fill="x", pady=(0, 16))

    row_num = 0
    def add_row(label_text, value_text, is_password=False, copyable=False):
        nonlocal row_num
        lbl = tk.Label(cred_frame, text=label_text, font=("Segoe UI", 10), bg=colors['bg_card'], fg=colors['fg_secondary'], anchor="e", width=12)
        lbl.grid(row=row_num, column=0, sticky="e", padx=(12, 8), pady=8)

        if is_password:
            pwd_var = tk.StringVar(value="••••••••")
            pwd_lbl = tk.Label(cred_frame, textvariable=pwd_var, font=("Segoe UI", 11, "bold"), bg=colors['bg_card'], fg=colors['fg'])
            pwd_lbl.grid(row=row_num, column=1, sticky="w", pady=8)

            toggle_btn = tk.Button(
                cred_frame, text="👁", font=("Segoe UI", 10),
                bg=colors['bg_card'], fg=colors['button_bg'], bd=0, relief="flat", cursor="hand2"
            )
            toggle_btn.grid(row=row_num, column=2, padx=4)

            copy_btn = tk.Button(
                cred_frame, text="📋", font=("Segoe UI", 10),
                bg=colors['bg_card'], fg=colors['button_bg'], bd=0, relief="flat", cursor="hand2",
                command=lambda: (copy_and_clear(value_text), show_toast(self.root, f"Password copied ({CLIPBOARD_CLEAR_SEC}s)", "success", 2000))
            )
            copy_btn.grid(row=row_num, column=3, padx=(0, 12))
            
            # Add tooltip
            from gui.components.tooltips import ToolTip
            ToolTip(copy_btn, f"Copy password\nClipboard will auto-clear in {CLIPBOARD_CLEAR_SEC}s")

            def toggle():
                if pwd_var.get() == "••••••••":
                    pwd_var.set(value_text)
                    toggle_btn.configure(text="�")
                    # Auto-hide after 10s
                    def auto_hide():
                        if pwd_var.get() == value_text:
                            pwd_var.set("••••••••")
                            toggle_btn.configure(text="👁")
                    win.after(10000, auto_hide)
                else:
                    pwd_var.set("••••••••")
                    toggle_btn.configure(text="👁")

            toggle_btn.configure(command=toggle)
        else:
            # Make Service name bold and larger
            val_font = ("Segoe UI", 11)
            if label_text == "Service:":
                val_font = ("Segoe UI", 12, "bold")
            val_lbl = tk.Label(cred_frame, text=str(value_text) if value_text else "—", font=val_font, bg=colors['bg_card'], fg=colors['fg'])
            val_lbl.grid(row=row_num, column=1, sticky="w", pady=8, columnspan=3)
        row_num += 1

    # Add Credential Rows
    add_row("Service:", payload.get("service", ""))
    add_row("Login:", payload.get("login", ""))
    add_row("Password:", payload.get("password", ""), is_password=True)
    add_row("Category:", payload.get("category", "Personal"))
    
    tags = payload.get("tags", [])
    if isinstance(tags, list):
        tags = ", ".join(tags) if tags else "—"
    add_row("Tags:", tags)

    # Notes (if any)
    notes = payload.get("notes", "")
    if notes:
        add_row("Notes:", notes)

    # ========================================
    # DIVIDER
    # ========================================
    divider = tk.Frame(container, bg=colors['border'], height=1)
    divider.pack(fill="x", pady=(12, 12))

    # ========================================
    # 🕒 METADATA (Smaller, Lighter)
    # ========================================
    meta_title = tk.Label(
        container,
        text="🕒 Metadata",
        font=font.Font(family="Segoe UI", size=9, weight="bold"),
        bg=colors['bg_secondary'],
        fg=colors['fg_secondary']
    )
    meta_title.pack(anchor="w", pady=(8, 8))

    meta_frame = tk.Frame(container, bg=colors['bg_secondary'])
    meta_frame.pack(fill="x")

    created = payload.get("created_at", "—")
    updated = payload.get("updated_at", "—")
    favorite = payload.get("favorite", False)

    # Format dates if possible
    if created and created != "—":
        try:
            from datetime import datetime
            dt = datetime.fromisoformat(created)
            created = dt.strftime("%b %d, %Y")
        except:
            pass
    if updated and updated != "—":
        updated = time_ago(updated)

    meta_text = f"Created: {created}  •  Last updated: {updated}  •  Favorite: {'⭐ Yes' if favorite else 'No'}"
    meta_lbl = tk.Label(
        meta_frame,
        text=meta_text,
        font=("Segoe UI", 9),
        bg=colors['bg_secondary'],
        fg=colors['fg_secondary']
    )
    meta_lbl.pack(anchor="w")

    # Action Buttons
    btn_frame = tk.Frame(container, bg=colors['bg_secondary'])
    btn_frame.pack(fill="x", pady=(20, 0))

    # Close Button (Right)
    close_btn = tk.Button(
        btn_frame,
        text="Close",
        font=("Segoe UI", 10),
        bg=colors['bg_card'],
        fg=colors['fg'],
        relief="flat",
        bd=1,
        highlightbackground=colors['border'],
        highlightthickness=1,
        cursor="hand2",
        command=win.destroy,
        padx=24,
        pady=6
    )
    close_btn.pack(side="right")

    # Edit Button (Left)
    def on_edit():
        win.destroy()
        edit_selected(self)

    edit_btn = tk.Button(
        btn_frame,
        text="✏️ Edit",
        font=("Segoe UI", 10),
        bg=colors['button_bg'],
        fg=colors['button_fg'],
        relief="flat",
        bd=0,
        cursor="hand2",
        command=on_edit,
        padx=16,
        pady=6
    )
    edit_btn.pack(side="left", padx=(0, 8))

    # Delete Button (Left, Danger)
    def on_delete():
        win.destroy()
        delete_selected(self)

    delete_btn = tk.Button(
        btn_frame,
        text="🗑️ Delete",
        font=("Segoe UI", 10),
        bg="#e74c3c",
        fg="#ffffff",
        relief="flat",
        bd=0,
        cursor="hand2",
        command=on_delete,
        padx=16,
        pady=6
    )
    delete_btn.pack(side="left")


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
    from gui.modern_dialogs import show_generated_password_dialog
    if show_generated_password_dialog(self.root, pwd):
        copy_and_clear(pwd)
        show_toast(
            self.root,
            f"✅ Password copied. Clipboard will clear in {CLIPBOARD_CLEAR_SEC}s.",
            "success",
            duration=3000
        )

