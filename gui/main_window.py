# gui/main_window.py

import tkinter as tk
from tkinter import ttk
from datetime import datetime, timezone

# ---------------- Controllers ----------------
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

# ---------------- Core ---------------- 
from core.utils import anti_debug
from core.config import IDLE_LOCK_MINUTES
from core.database import ensure_fake_vault_seeded, get_idle_lock_minutes

# ---------------- Dashboard ---------------- 
from gui.dashboard import DashboardScreen
from gui.components.sidebar import Sidebar
from gui.security_health import SecurityHealthScreen
from gui.settings import SettingsScreen

# ---------------- Theme ---------------- 
from gui.theme import get_theme, toggle_theme, get_theme_colors, apply_title_bar_theme

# ---------------- Security Health ---------------- 
from gui.components.vault_list import VaultList
from gui.components.buttons import StyledButton, ModernButton


import ctypes  # For Windows title bar customization
import os

class VaultGUI:
    def __init__(self, root, fernet, master_password, fake_mode=False, on_logout=None):
        anti_debug()

        self.root = root
        self.fernet = fernet
        self.master_password = master_password
        self.fake_mode = fake_mode
        self.on_logout = on_logout
        
        # Load initial theme
        self.current_theme = get_theme()

        # 🔐 Track recovery login
        self.used_recovery_login = False
        self.otp_enabled = False
        self.otp_verified_in_session = False  # Track if OTP verified in current session

        title = "Encrypted Password Vault"
        if self.fake_mode:
            title += " (Decoy)"

        self.root.title(title)
        
        # Load Icons for Navigation (Dashboard/Security)
        from PIL import Image, ImageTk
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
                'dashboard_small': load_icon("icon_dashboard_neon.png", size=(32, 32)),
                'key_small': load_icon("icon_key_neon.png", size=(32, 32)),
                'settings_small': load_icon("icon_settings_neon.png", size=(32, 32)),
                'security_small': load_icon("icon_security_neon.png", size=(32, 32))
            }
            
            # Load Dots
            for color in ['green', 'yellow', 'red']:
                path = os.path.join(asset_dir, f"dot_{color}.png")
                if os.path.exists(path):
                    self.icons[f'dot_{color}'] = tk.PhotoImage(file=path)
                    
        except Exception as e:
            print(f"Icon Load Error: {e}")
            self.icons = {}

        self.root.state("zoomed")
        # self.root.geometry("900x560")

        # Apply Title Bar Theme (Windows only)
        apply_title_bar_theme(self.root, self.current_theme == "dark")

        self.idle_ms = get_idle_lock_minutes() * 60 * 1000
        self.lock_after_id = None
        
        # Store view references
        self.dashboard = None
        self.vault_view = None
        
        # 🚪 Bind Window Close Event (Auto-Logout)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.security_health = None
        
        # Load and apply theme
        self.current_theme = get_theme()
        self.apply_theme()

        if self.fake_mode:
            ensure_fake_vault_seeded(self.fernet)

        # ---------------- Layout Setup ----------------
        # Main Container (Horizontal)
        self.main_container = tk.Frame(self.root, bg=get_theme_colors(self.current_theme)['bg'])
        self.main_container.pack(fill="both", expand=True)
        
        # Sidebar (Left) - Stacked Mode
        self.sidebar = Sidebar(self.main_container, width=90)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.add_logo()
        
        # Navigation Buttons
        self.sidebar.add_nav_btn("dashboard", "Dashboard", self.show_dashboard, image=self.icons.get('dashboard_small'))
        self.sidebar.add_nav_btn("vault", "Passwords", self.show_vault_view, image=self.icons.get('key_small')) 
        self.sidebar.add_nav_btn("settings", "Settings", self.show_settings, image=self.icons.get('settings_small'))
        self.sidebar.add_nav_btn("security", "Security Health", self.show_security_health, image=self.icons.get('security_small'))
        
        # Bottom Buttons (Settings/Lock)
        self.sidebar.add_nav_btn("lock", "Lock Vault", lambda: lock_vault(self, reason="idle"), bottom=True)
        
        # Content Area (Right)
        self.content_area = tk.Frame(self.main_container, bg=get_theme_colors(self.current_theme)['bg'])
        self.content_area.pack(side="right", fill="both", expand=True)

        # Idle tracking
        self.is_locked = False # Prevent multiple lock dialogs
        self.root.bind_all("<Any-KeyPress>", lambda e: reset_idle_timer(self))
        self.root.bind_all("<Any-Button>", lambda e: reset_idle_timer(self))
        reset_idle_timer(self)

        # Lock immediately (this will verify OTP if enabled), then show dashboard
        self.root.after(100, lambda: self._handle_startup_lock())

    def on_close(self):
        """Handle application exit with secure logout"""
        try:
            # 1. Audit Log
            from core.audit import log_event
            log_event("LOGOUT", "Application closed by user")
            
            # 2. Clear Clipboard
            self.root.clipboard_clear()
            
            # 3. Clear Sessions (DB)
            from core.database import clear_all_sessions
            clear_all_sessions()
            
        except Exception as e:
            print(f"Logout Error: {e}")
        finally:
            # 4. Destroy Window
            self.root.destroy()


    # -----------------------------------------------------
    # IDLE TIMER UPDATE
    # -----------------------------------------------------
    def update_idle_timeout(self, minutes):
        """Update idle timeout dynamically"""
        self.idle_ms = minutes * 60 * 1000
        # Reset timer to apply new duration immediately
        reset_idle_timer(self)

    # -----------------------------------------------------
    # OTP VERIFICATION FOR SCREEN ACCESS
    # -----------------------------------------------------
    def _handle_startup_lock(self):
        """Handle startup lock and mark OTP as verified if successful, then show dashboard"""
        if not lock_vault(self):
            return
            
        # If we reach here and OTP is enabled, it means verification was successful
        from gui.security_health import is_otp_enabled
        if is_otp_enabled() and not self.fake_mode:
            self.otp_verified_in_session = True
        
        # Now show dashboard after authentication is complete
        self.show_dashboard()
    
    def _verify_otp_for_access(self):
        """Verify OTP before allowing screen access when 2FA is enabled"""
        from gui.security_health import is_otp_enabled
        from core.database import load_security_value
        from core.crypto import decrypt_entry
        from core.otp import verify_otp
        from core.database import verify_and_consume_recovery_code, count_recovery_codes
        from gui.recovery_ui import regenerate_recovery_codes
        from gui.modern_dialogs import ModernOTPDialog
        from gui.toast import show_toast
        from gui.modern_dialogs import ask_yesno
        
        # Skip if OTP not enabled or fake mode
        if not is_otp_enabled() or self.fake_mode:
            return True
        
        # Skip if already verified in this session
        if self.otp_verified_in_session:
            return True
        
        # Check OTP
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
            
            # Recovery code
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
            
            # Normal OTP
            if not verify_otp(otp_secret, otp):
                show_toast(self.root, "❌ Invalid OTP", "warning", duration=3000)
                return False
            
            # OTP success
            self.used_recovery_login = False
            self.otp_verified_in_session = True
            reset_idle_timer(self)
            return True
            
        except Exception as e:
            show_toast(self.root, "❌ Authentication failed. Please try again.", "warning", duration=3000)
            return False
    
    # -----------------------------------------------------
    # DASHBOARD / VAULT VIEW SWITCHING
    # -----------------------------------------------------
    def show_dashboard(self):
        """Show dashboard screen"""
        # Verify OTP if required
        if not self._verify_otp_for_access():
            return
        
        self.sidebar.set_active("dashboard")
        
        # Clear existing views in content area
        for widget in self.content_area.winfo_children():
            widget.destroy()
        
        # Create dashboard
        self.dashboard = DashboardScreen(
            self.content_area,
            self.fernet,
            controller=self,
            fake_mode=self.fake_mode,
            on_enter_vault=self.show_vault_view,
            on_security_health=self.show_security_health,
            on_theme_toggle=self.toggle_theme_mode
        )
    
    def show_vault_view(self):
        """Show vault view (main password list)"""
        # Verify OTP if required
        if not self._verify_otp_for_access():
            return
            
        self.sidebar.set_active("vault")
        
        # Clear existing views
        for widget in self.content_area.winfo_children():
            widget.destroy()
        
        # Setup vault widgets
        self.setup_vault_ui(self.content_area)
        refresh_list(self)
        
        # Update title
        title = "Encrypted Password Vault"
        if self.fake_mode:
            title += " (Decoy)"
        self.root.title(title)
    
    
    def show_settings(self):
        """Show settings screen"""
        # Verify OTP if required
        if not self._verify_otp_for_access():
            return
            
        self.sidebar.set_active("settings")
        
        # Clear existing views
        for widget in self.content_area.winfo_children():
            widget.destroy()
            
        # Create Settings UI
        SettingsScreen(self.content_area, self.fernet, controller=self)
        
        self.root.title("Settings")

    def logout(self):
        """Handle logout request - effectively close app for now as it restarts lock flow"""
        self.on_close()

    def show_security_health(self):
        """Show security health page"""
        # Verify OTP if required
        if not self._verify_otp_for_access():
            return
            
        self.sidebar.set_active("security")
        
        # Clear existing views
        for widget in self.content_area.winfo_children():
            widget.destroy()
        
        # Create security health screen
        self.security_health = SecurityHealthScreen(
            self.content_area,
            self.fernet,
            self.fake_mode,
            on_back=self.show_dashboard,
            controller=self,
            master_password=self.master_password
        )
    
    # -----------------------------------------------------
    # UI SETUP
    # -----------------------------------------------------
    # -----------------------------------------------------
    # UI SETUP
    # -----------------------------------------------------
    def setup_vault_ui(self, parent):
        theme_colors = get_theme_colors(self.current_theme)
        
        # Main Frame inside Content Area
        frm = ttk.Frame(parent, padding=20) # Increased padding
        frm.pack(fill="both", expand=True)
        
        # Apply theme to main frame
        self._apply_theme_to_frame(frm, theme_colors)

        # Header Title
        title_frame = tk.Frame(frm, bg=theme_colors['bg'])
        title_frame.pack(fill="x", pady=(0, 20))
        tk.Label(
            title_frame, 
            text="All Items", 
            font=("Segoe UI", 24, "bold"), 
            bg=theme_colors['bg'], 
            fg=theme_colors['fg']
        ).pack(side="left")

        ctrl = ttk.Frame(frm)
        ctrl.pack(fill="x", pady=4)

        # ---- Navigation buttons REMOVED (Moved to Sidebar) ----
        
        # ---- CRUD (Styled Buttons) ----
        # Add (Primary)
        StyledButton(ctrl, text="✚ Add Item", command=lambda: add_dialog(self), button_type="primary").pack(side="left", padx=(0, 10))
        
        # Edit (Secondary)
        StyledButton(ctrl, text="✎ Edit", command=lambda: edit_selected(self), button_type="secondary").pack(side="left", padx=(0, 10))
        
        # Delete (Danger)
        StyledButton(ctrl, text="🗑 Delete", command=lambda: delete_selected(self), button_type="danger").pack(side="left", padx=(0, 10))
        
        # Generate (Secondary)
        StyledButton(ctrl, text="⚡ Generate Password", command=lambda: show_generated(self), button_type="secondary").pack(side="right", padx=0)

        # ---------------- Filter & Search ----------------
        filter_search_fr = ttk.Frame(frm)
        filter_search_fr.pack(fill="x", pady=15) # More spacing
        
        # Favorites Filter
        self.favorites_only_var = tk.BooleanVar(value=False)
        
        # Custom Toggle Button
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
        
        # Old Passwords Filter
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
        
        # Hover effects
        self.old_pwd_btn.bind("<Enter>", lambda e: self._on_old_pwd_hover(True))
        self.old_pwd_btn.bind("<Leave>", lambda e: self._on_old_pwd_hover(False))

        # Category Filter
        ttk.Label(filter_search_fr, text="Category:").pack(side="left", padx=(10, 5))
        self.category_filter_var = tk.StringVar(value="All")
        categories = ["All", "Personal", "Work", "Finance", "Social Media", "Shopping", "Entertainment", "Education", "Other"]
        category_combo = ttk.Combobox(
            filter_search_fr,
            textvariable=self.category_filter_var,
            values=categories,
            width=15,
            state="readonly"
        )
        category_combo.pack(side="left", padx=4)
        category_combo.bind("<<ComboboxSelected>>", lambda e: refresh_list(self))
        
        # Search
        # Search Frame (Container for Icon + Entry)
        search_frame = tk.Frame(filter_search_fr, bg=theme_colors['entry_bg'], bd=1, relief="solid")
        
        # Icon
        lbl_search_icon = tk.Label(search_frame, text="🔍", bg=theme_colors['entry_bg'], fg=theme_colors['fg_secondary'], font=("Segoe UI Emoji", 10))
        lbl_search_icon.pack(side="left", padx=(8, 4))
        
        self.search_var = tk.StringVar()
        
        # Custom Entry Logic...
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
            fg=theme_colors['fg_secondary'], # Start dim
            font=("Segoe UI", 10),
            relief="flat",
            bd=0
        )
        ent.pack(side="left", fill="x", expand=True, pady=4, padx=(0, 8))
        
        # Initial Placeholder
        self.search_var.set("Search by service or email...")
        
        ent.bind("<FocusIn>", on_focus_in)
        ent.bind("<FocusOut>", on_focus_out)
        
        # Bind search
        def on_search_change(*args):
             val = self.search_var.get()
             if val != "Search by service or email...":
                 refresh_list(self)
                 
        self.search_var.trace("w", on_search_change)
        
        search_frame.pack(side="left", fill="x", expand=True, padx=20, pady=2)
        
        # Clear Button
        def custom_clear():
            self.search_var.set("Search by service or email...")
            ent.config(fg=theme_colors['fg_secondary'])
            self.root.focus() # Remove focus from entry
            refresh_list(self)

        StyledButton(filter_search_fr, text="✕", command=custom_clear, button_type="neutral", width=None, padx=10, pady=2).pack(side="left", padx=4)

        # ---------------- Table ----------------
        def on_row_select(entry_id):
            pass
            
        def on_row_double_click(entry_id):
             view_selected(self)

        def on_row_right_click(event, entry_id):
             self._show_context_menu(event, entry_id)

        self.vault_list = VaultList(
            frm, 
            theme_colors,
            on_select=on_row_select,
            on_double_click=on_row_double_click,
            on_right_click=on_row_right_click
        )
        self.vault_list.pack(fill="both", expand=True, pady=10)
        
        # Result count label
        result_frame = ttk.Frame(frm)
        result_frame.pack(fill="x", pady=(0, 4))
        theme_colors = get_theme_colors(self.current_theme)
        self.result_count_label = ttk.Label(
            result_frame,
            text="",
            font=("Segoe UI", 9)
        )
        self.result_count_label.pack(side="left")
        
        # Bind Delete key
        self.root.bind("<Delete>", lambda e: delete_selected(self))

        # Bottom Action Bar (View Details etc) - Moved from previous bottom bar
        # Bottom Action Bar - REMOVED (Redundant with Row Actions)
        # bottom_actions = tk.Frame(frm, bg=theme_colors['bg'])
        # bottom_actions.pack(fill="x", pady=10)
        # StyledButton(..., text="👁 View Details", ...).pack(...)
        # StyledButton(..., text="📋 Copy Password", ...).pack(...) 
        # StyledButton(..., text="↻ Refresh", ...).pack(...)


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
                bg="#f1c40f",  # Gold color
                fg="#2c3e50"   # Dark text for contrast
            )
        else:
            self.fav_btn.config(
                text="☆ Favorites",
                bg=colors['bg_secondary'],
                fg=colors['fg']
            )
            
        refresh_list(self)

    def _on_fav_hover(self, entering):
        """Handle hover effect for favorite button"""
        if self.favorites_only_var.get():
            return # Don't change hover if active (keep gold)
            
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
                bg="#e67e22",  # Orange color
                fg="#ffffff"   # White text
            )
        else:
            self.old_pwd_btn.config(
                text="⏳ Old Passwords",
                bg=colors['bg_secondary'],
                fg=colors['fg']
            )
            
        refresh_list(self)

    def _on_old_pwd_hover(self, entering):
        """Handle hover effect for old password button"""
        if self.old_passwords_only_var.get():
            return # Don't change hover if active
            
        colors = get_theme_colors(self.current_theme)
        if entering:
            self.old_pwd_btn.config(bg=colors['button_hover'])
        else:
            self.old_pwd_btn.config(bg=colors['bg_secondary'])

    def show_old_passwords_view(self):
        """Switch to vault view and enable old passwords filter"""
        self.show_vault_view()
        
        # Enable filter if not already active
        if not self.old_passwords_only_var.get():
            self._toggle_old_passwords_filter()
            
        # Ensure other filters are clear? maybe not necessary.


    
    def _handle_favorite_click(self, event):
        """Handle click on favorite column to toggle favorite status"""
        region = self.tree.identify_region(event.x, event.y)
        column = self.tree.identify_column(event.x)
        
        # Check if click is on favorite column (column 2, index 1)
        if region == "cell" and column == "#2":
            item = self.tree.identify_row(event.y)
            if item:
                # Get entry ID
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
        
        # Toggle favorite status
        current_favorite = payload.get("favorite", False)
        payload["favorite"] = not current_favorite
        payload["updated_at"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        
        # Save updated entry
        new_blob = encrypt_entry(self.fernet, payload)
        c.execute(f"UPDATE {table} SET data = ? WHERE id = ?", (new_blob, entry_id))
        conn.commit()
        conn.close()
        
        # Auto-backup if real vault
        if not self.fake_mode:
            try:
                from core.backup import auto_export_backup, rotate_backups
                from core.config import BACKUP_DIR, BACKUP_KEEP
                auto_export_backup(self.fernet)
                rotate_backups(BACKUP_DIR, BACKUP_KEEP)
            except Exception:
                pass
        
        # Refresh list to show favorites first
        refresh_list(self)
        
        # Show toast
        from gui.toast import show_toast
        is_fav = payload.get("favorite", False)
        status = "added to" if is_fav else "removed from"
        show_toast(
            self.root,
            f"⭐ Favorite {status} favorites",
            "success",
            duration=2000,
            image="icon_favorite.png" # Explicitly use favorite icon
        )
    
    def _show_context_menu(self, event, entry_id=None):
        """Show right-click context menu"""
        if entry_id is None:
             # Legacy fallback or if called without ID
             return
             
        # Select the item
        self.vault_list.handle_row_click(entry_id)
        
        # Create context menu
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label="View", command=lambda: view_selected(self))
        menu.add_command(label="Copy Password", command=lambda: copy_password_selected(self))
        menu.add_separator()
        menu.add_command(label="Edit", command=lambda: edit_selected(self))
        menu.add_command(label="Delete", command=lambda: delete_selected(self))
        
        # Show menu at cursor position
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
    
    def apply_theme(self):
        """Apply current theme to root window"""
        theme_colors = get_theme_colors(self.current_theme)
        self.root.configure(bg=theme_colors['bg'])
        apply_title_bar_theme(self.root, self.current_theme == "dark")
        
        # Apply styles (ttk, treeview tags, etc.)
        self._apply_theme_to_frame(self.root, theme_colors)
    
    def toggle_theme_mode(self):
        """Toggle between light and dark mode"""
        new_theme = toggle_theme()
        self.current_theme = new_theme
        
        # Update Title Bar Color IMMEDIATELY (Prevent white flash)
        apply_title_bar_theme(self.root, self.current_theme == "dark")
        
        # Show toast notification
        from gui.toast import show_toast
        theme_colors = get_theme_colors(new_theme)
        show_toast(
            self.root,
            f"{theme_colors['icon']} Switched to {theme_colors['name']} mode",
            "info",
            duration=2000
        )
        
        # Reload current view with new theme
        current_view = getattr(self.sidebar, 'active_id', 'dashboard')
        
        if current_view == "settings":
            self.show_settings()
        elif current_view == "security":
            self.show_security_health()
        elif current_view == "vault":
            self.show_vault_view()
        else:
            self.show_dashboard()
    
    def _apply_theme_to_frame(self, frame, theme_colors):
        """Apply theme colors to frame and children"""
        try:
            # Configure ttk style
            style = ttk.Style()
            style.theme_use('clam')  # Base theme that supports customization
            
            # Configure colors
            style.configure(
                'TFrame',
                background=theme_colors['bg'],
                borderwidth=0
            )
            style.configure(
                'TLabel',
                background=theme_colors['bg'],
                foreground=theme_colors['fg']
            )
            style.configure(
                'TEntry',
                fieldbackground=theme_colors['entry_bg'],
                foreground=theme_colors['entry_fg'],
                borderwidth=1,
                relief='flat'
            )
            style.configure(
                'TButton',
                background=theme_colors['button_bg'],
                foreground=theme_colors['button_fg'],
                borderwidth=0,
                focuscolor='none',
                relief='flat',
                padding=(16, 8),
                font=('Segoe UI', 10, 'bold')
            )
            style.map(
                'TButton',
                background=[('active', theme_colors['button_hover'])],
                relief=[('pressed', 'flat')]
            )
            style.configure(
                'Treeview',
                background=theme_colors['tree_bg'],
                foreground=theme_colors['tree_fg'],
                fieldbackground=theme_colors['tree_bg'],
                borderwidth=0,
                font=('Segoe UI Emoji', 9),
                rowheight=24
            )
            style.map(
                'Treeview',
                background=[('selected', theme_colors['tree_select'])],
                foreground=[('selected', theme_colors['fg'])]
            )
            
            # Configure Scrollbar (Dark Mode)
            style.configure(
                "Vertical.TScrollbar",
                gripcount=0,
                background=theme_colors['button_bg'],
                darkcolor=theme_colors['bg_secondary'],
                lightcolor=theme_colors['bg_secondary'],
                troughcolor=theme_colors['bg_secondary'],
                bordercolor=theme_colors['bg_secondary'],
                arrowcolor=theme_colors['fg']
            )
            style.map(
                "Vertical.TScrollbar",
                background=[('active', theme_colors['button_hover']), ('!disabled', theme_colors['button_bg'])],
                arrowcolor=[('active', theme_colors['fg_secondary'])]
            )
            
            # Combobox Styling (Remove selection highlight)
            style.configure(
                'TCombobox',
                background=theme_colors['bg_secondary'], # Arrow button
                foreground=theme_colors['entry_fg'],
                fieldbackground=theme_colors['entry_bg'], # Background when inactive
                arrowcolor=theme_colors['fg'],
                selectbackground=theme_colors['entry_bg'], # Eliminate blue selection on focus
                selectforeground=theme_colors['entry_fg'],
                borderwidth=0
            )
            style.map(
                'TCombobox', 
                fieldbackground=[('readonly', theme_colors['entry_bg']), ('disabled', theme_colors['bg'])],
                selectbackground=[('readonly', theme_colors['entry_bg']), ('!readonly', theme_colors['entry_bg'])],
                selectforeground=[('readonly', theme_colors['entry_fg']), ('!readonly', theme_colors['entry_fg'])],
                foreground=[('disabled', theme_colors['fg_secondary'])]
            )
            
            # Configure Combobox Dropdown (Popdown)
            self.root.option_add('*TCombobox*Listbox.background', theme_colors['entry_bg'])
            self.root.option_add('*TCombobox*Listbox.foreground', theme_colors['entry_fg'])
            self.root.option_add('*TCombobox*Listbox.selectBackground', theme_colors['button_bg'])
            self.root.option_add('*TCombobox*Listbox.foreground', theme_colors['entry_fg'])
            self.root.option_add('*TCombobox*Listbox.selectBackground', theme_colors['button_bg'])
            self.root.option_add('*TCombobox*Listbox.selectForeground', theme_colors['button_fg'])
            
        except Exception:
            pass

