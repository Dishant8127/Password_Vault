import sqlite3
import threading
from PyQt6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QPushButton, QSizePolicy
from PyQt6.QtCore import Qt, pyqtSignal, QTimer
from PyQt6.QtGui import QFont, QCursor

from gui.modern_dialogs import ask_yesno, show_error, show_generated_password_dialog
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
from core.app_context import logger
from gui.dialogs import AddEditDialog
from gui.auth_controller import reset_idle_timer
import hashlib


# -----------------------------------------------------
# SEARCH / LIST
# -----------------------------------------------------
def clear_search(controller):
    # Depending on how the new Dashboard handles this
    # Maybe we just call controller.dashboard.vault_list.refresh_data()
    if hasattr(controller, 'dashboard') and hasattr(controller.dashboard, 'vault_list'):
        controller.dashboard.vault_list.refresh_data(search_query="")
        # Clear search box if any
        if hasattr(controller.dashboard, 'search_bar'):
            controller.dashboard.search_bar.setText("")

def refresh_list(controller):
    """
    High-performance entry point for updating the vault list.
    Delegates all filtering, searching, and paging to the VaultList component.
    """
    if getattr(controller, "_is_refreshing", False):
        return
    controller._is_refreshing = True
    
    try:
        # Find the active vault_list and filter values
        vault_list = None
        search_term = ""
        category = "All"
        filter_type = "all"
        
        # Check current screen (if using stacked widget)
        current_screen = None
        if hasattr(controller, 'content_stack'):
            current_screen = controller.content_stack.currentWidget()
        
        # Strategy 1: Screen has the components directly
        if current_screen:
            if hasattr(current_screen, 'vault_list'):
                vault_list = current_screen.vault_list
            if hasattr(current_screen, 'search_input'):
                search_term = current_screen.search_input.text().strip()
            if hasattr(current_screen, 'category_combo'):
                category = current_screen.category_combo.currentText()
            if hasattr(current_screen, 'fav_btn') and current_screen.fav_btn.isChecked():
                filter_type = "favorites"
            elif hasattr(current_screen, 'old_btn') and current_screen.old_btn.isChecked():
                filter_type = "old"
            elif hasattr(current_screen, 'weak_btn') and current_screen.weak_btn.isChecked():
                filter_type = "weak"

        # Strategy 2: Controller has dashboard with vault_list (legacy/alternative)
        if not vault_list and hasattr(controller, 'dashboard') and hasattr(controller.dashboard, 'vault_list'):
            vault_list = controller.dashboard.vault_list
            if hasattr(controller.dashboard, 'search_bar'):
                 search_term = controller.dashboard.search_bar.text().strip()

        # Trigger the refresh if we found a list
        if vault_list:
            vault_list.refresh_data(
                search_query=search_term,
                category=category,
                filter_type=filter_type
            )
            
            # Update Result Count labels if they exist
            if hasattr(current_screen, 'status_lbl'):
                total = vault_list.total_count
                if total == 0:
                    current_screen.status_lbl.setText("No results found")
                elif search_term or category != "All":
                    current_screen.status_lbl.setText(f"Showing {total} result{'s' if total != 1 else ''}")
                else:
                    current_screen.status_lbl.setText(f"Total: {total} password{'s' if total != 1 else ''}")
        
        # Clear the stale flag
        controller.data_stale = False
    
    finally:
        controller._is_refreshing = False
        try: reset_idle_timer(controller)
        except Exception: pass


