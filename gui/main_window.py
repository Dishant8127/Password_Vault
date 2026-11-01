import sys
import os
import ctypes
import time
from datetime import datetime, timezone
from PyQt6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                             QLabel, QFrame, QStackedWidget, QApplication)
from PyQt6.QtCore import Qt, QObject, QTimer, pyqtSignal, QPropertyAnimation, QEasingCurve
from PyQt6.QtGui import QIcon, QFont, QPixmap, QColor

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
    def __init__(self, fernet, fake_mode=False, on_logout=None,
                 on_check_updates=None, update_state=None):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        anti_debug()

        self.fernet = fernet
        # The master password is not retained by the GUI after login;
        # sensitive actions re-derive and verify it when they need fresh auth.
        self.fake_mode = fake_mode
        self.on_logout = on_logout
        self.on_check_updates = on_check_updates
        self.update_state = update_state or {
            "text": "Not checked yet", "kind": "neutral", "checking": False
        }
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
        self.last_activity_time = time.time()
        self.warning_shown = False
        
        self.idle_timer = QTimer(self)
        self.idle_timer.setInterval(1000) # Check every 1 second
        self.idle_timer.timeout.connect(self._check_idle_timeout)
        if self.idle_ms > 0:
            self.idle_timer.start()
            
        QApplication.instance().installEventFilter(self)

        self._init_ui()

        if self.fake_mode:
            ensure_fake_vault_seeded(self.fernet)

        # Fade overlay — a plain QFrame child that sits on top of content_stack.
        # We use QGraphicsOpacityEffect ONLY on this plain widget (no children,
        # no nested effects) so there is zero QPainter conflict.
        from PyQt6.QtWidgets import QGraphicsOpacityEffect
        self._fade_overlay = QFrame(self.content_stack)
        self._fade_overlay.setStyleSheet(f"background: {self.colors['bg']}; border: none;")
        self._fade_overlay.hide()
        self._fade_overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._overlay_effect = QGraphicsOpacityEffect(self._fade_overlay)
        self._overlay_effect.setOpacity(1.0)
        self._fade_overlay.setGraphicsEffect(self._overlay_effect)

        self._fade_anim = QPropertyAnimation(self._overlay_effect, b"opacity")
        self._fade_anim.setDuration(200)
        self._fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._pending_switch = None
        self._fade_connected = False

        # Initial verification and dashboard show
        QTimer.singleShot(100, self._handle_startup_lock)
        
        apply_title_bar_theme(self, self.current_theme == "dark")

    def check_for_app_updates(self, interactive=True):
        """Ask the application updater to check and report status in Settings."""
        if self.on_check_updates:
            self.on_check_updates(self, interactive=interactive)

    def set_app_update_state(self, text, kind="neutral", checking=False):
        self.update_state.update(text=text, kind=kind, checking=checking)
        settings = self.views.get("settings")
        if settings is not None and hasattr(settings, "update_card"):
            settings.update_card.set_status(text, kind, checking)

    def set_app_update_progress(self, downloaded, total):
        self.update_state.update(
            kind="downloading", checking=False, downloaded=downloaded, total=total
        )
        settings = self.views.get("settings")
        if settings is not None and hasattr(settings, "update_card"):
            settings.update_card.set_download_progress(downloaded, total)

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
        from core.database import (
            is_otp_enabled, load_security_value, verify_and_consume_recovery_code,
            count_recovery_codes, increment_failed_otp_attempts,
            clear_failed_otp_attempts,
        )
        from core.crypto import decrypt_entry
        from core.database import verify_and_track_otp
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
                    clear_failed_otp_attempts()
                    self.used_recovery_login = True
                    if count_recovery_codes() == 0:
                        auto_regenerate_recovery_codes(self)
                    self.otp_verified_in_session = True
                    reset_idle_timer(self)
                    return True
                else:
                    increment_failed_otp_attempts()
                    show_toast(self, "❌ Invalid or already-used recovery code", "warning", duration=3000)
                    return False
            
            if not verify_and_track_otp(otp_secret, otp):
                increment_failed_otp_attempts()
                show_toast(self, "❌ Invalid OTP", "warning", duration=3000)
                return False
            
            clear_failed_otp_attempts()
            self.used_recovery_login = False
            self.otp_verified_in_session = True
            reset_idle_timer(self)
            return True
            
        except Exception as e:
            show_toast(self, "❌ Authentication failed. Please try again.", "warning", duration=3000)
            return False

    def _switch_screen(self, view, post_switch=None):
        """Fade overlay in → switch widget → fade overlay out."""
        # Resize overlay to match content stack
        self._fade_overlay.setGeometry(self.content_stack.rect())

        if self._fade_anim.state() == QPropertyAnimation.State.Running:
            self._fade_anim.stop()
            if self._pending_switch:
                _, callback = self._pending_switch
                self.content_stack.setCurrentWidget(view)
                if callback:
                    callback()
            self._fade_overlay.hide()
            self._pending_switch = None
            self._fade_connected = False

        self._pending_switch = (view, post_switch)

        # Show opaque overlay and fade it OUT (revealing new screen)
        self._fade_overlay.show()
        self._fade_overlay.raise_()

        # Step 1: Switch immediately (overlay is covering), then fade overlay away
        self.content_stack.setCurrentWidget(view)
        if post_switch:
            post_switch()
        self._pending_switch = None

        # Fade the overlay from opaque → transparent → hide
        if self._fade_connected:
            try:
                self._fade_anim.finished.disconnect()
            except TypeError:
                pass
        self._fade_anim.finished.connect(self._on_fade_finished)
        self._fade_connected = True
        self._fade_anim.setStartValue(1.0)
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.setDuration(200)
        self._fade_anim.start()

    def _on_fade_finished(self):
        self._fade_overlay.hide()
        try:
            self._fade_anim.finished.disconnect()
        except TypeError:
            pass
        self._fade_connected = False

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

        def _post():
            self._apply_pending_theme("dashboard")
            if hasattr(self.views["dashboard"], "trigger_refresh"):
                self.views["dashboard"].trigger_refresh()

        self.sidebar.set_active("dashboard")
        self._switch_screen(self.views["dashboard"], post_switch=_post)


    def show_security_dashboard(self):
        if not self._verify_otp_for_access():
            return
            
        self.setWindowTitle("Security Dashboard")
        if "security" not in self.views:
            view = SecurityDashboardScreen(self.content_stack, self.fernet, controller=self)
            self.content_stack.addWidget(view)
            self.views["security"] = view

        def _post():
            self._apply_pending_theme("security")
            if hasattr(self.views["security"], "start_audit") and not self.views["security"].risky_items:
                self.views["security"].start_audit()

        self.sidebar.set_active("security")
        self._switch_screen(self.views["security"], post_switch=_post)

    def show_vault_view(self):
        if not self._verify_otp_for_access():
            return

        self.setWindowTitle("Passwords" + (" (Decoy)" if self.fake_mode else ""))
        if "vault" not in self.views:
            view = VaultViewScreen(self.content_stack, self.fernet, controller=self)
            self.content_stack.addWidget(view)
            self.views["vault"] = view

        def _post():
            self._apply_pending_theme("vault")
            self.views["vault"].refresh_list()
            self.views["vault"].play_entry_reveal_once()

        self.sidebar.set_active("vault")
        self._switch_screen(self.views["vault"], post_switch=_post)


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
        if "settings" not in self.views:
            view = SettingsScreen(self.content_stack, self.fernet, controller=self)
            self.content_stack.addWidget(view)
            self.views["settings"] = view

        def _post():
            self._apply_pending_theme("settings")
            if hasattr(self.views["settings"], "refresh"):
                self.views["settings"].refresh()

        self.sidebar.set_active("settings")
        self._switch_screen(self.views["settings"], post_switch=_post)


    def show_recycle_bin(self):
        if not self._verify_otp_for_access():
            return

        self.setWindowTitle("Recycle Bin")
        if "recycle_bin" not in self.views:
            view = RecycleBinScreen(self.content_stack, self.fernet, self.colors, 
                                    fake_mode=self.fake_mode, controller=self)
            self.content_stack.addWidget(view)
            self.views["recycle_bin"] = view

        def _post():
            self._apply_pending_theme("recycle_bin")
            if hasattr(self.views["recycle_bin"], "refresh_list"):
                self.views["recycle_bin"].refresh_list()

        self.sidebar.set_active("recycle_bin")
        self._switch_screen(self.views["recycle_bin"], post_switch=_post)


    def toggle_theme_mode(self, checked=None):
        new_theme = "dark" if self.current_theme == "light" else "light"
        self.current_theme = new_theme
        save_theme_preference(new_theme)
        self.colors = get_theme_colors(new_theme)
        
        self.setStyleSheet(f"QMainWindow, QWidget#centralWidget {{ background-color: {self.colors['bg']}; }}")
        
        if hasattr(self, '_fade_overlay'):
            self._fade_overlay.setStyleSheet(f"background: {self.colors['bg']}; border: none;")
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
        # Drop references to key/password objects before handing control back
        # to the login screen. Python cannot guarantee memory zeroization, but
        # destroying the window also drops view/model references to the key.
        timer = getattr(self, "idle_timer", None)
        if timer:
            timer.stop()
        for obj in self.findChildren(QObject):
            if hasattr(obj, "fernet"):
                try:
                    obj.fernet = None
                except RuntimeError:
                    pass
            if hasattr(obj, "master_password"):
                try:
                    obj.master_password = None
                except RuntimeError:
                    pass
        self.views.clear()
        self.fernet = None
        self.master_password = None
        if self.on_logout:
            self.on_logout()
        else:
            self.close()

    def _check_idle_timeout(self):
        if self.idle_ms <= 0:
            return
        
        # Don't timeout if vault is already locked
        if getattr(self, "is_locked", False):
            return
            
        elapsed_sec = time.time() - self.last_activity_time
        limit_sec = self.idle_ms / 1000.0
        
        # Check if we should lock
        if elapsed_sec >= limit_sec:
            self.warning_shown = False
            lock_vault(self, reason="idle")
            return
            
        # Determine warning threshold dynamically
        if limit_sec <= 60:
            warning_threshold = 10  # Warn 10 seconds before lock if timeout is 1 min
        else:
            warning_threshold = 60  # Warn 60 seconds before lock for all other timeouts

        # Check if we are within warning threshold of locking
        remaining_sec = limit_sec - elapsed_sec
        if remaining_sec <= warning_threshold:
            if not self.warning_shown:
                self.warning_shown = True
                from gui.toast import show_toast
                show_toast(self, f"🔒 Vault will lock in {int(remaining_sec)} seconds due to inactivity", "warning", duration=5000)
        else:
            self.warning_shown = False

    def update_idle_timeout(self, minutes):
        """Update the inactivity timer with new duration"""
        self.idle_ms = minutes * 60 * 1000
        self.last_activity_time = time.time()
        self.warning_shown = False
        if hasattr(self, 'idle_timer'):
            if self.idle_ms > 0:
                self.idle_timer.start()
            else:
                self.idle_timer.stop()

    def eventFilter(self, obj, event):
        if event.type() in (event.Type.MouseMove, event.Type.MouseButtonPress, event.Type.KeyPress, event.Type.Wheel):
            self.last_activity_time = time.time()
            self.warning_shown = False

        if event.type() == event.Type.KeyPress:
            if not getattr(self, "is_locked", False):
                from PyQt6.QtCore import Qt
                key = event.key()
                modifiers = event.modifiers()
                ctrl = modifiers == Qt.KeyboardModifier.ControlModifier

                # Ctrl+N: Add New Entry
                if ctrl and key == Qt.Key.Key_N:
                    from gui.vault_actions import add_dialog
                    add_dialog(self)
                    return True

                # Ctrl+F: Switch to Passwords view and focus search input
                elif ctrl and key == Qt.Key.Key_F:
                    self.show_vault_view()
                    if "vault" in self.views:
                        self.views["vault"].search_input.setFocus()
                        self.views["vault"].search_input.selectAll()
                    return True

                # Ctrl+L: Lock Vault immediately
                elif ctrl and key == Qt.Key.Key_L:
                    from gui.auth_controller import lock_vault
                    lock_vault(self, reason="idle")
                    return True

                # Escape: Close active modal dialog
                elif key == Qt.Key.Key_Escape:
                    from PyQt6.QtWidgets import QDialog
                    active_dialog = QApplication.activeModalWidget()
                    if active_dialog and isinstance(active_dialog, QDialog):
                        active_dialog.reject()
                        return True

        return super().eventFilter(obj, event)

    def changeEvent(self, event):
        """Lock vault on minimize if setting is enabled."""
        from PyQt6.QtCore import QEvent
        if event.type() == QEvent.Type.WindowStateChange:
            if self.windowState() & Qt.WindowState.WindowMinimized:
                try:
                    from core.database import get_lock_on_minimize
                    if get_lock_on_minimize() and not getattr(self, 'is_locked', False):
                        self._needs_lock_on_restore = True
                except Exception:
                    pass
            elif not (self.windowState() & Qt.WindowState.WindowMinimized):
                if getattr(self, '_needs_lock_on_restore', False):
                    self._needs_lock_on_restore = False
                    from gui.auth_controller import lock_vault
                    lock_vault(self, reason="idle")
        super().changeEvent(event)

    def closeEvent(self, event):
        try:
            from core.audit import log_event
            log_event("LOGOUT", "Application closed by user")
            QApplication.clipboard().clear()
            from core.database import clear_all_sessions
            clear_all_sessions()
        except Exception:
            pass
        super().closeEvent(event)
