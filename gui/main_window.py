import tkinter as tk
from tkinter import ttk
from datetime import datetime, timezone

from gui.auth_controller import change_master_password, lock_vault, open_decoy_settings, reset_idle_timer
from gui.vault_actions import (
    add_dialog,
    edit_selected,
    delete_selected,
    refresh_list,
    clear_search,
    view_selected,
    copy_password_selected,
    show_generated,
)
from gui.otp_controller import enable_otp, disable_otp
from gui.recovery_ui import regenerate_recovery_codes, auto_regenerate_recovery_codes
from gui.backup_ui import manual_backup, gui_export, gui_import

from core.utils import anti_debug
from core.config import IDLE_LOCK_MINUTES
from core.database import ensure_fake_vault_seeded, get_idle_lock_minutes
from gui.dashboard import DashboardScreen
from gui.components.sidebar import Sidebar
from gui.settings import SettingsScreen
from gui.recycle_bin import RecycleBinScreen

from gui.theme import get_theme, toggle_theme, get_theme_colors, apply_title_bar_theme, save_theme_preference

from gui.components.vault_list import VaultList
from gui.components.buttons import StyledButton, ModernButton


import ctypes  
import os

class VaultGUI:
    def __init__(self, root, fernet, master_password, fake_mode=False, on_logout=None):
        anti_debug()

        self.root = root
        self.fernet = fernet
        self.master_password = master_password
        self.fake_mode = fake_mode
        self.on_logout = on_logout
        
        self.current_theme = get_theme()

        self.used_recovery_login = False
        self.otp_enabled = False
        self.otp_verified_in_session = False  

        title = "Encrypted Password Vault"
        if self.fake_mode:
            title += " (Decoy)"

        self.root.title(title)
        
        from PIL import Image, ImageTk
        from gui.dpi_scaler import scale, scale_tuple
        try:
            from core.app_context import get_resource_path
            asset_dir = get_resource_path("assets")
            
            def load_icon(name, size=(28, 28)):
                try:
                    path = os.path.join(asset_dir, name)
                    if os.path.exists(path):
                         pil_img = Image.open(path)
                         pil_img = pil_img.resize(size, Image.Resampling.LANCZOS)
                         return ImageTk.PhotoImage(pil_img)
                except Exception:
                    pass
                return None

            self.icons = {
                'dashboard_small': load_icon("icon_dashboard_neon.png", size=scale_tuple(32, 32)),
                'key_small': load_icon("icon_key_neon.png", size=scale_tuple(32, 32)),
                'settings_small': load_icon("icon_settings_neon.png", size=scale_tuple(32, 32)),
                'delete_small': load_icon("icon_recycle_neon.png", size=scale_tuple(32, 32)),
                'lock_small': load_icon("icon_lock_neon.png", size=scale_tuple(32, 32))
            }
            
            for color in ['green', 'yellow', 'red']:
                path = os.path.join(asset_dir, f"dot_{color}.png")
                if os.path.exists(path):
                    self.icons[f'dot_{color}'] = tk.PhotoImage(file=path)
                    
        except Exception as e:
            print(f"Icon Load Error: {e}")
            self.icons = {}

        self.root.state("zoomed")

        apply_title_bar_theme(self.root, self.current_theme == "dark")

        self.idle_ms = get_idle_lock_minutes() * 60 * 1000
        self.lock_after_id = None
        
        self.dashboard = None
        self.vault_view = None
        
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.security_health = None
        self.recycle_bin_view = None
        
        self.current_theme = get_theme()
        self.apply_theme()

        if self.fake_mode:
            ensure_fake_vault_seeded(self.fernet)

        self.main_container = tk.Frame(self.root, bg=get_theme_colors(self.current_theme)['bg'])
        self.main_container.pack(fill="both", expand=True)
        
        self.sidebar = Sidebar(self.main_container, width=90)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.add_logo()
        
        self.sidebar.add_nav_btn("dashboard", "Dashboard", self.show_dashboard, image=self.icons.get('dashboard_small'))
        self.sidebar.add_nav_btn("vault", "Passwords", self.show_vault_view, image=self.icons.get('key_small')) 
        self.sidebar.add_nav_btn("settings", "Settings", self.show_settings, image=self.icons.get('settings_small'))
        self.sidebar.add_nav_btn("recycle_bin", "Recycle Bin", self.show_recycle_bin, image=self.icons.get('delete_small'))
        
        self.sidebar.add_nav_btn("lock", "Lock Vault", lambda: lock_vault(self, reason="idle"), image=self.icons.get('lock_small'), bottom=True)
        
        self.content_area = tk.Frame(self.main_container, bg=get_theme_colors(self.current_theme)['bg'])
        self.content_area.pack(side="right", fill="both", expand=True)

        self.cached_views = {}
        self.current_view_name = None   # tracks which view is active
        self._nav_in_progress = False   # debounce guard against rapid clicks

        self.is_locked = False 
        self.data_stale = True  # Flag to track if we need a full refresh from DB
        self.root.bind_all("<Any-KeyPress>", lambda e: reset_idle_timer(self))
        self.root.bind_all("<Any-Button>", lambda e: reset_idle_timer(self))
        reset_idle_timer(self)
        self.root.after(100, lambda: self._handle_startup_lock())

    def on_close(self):
        """Handle application exit with secure logout"""
        try:
            from core.audit import log_event
            log_event("LOGOUT", "Application closed by user")
            
            self.root.clipboard_clear()
            
            from core.database import clear_all_sessions
            clear_all_sessions()
            
        except Exception as e:
            print(f"Logout Error: {e}")
        finally:
            self.root.destroy()


    # -----------------------------------------------------
    # IDLE TIMER UPDATE
    # -----------------------------------------------------
    def update_idle_timeout(self, minutes):
        """Update idle timeout dynamically"""
        self.idle_ms = minutes * 60 * 1000
        reset_idle_timer(self)

    # -----------------------------------------------------
    # OTP VERIFICATION FOR SCREEN ACCESS
    # -----------------------------------------------------
    def _handle_startup_lock(self):
        """Handle startup lock and mark OTP as verified if successful, then show dashboard"""
        if not lock_vault(self):
            return
            
        from core.database import is_otp_enabled
        if is_otp_enabled() and not self.fake_mode:
            self.otp_verified_in_session = True
        
        self.show_dashboard()
    
    def _verify_otp_for_access(self):
        """Verify OTP before allowing screen access when 2FA is enabled"""
        from core.database import is_otp_enabled, load_security_value
        from core.crypto import decrypt_entry
        from core.otp import verify_otp
        from core.database import verify_and_consume_recovery_code, count_recovery_codes
        from gui.recovery_ui import regenerate_recovery_codes
        from gui.modern_dialogs import ModernOTPDialog
        from gui.toast import show_toast
        from gui.modern_dialogs import ask_yesno
        
        if not is_otp_enabled() or self.fake_mode:
            return True
        
        if self.otp_verified_in_session:
            return True
        
        try:
            enc_otp = load_security_value("otp_secret")
            if not enc_otp:
                return True
            
            data = decrypt_entry(self.fernet, enc_otp)
            otp_secret = data.get("otp_secret")
            
            otp_dlg = ModernOTPDialog(
                self.root,
                "Authentication Required",
                "Enter 6-digit OTP or Recovery Code to continue:"
            )
            self.root.wait_window(otp_dlg)
            otp = otp_dlg.result
            
            if otp is None:
                show_toast(self.root, "❌ Authentication cancelled", "warning", duration=3000)
                return False
            
            if "-" in otp:
                if verify_and_consume_recovery_code(otp):
                    self.used_recovery_login = True
                    
                    if count_recovery_codes() == 0:
                        auto_regenerate_recovery_codes(self)
                    
                    self.otp_verified_in_session = True
                    reset_idle_timer(self)
                    return True
                else:
                    show_toast(self.root, "❌ Invalid or already-used recovery code", "warning", duration=3000)
                    return False
            
            if not verify_otp(otp_secret, otp):
                show_toast(self.root, "❌ Invalid OTP", "warning", duration=3000)
                return False
            
            self.used_recovery_login = False
            self.otp_verified_in_session = True
            reset_idle_timer(self)
            return True
            
        except Exception as e:
            show_toast(self.root, "❌ Authentication failed. Please try again.", "warning", duration=3000)
            return False

    def _switch_to_view(self, name, creator_func=None):
        """
        Exclusively show a single view in the content area with zero flicker.
        Uses a freeze-swap-unfreeze pattern: the content area is blanked first,
        then the new view is built/shown atomically.
        """
        if self._nav_in_progress:
            return
        self._nav_in_progress = True

        try:
            NON_CACHEABLE = {"settings"}
            old_view_name = self.current_view_name
            theme_colors = get_theme_colors(self.current_theme)

            # 1. Hide ALL existing children immediately (no partial render)
            for child in list(self.content_area.winfo_children()):
                try: child.pack_forget()
                except: pass

            # 2. Destroy old non-cacheable views
            if old_view_name in NON_CACHEABLE and old_view_name != name:
                if old_view_name in self.cached_views:
                    try: self.cached_views[old_view_name].destroy()
                    except: pass
                    del self.cached_views[old_view_name]

            # 3. Build or reuse container
            is_new = (name not in self.cached_views or not self.cached_views[name].winfo_exists())

            if is_new or name in NON_CACHEABLE:
                container = tk.Frame(self.content_area, bg=theme_colors['bg'])
                if creator_func:
                    creator_func(container)
            else:
                container = self.cached_views[name]

            # 4. Show new container — single atomic pack, no update_idletasks during swap
            container.pack(fill="both", expand=True)
            container.lift()
            self.cached_views[name] = container
            self.current_view_name = name
            return container

        finally:
            self._nav_in_progress = False


    # -----------------------------------------------------
    # DASHBOARD / VAULT VIEW SWITCHING
    # -----------------------------------------------------
    def show_dashboard(self):
        """Show dashboard screen"""
        if self.current_view_name == "dashboard" or self._nav_in_progress:
            return
        if not self._verify_otp_for_access():
            return
        
        self.sidebar.set_active("dashboard")
        self.root.title("Dashboard")
        
        def create_dashboard(container):
            self.dashboard = DashboardScreen(
                container,
                self.fernet,
                controller=self,
                fake_mode=self.fake_mode,
                on_enter_vault=self.show_vault_view,
                on_security_health=self.show_settings,
                on_theme_toggle=self.toggle_theme_mode
            )

        self._switch_to_view("dashboard", create_dashboard)
        
        # If refreshing established dashboard after data change
        if self.data_stale and hasattr(self, 'dashboard') and self.dashboard:
             self.dashboard.trigger_refresh()
    
    def show_vault_view(self):
        """Show vault view (main password list)"""
        if self.current_view_name == "vault" or self._nav_in_progress:
            return
        if not self._verify_otp_for_access():
            return

        self.sidebar.set_active("vault")

        title = "Passwords"
        if self.fake_mode:
            title += " (Decoy)"
        self.root.title(title)

        self._switch_to_view("vault", self.setup_vault_ui)
        
        # Performance optimization: Only refresh if data is stale (added/edited/deleted)
        # or if we are loading for the first time.
        is_cached = "vault" in self.cached_views and self.cached_views["vault"].winfo_exists()
        if self.data_stale or not is_cached:
            # Defer refresh so the vault frame is fully rendered first
            self.root.after(0, lambda: self._perform_navigation_refresh())

    def _perform_navigation_refresh(self):
        """Internal helper to refresh list and reset stale flag"""
        refresh_list(self)
        self.data_stale = False
    
    
    def show_settings(self):
        """Show settings screen"""
        if self.current_view_name == "settings" or self._nav_in_progress:
            return
        if not self._verify_otp_for_access():
            return
            
        self.sidebar.set_active("settings")
        self.root.title("Settings")
        
        def create_settings(container):
            SettingsScreen(container, self.fernet, controller=self)

        self._switch_to_view("settings", create_settings)

    def show_recycle_bin(self):
        """Show recycle bin screen"""
        if self.current_view_name == "recycle_bin" or self._nav_in_progress:
            return
        if not self._verify_otp_for_access():
            return
            
        self.sidebar.set_active("recycle_bin")
        self.root.title("Recycle Bin")
        
        def create_recycle_bin(container):
            self.recycle_bin_view = RecycleBinScreen(
                container, 
                self.fernet, 
                get_theme_colors(self.current_theme),
                fake_mode=self.fake_mode,
                controller=self
            )

        self._switch_to_view("recycle_bin", create_recycle_bin)
        
        if self.recycle_bin_view:
            self.recycle_bin_view.refresh_list()

    def logout(self):
        """Handle logout request - effectively close app for now as it restarts lock flow"""
        self.on_close()
    
    # -----------------------------------------------------
    # UI SETUP
    # -----------------------------------------------------
    def setup_vault_ui(self, parent):
        theme_colors = get_theme_colors(self.current_theme)
        
        frm = ttk.Frame(parent, padding=20)
        frm.pack(fill="both", expand=True)
        
        self._apply_theme_to_frame(frm, theme_colors)

        # Header Container (Title)
        header_container = tk.Frame(frm, bg=theme_colors['bg'])
        header_container.pack(side="top", fill="x", pady=(0, 20))
        
        tk.Label(
            header_container, 
            text="Passwords", 
            font=("Segoe UI", 24, "bold"), 
            bg=theme_colors['bg'], 
            fg=theme_colors['fg']
        ).pack(side="left")

        # Control Buttons (Add, Edit, Delete, Generate)
        ctrl_container = tk.Frame(frm, bg=theme_colors['bg'])
        ctrl_container.pack(side="top", fill="x", pady=4)

        ModernButton(ctrl_container, text="✚ Add Item", command=lambda: add_dialog(self), bg_color=theme_colors['button_bg'], hover_color=theme_colors['button_hover'], width=160, height=40, parent_bg=theme_colors['bg']).pack(side="left", padx=(0, 10))
        
        ModernButton(ctrl_container, text="✎ Edit", command=lambda: edit_selected(self), bg_color="#333333" if self.current_theme == "dark" else "#e2e6ea", hover_color="#4d4d4d" if self.current_theme == "dark" else "#dae0e5", fg_color=theme_colors['fg'], width=120, height=40, parent_bg=theme_colors['bg']).pack(side="left", padx=(0, 10))
        
        ModernButton(ctrl_container, text="🗑 Delete", command=lambda: delete_selected(self), bg_color="#e74c3c", hover_color="#c0392b", width=120, height=40, parent_bg=theme_colors['bg']).pack(side="left", padx=(0, 10))
        
        ModernButton(ctrl_container, text="⚡ Generate", command=lambda: show_generated(self), bg_color="#333333" if self.current_theme == "dark" else "#e2e6ea", hover_color="#4d4d4d" if self.current_theme == "dark" else "#dae0e5", fg_color=theme_colors['fg'], width=140, height=40, parent_bg=theme_colors['bg']).pack(side="right", padx=0)

        # Filter and Search Bar
        filter_search_fr = tk.Frame(frm, bg=theme_colors['bg'])
        filter_search_fr.pack(side="top", fill="x", pady=15)
        
        self.favorites_only_var = tk.BooleanVar(value=False)
        
        theme_colors = get_theme_colors(self.current_theme)
        
        self.fav_btn = tk.Button(
            filter_search_fr,
            text="☆ Favorites",
            font=("Segoe UI", 10),
            bg=theme_colors['bg_secondary'],
            fg=theme_colors['fg'],
            relief="flat",
            bd=0,
            padx=12,
            pady=6,
            cursor="hand2",
            command=self._toggle_favorites_filter
        )
        self.fav_btn.pack(side="left", padx=(0, 12))
        
        self.old_passwords_only_var = tk.BooleanVar(value=False)
        
        self.old_pwd_btn = tk.Button(
            filter_search_fr,
            text="⏳ Old Passwords",
            font=("Segoe UI", 10),
            bg=theme_colors['bg_secondary'],
            fg=theme_colors['fg'],
            relief="flat",
            bd=0,
            padx=12,
            pady=6,
            cursor="hand2",
            command=self._toggle_old_passwords_filter
        )
        self.old_pwd_btn.pack(side="left", padx=(0, 12))
        
        self.old_pwd_btn.bind("<Enter>", lambda e: self._on_old_pwd_hover(True))
        self.old_pwd_btn.bind("<Leave>", lambda e: self._on_old_pwd_hover(False))

        ttk.Label(filter_search_fr, text="Category:").pack(side="left", padx=(10, 5))
        self.category_filter_var = tk.StringVar(value="All")
        categories = ["All", "Personal", "Work", "Finance", "Social Media", "Shopping", "Entertainment", "Education", "Other"]
        category_combo = ttk.Combobox(
            filter_search_fr,
            textvariable=self.category_filter_var,
            values=categories,
            state="readonly",
            width=12,
            font=("Segoe UI", 9)
        )
        category_combo.bind("<<ComboboxSelected>>", lambda e: refresh_list(self))
        category_combo.pack(side="left", padx=4)
        
        search_frame = tk.Frame(filter_search_fr, bg=theme_colors['entry_bg'], bd=1, relief="solid")
        
        lbl_search_icon = tk.Label(search_frame, text="🔍", bg=theme_colors['entry_bg'], fg=theme_colors['fg_secondary'], font=("Segoe UI Emoji", 10))
        lbl_search_icon.pack(side="left", padx=(8, 4))
        
        self.search_var = tk.StringVar()
        
        def on_focus_in(event):
            if self.search_var.get() == "Search by service or email...":
                self.search_var.set("")
                ent.config(fg=theme_colors['entry_fg'])

        def on_focus_out(event):
            if self.search_var.get() == "":
                self.search_var.set("Search by service or email...")
                ent.config(fg=theme_colors['fg_secondary'])

        ent = tk.Entry(
            search_frame, 
            textvariable=self.search_var,
            bg=theme_colors['entry_bg'],
            fg=theme_colors['fg_secondary'],
            insertbackground=theme_colors['entry_fg'],
            font=("Segoe UI", 10),
            relief="flat",
            bd=0
        )
        ent.pack(side="left", fill="x", expand=True, pady=4, padx=(0, 8))
        
        self.search_var.set("Search by service or email...")
        
        ent.bind("<FocusIn>", on_focus_in)
        ent.bind("<FocusOut>", on_focus_out)
        
        def on_search_change(*args):
             val = self.search_var.get()
             if val != "Search by service or email...":
                 refresh_list(self)
                 
        self.search_var.trace("w", on_search_change)
        
        search_frame.pack(side="left", fill="x", expand=True, padx=20, pady=2)
        
        def custom_clear():
            self.search_var.set("Search by service or email...")
            ent.config(fg=theme_colors['fg_secondary'])
            self.root.focus()
            refresh_list(self)

        ModernButton(filter_search_fr, text="✕", command=custom_clear, bg_color="#333333" if self.current_theme == "dark" else "#e2e6ea", hover_color="#4d4d4d" if self.current_theme == "dark" else "#dae0e5", fg_color=theme_colors['fg'], width=40, height=36).pack(side="left", padx=4)

        def on_row_select(entry_id):
            pass
            
        def on_row_double_click(entry_id):
             view_selected(self)

        def on_row_right_click(event, entry_id):
             self._show_context_menu(event, entry_id)

        self.vault_list = VaultList(
            frm, 
            theme_colors,
            fernet=self.fernet,
            fake_mode=self.fake_mode,
            on_select=on_row_select,
            on_double_click=on_row_double_click,
            on_right_click=on_row_right_click
        )
        self.vault_list.pack(side="top", fill="both", expand=True, pady=(10, 15))
        
        result_frame = tk.Frame(frm, bg=theme_colors['bg'])
        result_frame.pack(side="top", fill="x", pady=(4, 0))
        
        self.result_count_label = tk.Label(
            result_frame,
            text="",
            font=("Segoe UI", 9),
            bg=theme_colors['bg'],
            fg=theme_colors['fg_secondary']
        )
        self.result_count_label.pack(side="left")
        
        self.root.bind("<Delete>", lambda e: delete_selected(self))


    def logout(self):
        """Handle logout"""
        if self.lock_after_id:
            self.root.after_cancel(self.lock_after_id)
            
        if self.on_logout:
            self.on_logout()
        else:
            self.root.destroy()

    def _toggle_favorites_filter(self):
        """Toggle favorites filter state and update UI"""
        current = self.favorites_only_var.get()
        new_state = not current
        self.favorites_only_var.set(new_state)
        
        colors = get_theme_colors(self.current_theme)
        
        if new_state:
            self.fav_btn.config(
                text="⭐ Favorites Only",
                bg="#f1c40f",
                fg="#2c3e50",
                font=("Segoe UI", 10, "bold")
            )
        else:
            self.fav_btn.config(
                text="☆ Favorites",
                bg=colors['bg_secondary'],
                fg=colors['fg'],
                font=("Segoe UI", 10)
            )
            
        refresh_list(self)

    def _on_fav_hover(self, entering):
        """Handle hover effect for favorite button"""
        if self.favorites_only_var.get():
            return
            
        colors = get_theme_colors(self.current_theme)
        if entering:
            self.fav_btn.config(bg=colors['button_hover'])
        else:
            self.fav_btn.config(bg=colors['bg_secondary'])

    def _toggle_old_passwords_filter(self):
        """Toggle old passwords filter state and update UI"""
        current = self.old_passwords_only_var.get()
        new_state = not current
        self.old_passwords_only_var.set(new_state)
        
        colors = get_theme_colors(self.current_theme)
        
        if new_state:
            self.old_pwd_btn.config(
                text="⚠ Old Passwords Only",
                bg="#e67e22",
                fg="#ffffff",
                font=("Segoe UI", 10, "bold")
            )
        else:
            self.old_pwd_btn.config(
                text="⏳ Old Passwords",
                bg=colors['bg_secondary'],
                fg=colors['fg'],
                font=("Segoe UI", 10)
            )
            
        refresh_list(self)

    def _on_old_pwd_hover(self, entering):
        """Handle hover effect for old password button"""
        if self.old_passwords_only_var.get():
            return
            
        colors = get_theme_colors(self.current_theme)
        if entering:
            self.old_pwd_btn.config(bg=colors['button_hover'])
        else:
            self.old_pwd_btn.config(bg=colors['bg_secondary'])

    def show_old_passwords_view(self):
        """Switch to vault view and enable old passwords filter"""
        self.show_vault_view()
        
        if not self.old_passwords_only_var.get():
            self._toggle_old_passwords_filter()
            


    
    def _handle_favorite_click(self, event):
        """Handle click on favorite column to toggle favorite status"""
        region = self.tree.identify_region(event.x, event.y)
        column = self.tree.identify_column(event.x)
        
        if region == "cell" and column == "#2":
            item = self.tree.identify_row(event.y)
            if item:
                values = self.tree.item(item, "values")
                if values:
                    entry_id = int(values[0])
                    self._toggle_favorite(entry_id)
    
    def _toggle_favorite(self, entry_id):
        """Toggle favorite status of an entry"""
        import sqlite3
        from core.database import DB_FILE
        from core.crypto import decrypt_entry, encrypt_entry
        
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        table = "fake_entries" if self.fake_mode else "entries"
        c.execute(f"SELECT data FROM {table} WHERE id = ?", (entry_id,))
        row = c.fetchone()
        
        if not row:
            conn.close()
            return
        
        blob = row[0]
        payload = decrypt_entry(self.fernet, blob)
        
        current_favorite = payload.get("favorite", False)
        payload["favorite"] = not current_favorite
        payload["updated_at"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        
        from core.database import update_entry_db
        update_entry_db(entry_id, self.fernet, payload, fake=self.fake_mode)
        
        if not self.fake_mode:
            try:
                from core.backup import auto_export_backup, rotate_backups
                from core.config import BACKUP_DIR, BACKUP_KEEP
                auto_export_backup(self.fernet)
                rotate_backups(BACKUP_DIR, BACKUP_KEEP)
            except Exception:
                pass
        
        refresh_list(self)
        
        from gui.toast import show_toast
        is_fav = payload.get("favorite", False)
        status = "added to" if is_fav else "removed from"
        show_toast(
            self.root,
            f"⭐ Favorite {status} favorites",
            "success",
            duration=2000,
            image="icon_favorite.png"
        )
    
    def _show_context_menu(self, event, entry_id=None):
        """Show right-click context menu"""
        if entry_id is None:
             return
             
        self.vault_list.handle_row_click(entry_id)
        
        from gui.theme import get_theme_colors
        colors = get_theme_colors(self.current_theme)
        
        menu = tk.Menu(
            self.root,
            tearoff=0,
            bg=colors['bg_secondary'],
            fg=colors['fg'],
            activebackground=colors['button_hover'],
            activeforeground="#ffffff",
            font=("Segoe UI", 10),
            relief="flat",
            bd=0
        )
        menu.add_command(label="📋 Copy Password", command=lambda: self._copy_password_from_id(entry_id))
        menu.add_command(label="✏️ Edit", command=lambda: edit_selected(self))
        menu.add_separator()
        menu.add_command(label="🗑️ Delete", command=lambda: delete_selected(self))
        
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
    
    def apply_theme(self):
        """Apply current theme to root window"""
        theme_colors = get_theme_colors(self.current_theme)
        self.root.configure(bg=theme_colors['bg'])
        
        self._apply_theme_to_frame(self.root, theme_colors)

    def toggle_theme_mode(self):
        """
        Toggle light/dark theme with full synchronization:
        - Titlebar, sidebar, UI all change at the same time
        - No flicker, no minimize, no mismatch frames
        """
        new_theme = "dark" if self.current_theme == "light" else "light"
        self.current_theme = new_theme
        theme_colors = get_theme_colors(new_theme)
        save_theme_preference(new_theme)
        current_view = getattr(self.sidebar, 'active_id', 'dashboard')

        self.cached_views = {}
        self.current_view_name = None   # reset to force reload with new theme
        self._nav_in_progress = False
        VaultGUI._theme_style_applied = None   # invalidate style cache for new theme

        sidebar_bg = theme_colors.get('sidebar_bg', '#13233A')
        self.root.configure(bg=theme_colors['bg'])
        self.main_container.configure(bg=theme_colors['bg'])
        self.content_area.configure(bg=theme_colors['bg'])
        self.sidebar.destroy()
        self.sidebar = Sidebar(self.main_container, width=90, theme=new_theme)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.add_logo()
        self.sidebar.add_nav_btn("dashboard", "Dashboard", self.show_dashboard,
                                  image=self.icons.get('dashboard_small'))
        self.sidebar.add_nav_btn("vault", "Passwords", self.show_vault_view,
                                  image=self.icons.get('key_small'))
        self.sidebar.add_nav_btn("settings", "Settings", self.show_settings,
                                  image=self.icons.get('settings_small'))
        self.sidebar.add_nav_btn("recycle_bin", "Recycle Bin", self.show_recycle_bin,
                                  image=self.icons.get('delete_small'))
        self.sidebar.add_nav_btn("lock", "Lock Vault",
                                  lambda: lock_vault(self, reason="idle"),
                                  image=self.icons.get('lock_small'), bottom=True)
        self.sidebar.set_active(current_view)

        self.apply_theme()
        apply_title_bar_theme(self.root, new_theme == "dark")
        self.root.update_idletasks()

        if current_view == "settings":
            self.show_settings()
        elif current_view == "security":
            self.show_security_health()
        elif current_view == "vault":
            self.show_vault_view()
        else:
            self.show_dashboard()

        from gui.toast import show_toast
        show_toast(
            self.root,
            f"Switched to {theme_colors['name']} mode",
            "info",
            duration=2000,
            icon=theme_colors['icon']
        )
    
    _theme_style_applied = None   # class-level cache: theme name that was last styled

    def _apply_theme_to_frame(self, frame, theme_colors):
        """Apply theme colors to ttk widgets — cached per theme to avoid blocking view switches."""
        current = self.current_theme
        if VaultGUI._theme_style_applied == current:
            return  # already applied for this theme
        VaultGUI._theme_style_applied = current
        try:
            style = ttk.Style()
            style.theme_use('clam')

            style.configure('TFrame', background=theme_colors['bg'], borderwidth=0)
            style.configure('TLabel', background=theme_colors['bg'], foreground=theme_colors['fg'])
            style.configure('TEntry',
                fieldbackground=theme_colors['entry_bg'],
                foreground=theme_colors['entry_fg'],
                insertcolor=theme_colors['entry_fg'],
                borderwidth=1, relief='flat'
            )
            style.configure('TButton',
                background=theme_colors['button_bg'],
                foreground=theme_colors['button_fg'],
                borderwidth=0, focuscolor='none', relief='flat',
                padding=(16, 8), font=('Segoe UI', 10, 'bold')
            )
            style.map('TButton',
                background=[('active', theme_colors['button_hover'])],
                relief=[('pressed', 'flat')]
            )
            style.configure('Treeview',
                background=theme_colors['tree_bg'],
                foreground=theme_colors['tree_fg'],
                fieldbackground=theme_colors['tree_bg'],
                borderwidth=0, font=('Segoe UI Emoji', 9), rowheight=24
            )
            style.map('Treeview',
                background=[('selected', theme_colors['tree_select'])],
                foreground=[('selected', theme_colors['fg'])]
            )

            is_dark = theme_colors.get('bg') == "#121212"
            sb_bg     = "#555555" if is_dark else "#cccccc"
            sb_trough = "#2a2a2a" if is_dark else "#f5f7fa"
            sb_active = "#777777" if is_dark else "#aaaaaa"
            style.configure("Vertical.TScrollbar",
                gripcount=0, background=sb_bg,
                darkcolor=sb_trough, lightcolor=sb_trough,
                troughcolor=sb_trough, bordercolor=sb_trough,
                arrowcolor=theme_colors['fg'], width=10, relief="flat"
            )
            style.map("Vertical.TScrollbar",
                background=[('active', sb_active), ('!disabled', sb_bg)],
                arrowcolor=[('active', theme_colors['fg'])]
            )

            style.configure('TCombobox',
                background=theme_colors['bg_secondary'],
                foreground=theme_colors['entry_fg'],
                fieldbackground=theme_colors['entry_bg'],
                arrowcolor=theme_colors['fg'],
                selectbackground=theme_colors['entry_bg'],
                selectforeground=theme_colors['entry_fg'],
                borderwidth=0
            )
            style.map('TCombobox',
                fieldbackground=[('readonly', theme_colors['entry_bg']), ('disabled', theme_colors['bg'])],
                selectbackground=[('readonly', theme_colors['entry_bg']), ('!readonly', theme_colors['entry_bg'])],
                selectforeground=[('readonly', theme_colors['entry_fg']), ('!readonly', theme_colors['entry_fg'])],
                foreground=[('disabled', theme_colors['fg_secondary'])]
            )

            self.root.option_add('*TCombobox*Listbox.background',       theme_colors['entry_bg'])
            self.root.option_add('*TCombobox*Listbox.foreground',       theme_colors['entry_fg'])
            self.root.option_add('*TCombobox*Listbox.selectBackground', theme_colors['button_bg'])
            self.root.option_add('*TCombobox*Listbox.selectForeground', theme_colors['button_fg'])
        except Exception:
            pass

    def _copy_password_from_id(self, entry_id):
        """Extracts and copies a password directly from DB given its ID."""
        import sqlite3
        from core.database import DB_FILE
        from core.crypto import decrypt_entry, get_fernet_for_current_session
        
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        table = "fake_entries" if getattr(self, "fake_mode", False) else "entries"
        c.execute(f"SELECT data FROM {table} WHERE id = ?", (entry_id,))
        row = c.fetchone()
        conn.close()
        
        if row:
            f = get_fernet_for_current_session()
            if f:
                decrypted = decrypt_entry(row[0], f)
                if decrypted and 'password' in decrypted:
                     self.root.clipboard_clear()
                     self.root.clipboard_append(decrypted['password'])
                     
                     toplevel = self.root.winfo_toplevel()
                     from gui.modern_dialogs import ModernDialog
                     ModernDialog(toplevel, "Success", "Password copied to clipboard!", "success")