# -----------------------------------------------------
# DUPLICATE PASSWORD DETECTION
# -----------------------------------------------------
def check_duplicate_password(controller, password, exclude_id=None):
    if not password:
        return []
    
    password_hash = hashlib.sha256(password.encode()).hexdigest()
    duplicates = []
    
    # Simple check from DB
    rows = fetch_all_entries(fake=getattr(controller, 'fake_mode', False))
    
    for id_, _, blob in rows:
        if exclude_id and id_ == exclude_id:
            continue
        
        try:
            payload = (
                safe_decrypt_fake(controller.fernet, blob)
                if getattr(controller, 'fake_mode', False) and safe_decrypt_fake
                else decrypt_entry(controller.fernet, blob)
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

_backup_running = False

def run_backup_silent(controller):
    """
    Run backup in a background thread to prevent UI freeze.
    Skips if a backup is already running (debounce for rapid actions).

    `controller` may be a controller object (its .fernet is used) or a raw
    Fernet key, so screens without a controller can trigger a backup too.
    """
    global _backup_running
    if _backup_running:
        return
    _backup_running = True
    fernet = getattr(controller, "fernet", controller)

    def _target():
        global _backup_running
        try:
            auto_export_backup(fernet)
            rotate_backups(BACKUP_DIR, BACKUP_KEEP)
        except Exception as e:
            logger.warning(f"Automatic backup failed: {e}")
        finally:
            _backup_running = False

    threading.Thread(target=_target, daemon=True).start()



# -----------------------------------------------------
# CRUD
# -----------------------------------------------------
def add_dialog(controller):
    dlg = AddEditDialog(controller.root_window, None, controller.fernet)
    dlg.exec()
    if dlg.result:
        def process_result():
            password = dlg.result.get("password", "")
            
            if password:
                from core.utils import password_strength_score
                strength = password_strength_score(password)
                if strength < 50:
                    show_toast(
                        controller.root_window,
                        "⚠ Weak password detected",
                        "warning",
                        duration=4000
                    )
                
                duplicates = check_duplicate_password(controller, password)
                if duplicates:
                    count = len(duplicates)
                    services = ", ".join(duplicates[:3])
                    if count > 3:
                        services += f" and {count - 3} more"
                    show_toast(
                        controller.root_window,
                        f"⚠ This password is already used in {count} account{'s' if count > 1 else ''}: {services}",
                        "warning",
                        duration=5000
                    )
            
            new_id = add_entry_db(controller.fernet, dlg.result, fake=getattr(controller, 'fake_mode', False))
            
            controller.data_stale = True
            refresh_list(controller)
            current_screen = (
                controller.content_stack.currentWidget()
                if hasattr(controller, "content_stack") else None
            )
            vault_list = getattr(current_screen, "vault_list", None)
            if vault_list is not None:
                QTimer.singleShot(40, lambda: vault_list.highlight_entry(new_id))
            
            if not getattr(controller, 'fake_mode', False):
                run_backup_silent(controller)

            show_toast(
                controller.root_window,
                "✅ Entry added successfully",
                "success",
                duration=2000
            )

        process_result()


def edit_selected(controller):
    entry_id = get_selected_id(controller)
    if not entry_id:
        return

    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        table = "entries_aux" if getattr(controller, 'fake_mode', False) else "entries"
        c.execute(f"SELECT data FROM {table} WHERE id = ?", (entry_id,))
        blob = c.fetchone()[0]
        conn.close()

        payload = (
            safe_decrypt_fake(controller.fernet, blob)
            if getattr(controller, 'fake_mode', False) and safe_decrypt_fake
            else decrypt_entry(controller.fernet, blob)
        )

        dlg = AddEditDialog(controller.root_window, payload, controller.fernet)
        dlg._entry_id = entry_id  # used by "View History" button
        dlg.exec()
        if dlg.result:
            has_changes = False
            common_keys = ["service", "login", "password", "url", "category", "notes", "tags", "favorite"]
        
            for key in common_keys:
                old_val = payload.get(key)
                new_val = dlg.result.get(key)
            
                if old_val is None: old_val = ""
                if new_val is None: new_val = ""
            
                if key == "tags":
                    if old_val != new_val:
                        has_changes = True
                        break
                else:
                     if str(old_val) != str(new_val):
                         has_changes = True
                         break
        
            if not has_changes:
                 show_toast(
                    controller.root_window,
                    "No changes made",
                    "info",
                    duration=2000
                 )
                 return

            password = dlg.result.get("password", "")
        
            if password:
                from core.utils import password_strength_score
                strength = password_strength_score(password)
                if strength < 50:
                    show_toast(
                        controller.root_window,
                        "⚠ Weak password detected",
                        "warning",
                        duration=4000
                    )
            
                duplicates = check_duplicate_password(controller, password, exclude_id=entry_id)
                if duplicates:
                    count = len(duplicates)
                    services = ", ".join(duplicates[:3])
                    if count > 3:
                        services += f" and {count - 3} more"
                    show_toast(
                        controller.root_window,
                        "⚠ This password is already used",
                        "warning",
                        duration=5000
                    )
        
            # Save old password to history if it changed
            old_password = payload.get("password", "")
            new_password = dlg.result.get("password", "")
            if old_password and new_password and old_password != new_password and not getattr(controller, 'fake_mode', False):
                try:
                    from core.database import save_password_history
                    save_password_history(controller.fernet, entry_id, old_password)
                except Exception:
                    pass

            update_entry_db(
                entry_id,
                controller.fernet,
                dlg.result,
                fake=getattr(controller, 'fake_mode', False),
            )
        
            controller.data_stale = True
            refresh_list(controller)
        
            if not getattr(controller, 'fake_mode', False):
                 run_backup_silent(controller)

            show_toast(
                controller.root_window,
                "✅ Entry updated successfully",
                "success",
                duration=2000
            )
    finally:
        conn.close()


def delete_selected(controller):
    entry_id = get_selected_id(controller)
    if not entry_id:
        return

    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        table = "entries_aux" if getattr(controller, 'fake_mode', False) else "entries"
        c.execute(f"SELECT data FROM {table} WHERE id = ?", (entry_id,))
        row = c.fetchone()
        conn.close()
    
        if not row:
            return

        blob = row[0]
        payload = (
            safe_decrypt_fake(controller.fernet, blob)
            if getattr(controller, 'fake_mode', False) and safe_decrypt_fake
            else decrypt_entry(controller.fernet, blob)
        )
    
        service = payload.get("service", "Unknown Service")
        login = payload.get("login", "")
    
        msg = f"Move \"{service}\" to Recycle Bin?\n\nIt will be permanently deleted after 30 days."
    
        from gui.modern_dialogs import ask_yesno
        confirm = ask_yesno(
            controller.root_window, 
            "Move to Recycle Bin", 
            msg,
            yes_label="Move to Bin",
            no_label="Cancel",
            accent_type="warning"
        )
        if not confirm:
            return

        delete_entry_db(entry_id, fake=getattr(controller, 'fake_mode', False))
    
        controller.data_stale = True
        refresh_list(controller)
    
        if not getattr(controller, 'fake_mode', False):
             run_backup_silent(controller)

        show_toast(
            controller.root_window,
            "🗑️ Entry moved to Recycle Bin",
            "success",
            duration=2000
        )
    finally:
        conn.close()


def _post_change(controller):
    if not getattr(controller, 'fake_mode', False):
        try:
            auto_export_backup(controller.fernet)
            rotate_backups(BACKUP_DIR, BACKUP_KEEP)
            if "OneDrive" in BACKUP_DIR:
                show_toast(
                    controller.root_window,
                    "Auto-backup saved to OneDrive",
                    "info",
                    duration=2000
                )
        except Exception:
            pass 
    refresh_list(controller)


# -----------------------------------------------------
# HELPERS
# -----------------------------------------------------
def get_selected_id(controller):
    """
    Finds the selected entry ID from the active vault list.
    """
    current_screen = None
    if hasattr(controller, 'content_stack'):
        current_screen = controller.content_stack.currentWidget()
    
    if current_screen and hasattr(current_screen, 'vault_list'):
        return current_screen.vault_list.get_selected_id()
        
    if hasattr(controller, 'dashboard') and hasattr(controller.dashboard, 'vault_list'):
        return controller.dashboard.vault_list.get_selected_id()
        
    return None


class EntryDetailsDialog(QDialog):
    def __init__(self, parent, payload, current_theme, colors, on_edit, on_delete):
        super().__init__(parent)
        self.payload = payload
        self.current_theme = current_theme
        self.colors = colors
        self.on_edit = on_edit
        self.on_delete = on_delete
        
        self.setWindowTitle("Entry Details")
        self.setMinimumSize(640, 560)
        self.setStyleSheet(f"background-color: {self.colors['bg_secondary']};")
        
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        
        from gui.theme import apply_title_bar_theme
        apply_title_bar_theme(self, self.current_theme == "dark")
        
        from gui.modern_dialogs import set_app_icon
        set_app_icon(self)
        
        self._create_ui()

    def _create_ui(self):
        from PyQt6.QtWidgets import QGridLayout
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(24, 20, 24, 20)
        main_layout.setSpacing(15)
        
        # 🔐 CREDENTIAL INFORMATION
        cred_title = QLabel("🔐 Credential Information")
        cred_title.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        cred_title.setStyleSheet(f"color: {self.colors['fg']}; border: none; background: transparent;")
        main_layout.addWidget(cred_title)
        
        cred_frame = QFrame()
        cred_frame.setStyleSheet(f"background-color: {self.colors['bg_card']}; border: 1px solid {self.colors['border']}; border-radius: 4px;")
        cred_layout = QGridLayout(cred_frame)
        cred_layout.setContentsMargins(15, 15, 15, 15)
        cred_layout.setSpacing(10)
        
        row_num = 0
        def add_row(label_text, value_text, is_password=False, copyable=False, is_service=False, is_url=False):
            nonlocal row_num
            lbl = QLabel(label_text)
            lbl.setFont(QFont("Segoe UI", 10))
            lbl.setStyleSheet(f"color: {self.colors['fg_secondary']}; border: none; background: transparent;")
            lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            cred_layout.addWidget(lbl, row_num, 0)
            
            if is_password:
                pwd_container = QFrame()
                pwd_layout = QHBoxLayout(pwd_container)
                pwd_layout.setContentsMargins(0, 0, 0, 0)
                
                self.pwd_lbl = QLabel("••••••••")
                self.pwd_lbl.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
                self.pwd_lbl.setStyleSheet(f"color: {self.colors['fg']}; border: none; background: transparent;")
                pwd_layout.addWidget(self.pwd_lbl)
                
                self.toggle_btn = QPushButton("👁")
                self.toggle_btn.setFont(QFont("Segoe UI", 12))
                self.toggle_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
                self.toggle_btn.setStyleSheet(f"color: {self.colors['button_bg']}; background: transparent; border: none;")
                self._pwd_showing = False
                
                def toggle():
                    self._pwd_showing = not self._pwd_showing
                    if self._pwd_showing:
                        self.pwd_lbl.setText(value_text)
                        self.toggle_btn.setText("🙈")
                        from PyQt6.QtCore import QTimer
                        QTimer.singleShot(10000, lambda: self._hide_pwd() if self._pwd_showing else None)
                    else:
                        self._hide_pwd()
                
                self.toggle_btn.clicked.connect(toggle)
                pwd_layout.addWidget(self.toggle_btn)
                
                copy_btn = QPushButton("📋")
                copy_btn.setFont(QFont("Segoe UI", 12))
                copy_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
                copy_btn.setStyleSheet(f"color: {self.colors['button_bg']}; background: transparent; border: none;")
                copy_btn.clicked.connect(lambda: self._copy_text(value_text, "Password"))
                pwd_layout.addWidget(copy_btn)
                
                pwd_layout.addStretch()
                cred_layout.addWidget(pwd_container, row_num, 1)
                
            elif is_service:
                val_lbl = QLabel(str(value_text) if value_text else "—")
                val_lbl.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
                val_lbl.setStyleSheet(f"color: {self.colors['fg']}; border: none; background: transparent;")
                cred_layout.addWidget(val_lbl, row_num, 1)
                
            elif copyable:
                val_lbl = QLabel(str(value_text) if value_text else "—")
                val_lbl.setFont(QFont("Segoe UI", 11))
                val_lbl.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
                val_lbl.setStyleSheet(f"color: {self.colors['fg']}; border: none; background: transparent;")
                # Can't easily bind click to QLabel without subclassing or event filter, so we use a QPushButton styled as label
                copy_btn = QPushButton(str(value_text) if value_text else "—")
                copy_btn.setFont(QFont("Segoe UI", 11))
                copy_btn.setStyleSheet(f"color: {self.colors['fg']}; text-align: left; background: transparent; border: none;")
                copy_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
                copy_btn.clicked.connect(lambda: self._copy_text(value_text, "Login username"))
                cred_layout.addWidget(copy_btn, row_num, 1)
                
            elif is_url:
                url_container = QFrame()
                url_layout = QHBoxLayout(url_container)
                url_layout.setContentsMargins(0, 0, 0, 0)
                
                val_lbl = QLabel(str(value_text))
                val_lbl.setFont(QFont("Segoe UI", 11))
                val_lbl.setStyleSheet(f"color: {self.colors['fg']}; border: none; background: transparent;")
                url_layout.addWidget(val_lbl)
                
                if value_text and value_text != "—":
                    open_btn = QPushButton("🌍 Open")
                    open_btn.setFont(QFont("Segoe UI", 9))
                    open_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
                    open_btn.setStyleSheet(f"color: {self.colors['button_bg']}; background: transparent; border: none;")
                    open_btn.clicked.connect(lambda: __import__('webbrowser').open(value_text))
                    url_layout.addWidget(open_btn)
                
                url_layout.addStretch()
                cred_layout.addWidget(url_container, row_num, 1)
                
            else:
                val_lbl = QLabel(str(value_text) if value_text else "—")
                val_lbl.setFont(QFont("Segoe UI", 11))
                val_lbl.setStyleSheet(f"color: {self.colors['fg']}; border: none; background: transparent;")
                val_lbl.setWordWrap(True)
                cred_layout.addWidget(val_lbl, row_num, 1)
                
            row_num += 1

        add_row("Service:", self.payload.get("service", ""), is_service=True)
        add_row("Login:", self.payload.get("login", ""), copyable=True)
        add_row("Password:", self.payload.get("password", ""), is_password=True)
        if self.payload.get("url"):
            add_row("URL:", self.payload.get("url"), is_url=True)
        add_row("Category:", self.payload.get("category", "Personal"))
        
        tags = self.payload.get("tags", [])
        if isinstance(tags, list):
            tags = ", ".join(t for t in tags if t.strip()) if tags else "—"
        elif isinstance(tags, str):
            tags = tags.strip() if tags.strip() else "—"
        else:
            tags = "—"
            
        add_row("Tags:", tags)

        notes = self.payload.get("notes", "")
        if notes:
            add_row("Notes:", notes)
            
        main_layout.addWidget(cred_frame)
        
        # DIVIDER
        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setStyleSheet(f"background-color: {self.colors['border']};")
        main_layout.addWidget(divider)
        
        # 🕒 METADATA
        meta_title = QLabel("🕒 Metadata")
        meta_title.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        meta_title.setStyleSheet(f"color: {self.colors['fg_secondary']}; border: none; background: transparent;")
        main_layout.addWidget(meta_title)
        
        from datetime import datetime, timezone
        created = self.payload.get("created_at", "—")
        updated_raw = self.payload.get("updated_at", "—")
        favorite = self.payload.get("favorite", False)
        
        age_str = ""

        if created and created != "—":
            try:
                dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
                created = dt.strftime("%B %d, %Y at %I:%M %p")
            except Exception:
                pass
                
        if updated_raw and updated_raw != "—":
            try:
                dt = datetime.fromisoformat(updated_raw.replace("Z", "+00:00"))
                now = datetime.now(timezone.utc)
                delta = now - dt
                days = delta.days
                if days == 0:
                    age_str = " (Today)"
                elif days == 1:
                    age_str = " (1 day old)"
                else:
                    age_str = f" ({days} days old)"
                    
                updated = dt.strftime("%B %d, %Y at %I:%M %p") + age_str
            except Exception as e:
                updated = time_ago(updated_raw)
        else:
            updated = "—"

        fav_str = '⭐ Yes' if favorite else '☆ No'
        meta_text = f"Created: {created}\nLast updated: {updated}\nFavorite: {fav_str}"
        
        meta_lbl = QLabel(meta_text)
        meta_lbl.setFont(QFont("Segoe UI", 9))
        meta_lbl.setStyleSheet(f"color: {self.colors['fg_secondary']}; border: none; background: transparent;")
        main_layout.addWidget(meta_lbl)
        
        main_layout.addStretch()
        
        # Actions
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)
        
        from gui.components.buttons import ModernButton
        
        delete_btn = ModernButton(
            self,
            text="🗑️ Delete",
            command=self._handle_delete,
            bg_color="#e74c3c", hover_color="#c0392b", fg_color="#ffffff",
            width=120, height=45
        )
        btn_layout.addWidget(delete_btn)
        
        edit_btn = ModernButton(
            self,
            text="✏️ Edit",
            command=self._handle_edit,
            bg_color=self.colors['button_bg'], hover_color=self.colors['button_hover'], fg_color="#ffffff",
            width=120, height=45
        )
        btn_layout.addWidget(edit_btn)
        
        btn_layout.addStretch()
        
        is_dark = self.current_theme == "dark"
        close_btn = ModernButton(
            self,
            text="Close",
            command=self.reject,
            bg_color="#333333" if is_dark else "#e2e6ea",
            hover_color="#4d4d4d" if is_dark else "#dae0e5",
            fg_color=self.colors['fg'],
            width=120, height=45
        )
        btn_layout.addWidget(close_btn)
        
        main_layout.addLayout(btn_layout)

    def _hide_pwd(self):
        self._pwd_showing = False
        self.pwd_lbl.setText("••••••••")
        self.toggle_btn.setText("👁")
        
    def _copy_text(self, text, type_str):
        if text:
            copy_and_clear(text)
            show_toast(self.parent(), f"{type_str} copied ({CLIPBOARD_CLEAR_SEC}s)", "success", 2000)
            
    def _handle_edit(self):
        self.accept()
        if self.on_edit:
            self.on_edit()
            
    def _handle_delete(self):
        self.reject()
        if self.on_delete:
            self.on_delete()


