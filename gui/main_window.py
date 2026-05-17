import sys
import os
import ctypes
from datetime import datetime, timezone
from PyQt6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                             QLabel, QFrame, QStackedWidget, QApplication)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QIcon, QFont, QPixmap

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
from core.database import ensure_fake_vault_seeded, get_idle_lock_minutes, is_otp_enabled
from gui.dashboard import DashboardScreen
from gui.components.sidebar import Sidebar
from gui.settings import SettingsScreen
from gui.recycle_bin import RecycleBinScreen
from gui.vault_view import VaultViewScreen
from gui.security_dashboard import SecurityDashboardScreen
from gui.theme import get_theme, toggle_theme, get_theme_colors, apply_title_bar_theme, save_theme_preference
from gui.toast import show_toast

class VaultGUI(QMainWindow):
    def __init__(self, fernet, master_password, fake_mode=False, on_logout=None):
        super().__init__()
        anti_debug()

        self.fernet = fernet
        self.master_password = master_password
        self.fake_mode = fake_mode
        self.on_logout = on_logout
        self.root_window = self
        
        self.current_theme = get_theme()
        self.colors = get_theme_colors(self.current_theme)

        self.used_recovery_login = False
        self.otp_enabled = is_otp_enabled()

        self.otp_verified_in_session = False  
        self.data_stale = True
        self._is_refreshing = False
        self.pending_theme_updates = set()


        title = "Encrypted Password Vault"
        if self.fake_mode:
            title += " (Decoy)"
        self.setWindowTitle(title)
        
        # Set app icon
        from core.app_context import get_resource_path
        icon_path = get_resource_path("assets/app_icon_sharp.png")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        self.idle_ms = get_idle_lock_minutes() * 60 * 1000
        self.idle_timer = QTimer(self)
        self.idle_timer.timeout.connect(lambda: lock_vault(self, reason="idle"))
        if self.idle_ms > 0:
            self.idle_timer.start(self.idle_ms)
            
        QApplication.instance().installEventFilter(self)

        self._init_ui()

        if self.fake_mode:
            ensure_fake_vault_seeded(self.fernet)

        # Start background extension server
        from core.extension_server import ExtensionServer
        ExtensionServer.get_instance().start(self.fernet, self.fake_mode)

        # Initial verification and dashboard show
        QTimer.singleShot(100, self._handle_startup_lock)
        
        apply_title_bar_theme(self, self.current_theme == "dark")

    def _init_ui(self):
        self.central_widget = QWidget()
        self.central_widget.setObjectName("centralWidget")
        self.setCentralWidget(self.central_widget)
        self.main_layout = QHBoxLayout(self.central_widget)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.setSpacing(0)
        
        self.setStyleSheet(f"QMainWindow, QWidget#centralWidget {{ background-color: {self.colors['bg']}; }}")

        # Sidebar
        self.sidebar = Sidebar(self, width=108)
        self.main_layout.addWidget(self.sidebar)
        
        from core.app_context import get_resource_path
        asset_dir = get_resource_path("assets")
        
        def load_icon(name):
            path = os.path.join(asset_dir, name)
            if os.path.exists(path):
                return QPixmap(path).scaled(30, 30, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            return None

        self.sidebar.add_nav_btn("dashboard", "Dashboard", self.show_dashboard, image=load_icon("icon_dashboard_neon.png"))
        self.sidebar.add_nav_btn("vault", "Passwords", self.show_vault_view, image=load_icon("icon_key_neon.png"))
        self.sidebar.add_nav_btn("security", "Security", self.show_security_dashboard, image=load_icon("icon_shield_neon.png"))
        self.sidebar.add_nav_btn("settings", "Settings", self.show_settings, image=load_icon("icon_settings_neon.png"))
        self.sidebar.add_nav_btn("recycle_bin", "Recycle Bin", self.show_recycle_bin, image=load_icon("icon_recycle_neon.png"))
        self.sidebar.add_nav_btn("lock", "Lock Vault", lambda: lock_vault(self, reason="idle"), image=load_icon("icon_lock_neon.png"), bottom=True)
        
        # Content Area
        self.content_stack = QStackedWidget()
        self.main_layout.addWidget(self.content_stack, 1)
        
        self.views = {}

    def _handle_startup_lock(self):
        if not lock_vault(self):
            return
            
        from core.database import is_otp_enabled
        if is_otp_enabled() and not self.fake_mode:
            self.otp_verified_in_session = True
        
        self.show_dashboard()

    def _verify_otp_for_access(self):
        from core.database import is_otp_enabled, load_security_value, verify_and_consume_recovery_code, count_recovery_codes
        from core.crypto import decrypt_entry
        from core.otp import verify_otp
        from gui.modern_dialogs import ModernOTPDialog

        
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
                self,
                "Authentication Required",
                "Enter 6-digit OTP or Recovery Code to continue:"
            )
            otp_dlg.exec()
            otp = otp_dlg.result
            
            if otp is None:
                show_toast(self, "❌ Authentication cancelled", "warning", duration=3000)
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
                    show_toast(self, "❌ Invalid or already-used recovery code", "warning", duration=3000)
                    return False
            
            if not verify_otp(otp_secret, otp):
                show_toast(self, "❌ Invalid OTP", "warning", duration=3000)
                return False
            
            self.used_recovery_login = False
            self.otp_verified_in_session = True
            reset_idle_timer(self)
            return True
            
        except Exception as e:
            show_toast(self, "❌ Authentication failed. Please try again.", "warning", duration=3000)
            return False

    def show_dashboard(self):
        if not self._verify_otp_for_access():
            return
        
        self.setWindowTitle("Dashboard")
        if "dashboard" not in self.views:
            view = DashboardScreen(self.content_stack, self.fernet, controller=self, 
                                   fake_mode=self.fake_mode, 
                                   on_enter_vault=self.show_vault_view,
                                   on_security_health=self.show_security_dashboard,
                                   on_theme_toggle=self.toggle_theme_mode)
            self.content_stack.addWidget(view)
            self.views["dashboard"] = view
            
        self.content_stack.setCurrentWidget(self.views["dashboard"])
        self.sidebar.set_active("dashboard")
        self._apply_pending_theme("dashboard")
        if hasattr(self.views["dashboard"], "trigger_refresh"):
            self.views["dashboard"].trigger_refresh()


    def show_security_dashboard(self):
        if not self._verify_otp_for_access():
            return
            
        self.setWindowTitle("Security Dashboard")
        if "security" not in self.views:
            view = SecurityDashboardScreen(self.content_stack, self.fernet, controller=self)
            self.content_stack.addWidget(view)
            self.views["security"] = view
            
        self.content_stack.setCurrentWidget(self.views["security"])
        self.sidebar.set_active("security")
        self._apply_pending_theme("security")
        # Auto-start audit if empty
        if hasattr(self.views["security"], "start_audit") and not self.views["security"].risky_items:
             self.views["security"].start_audit()

    def show_vault_view(self):
        if not self._verify_otp_for_access():
            return

        self.setWindowTitle("Passwords" + (" (Decoy)" if self.fake_mode else ""))
        if "vault" not in self.views:
            view = VaultViewScreen(self.content_stack, self.fernet, controller=self)
            self.content_stack.addWidget(view)
            self.views["vault"] = view
            
        self.content_stack.setCurrentWidget(self.views["vault"])
        self.sidebar.set_active("vault")
        self._apply_pending_theme("vault")
        self.views["vault"].refresh_list()


    def show_old_passwords_view(self):
        self.show_vault_view()
        if "vault" in self.views:
            vault_view = self.views["vault"]
            if not vault_view.old_btn.isChecked():
                vault_view.old_btn.setChecked(True)
                vault_view._toggle_old()


    def show_settings(self):
        if not self._verify_otp_for_access():
            return

        self.setWindowTitle("Settings")
        
        if "settings" in self.views:
            view = self.views["settings"]
            if hasattr(view, "refresh"):
                view.refresh()
            self.content_stack.setCurrentWidget(view)
        else:
            view = SettingsScreen(self.content_stack, self.fernet, controller=self)
            self.content_stack.addWidget(view)
            self.views["settings"] = view
            self.content_stack.setCurrentWidget(view)

        self.sidebar.set_active("settings")
        self._apply_pending_theme("settings")



    def show_recycle_bin(self):
        if not self._verify_otp_for_access():
            return

        self.setWindowTitle("Recycle Bin")
        if "recycle_bin" not in self.views:
            view = RecycleBinScreen(self.content_stack, self.fernet, self.colors, 
                                    fake_mode=self.fake_mode, controller=self)
            self.content_stack.addWidget(view)
            self.views["recycle_bin"] = view
            
        self.content_stack.setCurrentWidget(self.views["recycle_bin"])
        self.sidebar.set_active("recycle_bin")
        self._apply_pending_theme("recycle_bin")
        if hasattr(self.views["recycle_bin"], "refresh_list"):
            self.views["recycle_bin"].refresh_list()


    def toggle_theme_mode(self, checked=None):
        new_theme = "dark" if self.current_theme == "light" else "light"
        self.current_theme = new_theme
        save_theme_preference(new_theme)
        self.colors = get_theme_colors(new_theme)
        
        self.setStyleSheet(f"QMainWindow {{ background-color: {self.colors['bg']}; }}")
        
        # Mark all views for update
        for vid in self.views:
            self.pending_theme_updates.add(vid)
            
        # Update current view immediately
        current_view = self.content_stack.currentWidget()
        for vid, vobj in self.views.items():
            if vobj == current_view:
                self._apply_pending_theme(vid)
                break
        
        if hasattr(self.sidebar, "apply_theme"):
            self.sidebar.apply_theme(new_theme)
            
        apply_title_bar_theme(self, new_theme == "dark")

    def _apply_pending_theme(self, view_id):
        if view_id in self.pending_theme_updates and view_id in self.views:
            view = self.views[view_id]
            if hasattr(view, "apply_theme"):
                view.apply_theme(self.current_theme)
                self.pending_theme_updates.remove(view_id)
            else:
                # Re-create views that don't support dynamic theme updates
                # This ensures they get the new colors from their __init__
                # without blocking the main toggle action.
                self.pending_theme_updates.remove(view_id)
                self.content_stack.removeWidget(view)
                view.deleteLater()
                del self.views[view_id]
                
                # Re-trigger the show method to rebuild
                if view_id == "dashboard": self.show_dashboard()
                elif view_id == "vault": self.show_vault_view()
                elif view_id == "security": self.show_security_dashboard()
                elif view_id == "settings": self.show_settings()
                elif view_id == "recycle_bin": self.show_recycle_bin()



    def logout(self):
        if self.on_logout:
            self.on_logout()
        else:
            self.close()

    def update_idle_timeout(self, minutes):
        """Update the inactivity timer with new duration"""
        self.idle_ms = minutes * 60 * 1000
        if hasattr(self, 'idle_timer'):
            if self.idle_ms > 0:
                self.idle_timer.start(self.idle_ms)
            else:
                self.idle_timer.stop()

    def eventFilter(self, obj, event):
        if event.type() in (event.Type.MouseMove, event.Type.MouseButtonPress, event.Type.KeyPress, event.Type.Wheel):
            if hasattr(self, 'idle_ms') and self.idle_ms > 0 and hasattr(self, 'idle_timer'):
                self.idle_timer.start(self.idle_ms)
        return super().eventFilter(obj, event)
    def closeEvent(self, event):
        try:
            from core.audit import log_event
            log_event("LOGOUT", "Application closed by user")
            QApplication.clipboard().clear()
            from core.database import clear_all_sessions
            clear_all_sessions()
        except:
            pass
        super().closeEvent(event)