def view_selected(controller):
    entry_id = get_selected_id(controller)
    if not entry_id:
        return

    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        table = "entries_aux" if getattr(controller, "fake_mode", False) else "entries"
        c.execute(f"SELECT data FROM {table} WHERE id = ?", (entry_id,))
        row = c.fetchone()
        conn.close()
    
        if not row:
            show_error(controller.root_window, "Error", "Entry not found in database.")
            return
        
        blob = row[0]
        payload = (
            safe_decrypt_fake(controller.fernet, blob)
            if getattr(controller, "fake_mode", False) and safe_decrypt_fake
            else decrypt_entry(controller.fernet, blob)
        )

        from gui.theme import get_theme, get_theme_colors
        current_theme = get_theme()
        colors = get_theme_colors(current_theme)

        def on_edit():
            edit_selected(controller)

        def on_delete():
            delete_selected(controller)

        dlg = EntryDetailsDialog(controller.root_window, payload, current_theme, colors, on_edit, on_delete)
        dlg.exec()
    finally:
        conn.close()


def copy_password_selected(controller):
    entry_id = get_selected_id(controller)
    if not entry_id:
        return

    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        table = "entries_aux" if getattr(controller, 'fake_mode', False) else "entries"
        c.execute(f"SELECT data FROM {table} WHERE id = ?", (entry_id,))
        blob = c.fetchone()[0]
        conn.close()

        payload = (
            safe_decrypt_fake(controller.fernet, blob)
            if getattr(controller, 'fake_mode', False) and safe_decrypt_fake
            else decrypt_entry(controller.fernet, blob)
        )

        copy_and_clear(payload.get("password", ""))
        show_toast(
            controller.root_window,
            "Copied! Will clear in 15s",
            "success",
            duration=15000
        )
    finally:
        conn.close()


# -----------------------------------------------------
# PASSWORD GENERATOR
# -----------------------------------------------------
def show_generated(controller):
    pwd = generate_password()
    if show_generated_password_dialog(controller.root_window, pwd):
        copy_and_clear(pwd)
        show_toast(
            controller.root_window,
            "Copied! Will clear in 15s",
            "success",
            duration=15000
        )
