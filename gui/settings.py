from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QFrame, QScrollArea, QComboBox, QProgressBar)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont, QColor

from gui.theme import get_theme, get_theme_colors
from gui.components.buttons import ModernButton, outline_button
from gui.components.toggle import ToggleSwitch
from gui.auth_controller import change_master_password, open_decoy_settings
from gui.modern_dialogs import show_error, ask_yesno, ask_string
from gui.toast import show_toast

from core.database import (
    get_notification_setting, set_notification_setting,
    get_alert_email, get_idle_lock_minutes, set_idle_lock_minutes,
    get_custom_categories, save_custom_categories, BUILTIN_CATEGORIES,
    get_lock_on_minimize, set_lock_on_minimize
)
from gui.otp_controller import enable_otp, disable_otp
from gui.recovery_ui import regenerate_recovery_codes
from gui.backup_ui import manual_backup, gui_export, gui_import, gui_csv_import
from gui.secret_key_ui import (enable_secret_key_flow, show_emergency_kit_flow,
                               verify_emergency_kit_flow)
from core.database import get_kdf_params
from core.config import APP_VERSION, CLIPBOARD_CLEAR_SEC, BACKUP_DIR


class UpdateSettingsCard(QFrame):
    """Settings row for checking releases and showing current update state."""

    def __init__(self, parent, controller, theme_colors):
        super().__init__(parent)
        self.controller = controller
        is_dark = theme_colors.get("bg") == "#121212"
        self.setStyleSheet(f"""
            QFrame {{
                background-color: {theme_colors['bg_card']};
                border: 1.5px solid {'#2a2a3a' if is_dark else '#e8e8f0'};
                border-radius: 12px;
            }}
        """)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 14, 20, 14)
        layout.setSpacing(16)

        info = QVBoxLayout()
        info.setSpacing(4)
        title = QLabel("Password Vault Updates")
        title.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {theme_colors['fg']}; background: transparent; border: none;")
        info.addWidget(title)

        description = QLabel(f"Installed version: v{APP_VERSION}. Check for the latest release.")
        description.setWordWrap(True)
        description.setFont(QFont("Segoe UI", 9))
        description.setStyleSheet(
            f"color: {theme_colors['fg_secondary']}; background: transparent; border: none;"
        )
        info.addWidget(description)

        state = getattr(controller, "update_state", {})
        self.status = QLabel()
        self.status.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        info.addWidget(self.status)

        self.download_progress = QProgressBar()
        self.download_progress.setRange(0, 100)
        self.download_progress.setValue(0)
        self.download_progress.setTextVisible(True)
        self.download_progress.setFixedHeight(20)
        self.download_progress.setStyleSheet("""
            QProgressBar {
                background: #303044;
                border: none;
                border-radius: 6px;
                color: #ffffff;
                text-align: center;
                font-weight: 600;
            }
            QProgressBar::chunk { background: #00bcd4; border-radius: 6px; }
        """)
        self.download_progress.hide()
        info.addWidget(self.download_progress)
        layout.addLayout(info, 1)

        self.check_button = outline_button(
            self,
            "Check for updates",
            self._check_for_updates,
            color="#00BCD4",
            width=170,
            height=38,
        )
        layout.addWidget(self.check_button, alignment=Qt.AlignmentFlag.AlignRight)
        self.set_status(
            state.get("text", "Not checked yet"),
            state.get("kind", "neutral"),
            state.get("checking", False),
        )
        if state.get("kind") == "downloading":
            self.set_download_progress(state.get("downloaded", 0), state.get("total"))

    def _check_for_updates(self):
        if self.controller and hasattr(self.controller, "check_for_app_updates"):
            self.controller.check_for_app_updates(interactive=True)

    def set_status(self, text, kind="neutral", checking=False):
        state_colors = {
            "available": "#f59e0b",
            "current": "#22c55e",
            "error": "#ef4444",
            "checking": "#00bcd4",
            "downloading": "#00bcd4",
            "neutral": self.controller.colors["fg_secondary"] if self.controller else "#9ca3af",
        }
        self.status.setText(text)
        self.status.setStyleSheet(
            f"color: {state_colors.get(kind, state_colors.get('neutral'))}; "
            "background: transparent; border: none;"
        )
        self.check_button.setEnabled(not checking)
        self.check_button.setText(
            "Checking..." if checking else
            "Downloading..." if kind == "downloading" else
            "Check for updates"
        )
        if kind != "downloading":
            self.download_progress.hide()

    def set_download_progress(self, downloaded, total):
        self.check_button.setEnabled(False)
        self.check_button.setText("Downloading...")
        self.download_progress.show()
        if total and total > 0:
            self.download_progress.setRange(0, 100)
            percent = min(100, int(downloaded * 100 / total))
            self.download_progress.setValue(percent)
            self.download_progress.setFormat(f"{percent}%")
            downloaded_mb = downloaded / (1024 * 1024)
            total_mb = total / (1024 * 1024)
            self.status.setText(
                f"Downloading update: {percent}% ({downloaded_mb:.1f} / {total_mb:.1f} MB)"
            )
        else:
            self.download_progress.setRange(0, 0)
            self.status.setText(f"Downloading update: {downloaded / (1024 * 1024):.1f} MB")
        self.status.setStyleSheet("color: #00bcd4; background: transparent; border: none;")


def _section_header(text, theme_colors):
    """Bold section title with gradient underline."""
    container = QWidget()
    container.setStyleSheet("background: transparent;")
    layout = QVBoxLayout(container)
    layout.setContentsMargins(0, 8, 0, 4)
    layout.setSpacing(4)

    lbl = QLabel(text.upper())
    lbl.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
    lbl.setStyleSheet(
        f"color: {theme_colors['fg_secondary']}; letter-spacing: 2px; "
        "background: transparent; border: none;"
    )
    layout.addWidget(lbl)

    line = QFrame()
    line.setFixedHeight(2)
    line.setStyleSheet("""
        QFrame {
            background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 #00b4d8, stop:0.5 #7b4fff, stop:1 transparent);
            border: none;
        }
    """)
    layout.addWidget(line)
    return container


class SettingsCard(QFrame):
    """Single settings row card."""
    def __init__(self, parent=None, title="", icon="", description="",
                 actions=None, status=None, status_type=None,
                 is_notification_card=False, is_otp_card=False,
                 is_autolock_card=False, theme_colors=None,
                 controller=None, root_window=None, fernet=None):
        super().__init__(parent)
        self.theme_colors = theme_colors
        self.controller = controller
        self.is_notification_card = is_notification_card
        self.is_otp_card = is_otp_card
        self.is_autolock_card = is_autolock_card
        self.root_window = root_window
        self.fernet = fernet
        self.is_dark = theme_colors.get('bg') == "#121212"

        self.setStyleSheet(f"""
            QFrame {{
                background-color: {self.theme_colors['bg_card']};
                border: 1.5px solid {'#2a2a3a' if self.is_dark else '#e8e8f0'};
                border-radius: 12px;
            }}
        """)

        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(20, 14, 20, 14)
        main_layout.setSpacing(16)

        # Info side
        info_layout = QVBoxLayout()
        info_layout.setSpacing(3)

        title_lbl = QLabel(f"{icon} {title}")
        title_lbl.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        title_lbl.setStyleSheet(
            f"color: {self.theme_colors['fg']}; border: none; background: transparent;"
        )
        info_layout.addWidget(title_lbl)

        desc_lbl = QLabel(description)
        desc_lbl.setFont(QFont("Segoe UI", 9))
        desc_lbl.setStyleSheet(
            f"color: {self.theme_colors['fg_secondary']}; border: none; background: transparent;"
        )
        desc_lbl.setWordWrap(True)
        info_layout.addWidget(desc_lbl)

        if status:
            color = "#22c55e" if status_type == "success" else "#f59e0b"
            status_lbl = QLabel(f"✓ {status}")
            status_lbl.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
            status_lbl.setStyleSheet(
                f"color: {color}; border: none; background: transparent;"
            )
            info_layout.addWidget(status_lbl)

        main_layout.addLayout(info_layout, 2)

        # Action side
        self.action_layout = QVBoxLayout()
        self.action_layout.setSpacing(8)
        self.action_layout.setAlignment(
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight
        )

        if actions:
            for action in actions:
                a_type = action.get("type", "primary")
                if a_type == "toggle":
                    toggle = ToggleSwitch(
                        initial_state=action.get("state", False),
                        command=action.get("cmd"),
                        bg_on="#00E5FF",
                        bg_off="#78909c",
                        show_icon=action.get("show_icon", False)
                    )
                    self.action_layout.addWidget(
                        toggle, alignment=Qt.AlignmentFlag.AlignRight
                    )
                elif a_type == "primary":
                    btn = ModernButton(
                        self, text=action["text"], command=action["cmd"],
                        bg_color="#00BCD4", hover_color="#00ACC1", fg_color="#ffffff",
                        width=160, height=34, font_size=9
                    )
                    btn.setAutoDefault(False)
                    self.action_layout.addWidget(
                        btn, alignment=Qt.AlignmentFlag.AlignRight
                    )
                elif a_type == "secondary":
                    # Outlined teal
                    btn = outline_button(
                        self, action["text"], action["cmd"],
                        color="#00BCD4", width=160, height=34
                    )
                    self.action_layout.addWidget(
                        btn, alignment=Qt.AlignmentFlag.AlignRight
                    )
                elif a_type == "danger":
                    # Outlined red
                    btn = outline_button(
                        self, action["text"], action["cmd"],
                        color="#ef4444", width=160, height=34
                    )
                    self.action_layout.addWidget(
                        btn, alignment=Qt.AlignmentFlag.AlignRight
                    )

        if is_notification_card:
            self._setup_notification_actions()
        if is_otp_card:
            self._setup_otp_actions()
        if is_autolock_card:
            self._setup_autolock_actions()

        main_layout.addLayout(self.action_layout, 1)

    def _btn_colors(self, btn_type):
        if btn_type == "primary":
            return {"bg": self.theme_colors.get('button_bg', "#00BCD4"),
                    "hover": self.theme_colors.get('button_hover', "#00ACC1"),
                    "fg": "#ffffff"}
        elif btn_type == "secondary":
            bg = "#3a3a3a" if self.is_dark else "#f3f4f6"
            return {"bg": bg, "hover": "#555" if self.is_dark else "#e5e7eb",
                    "fg": "#ffffff" if self.is_dark else "#374151"}
        elif btn_type == "danger":
            return {"bg": "#ef4444", "hover": "#dc2626", "fg": "#ffffff"}
        return {"bg": self.theme_colors.get('button_bg', "#00BCD4"),
                "hover": self.theme_colors.get('button_hover', "#00ACC1"),
                "fg": "#ffffff"}

    def refresh(self):
        if self.is_notification_card:
            self._update_notification_state()
        if self.is_otp_card:
            self._update_otp_state()
        if self.is_autolock_card:
            self._update_autolock_state()

    # ── Notification ──────────────────────────────────────────────
    def _setup_notification_actions(self):
        is_active = get_notification_setting("email_notifications_enabled", True)

        def _on_toggle(state):
            set_notification_setting("email_notifications_enabled", state)
            self.config_btn.setVisible(state)
            show_toast(self.root_window,
                       f"Email alerts {'Enabled' if state else 'Disabled'}",
                       "success" if state else "error")

        self.notif_toggle = ToggleSwitch(
            initial_state=is_active, command=_on_toggle,
            bg_on="#00E5FF", bg_off="#78909c", show_icon=False
        )
        self.action_layout.addWidget(
            self.notif_toggle, alignment=Qt.AlignmentFlag.AlignRight
        )

        self.config_btn = ModernButton(
            self, text="🔔 Configure SMTP", command=self._show_smtp,
            bg_color="#00BCD4", hover_color="#00ACC1", fg_color="#ffffff",
            width=180, height=34, font_size=9
        )
        self.action_layout.addWidget(
            self.config_btn, alignment=Qt.AlignmentFlag.AlignRight
        )
        self.config_btn.setVisible(is_active)

    def _update_notification_state(self):
        is_active = get_notification_setting("email_notifications_enabled", True)
        self.notif_toggle.blockSignals(True)
        self.notif_toggle.setChecked(is_active)
        self.notif_toggle.blockSignals(False)
        self.config_btn.setVisible(is_active)

    def _show_smtp(self):
        try:
            from gui.smtp_config_dialog import NotificationConfigDialog
            NotificationConfigDialog(self.root_window, self.fernet).exec()
        except Exception as e:
            show_error(self.root_window, "Error", str(e))

    # ── OTP ───────────────────────────────────────────────────────
    def _setup_otp_actions(self):
        enabled = self.controller.otp_enabled if self.controller else False
        
        # We need a placeholder for the button since it changes between filled and outlined
        self.otp_container = QWidget()
        self.otp_container.setStyleSheet("background: transparent; border: none;")
        self.otp_vbox = QVBoxLayout(self.otp_container)
        self.otp_vbox.setContentsMargins(0, 0, 0, 0)
        self.otp_vbox.setSpacing(8)
        self.otp_vbox.setAlignment(Qt.AlignmentFlag.AlignRight)
        
        self._rebuild_otp_button(enabled)
        
        self.action_layout.addWidget(
            self.otp_container, alignment=Qt.AlignmentFlag.AlignRight
        )

        self.regen_btn = outline_button(
            self, "Regenerate Codes",
            lambda: regenerate_recovery_codes(self.controller),
            color="#00BCD4", width=160, height=34
        )
        self.action_layout.addWidget(
            self.regen_btn, alignment=Qt.AlignmentFlag.AlignRight
        )
        self.regen_btn.setVisible(enabled)

    def _rebuild_otp_button(self, enabled):
        # Clear previous
        for i in reversed(range(self.otp_vbox.count())): 
            self.otp_vbox.itemAt(i).widget().setParent(None)

        if enabled:
            # Disable is "Danger" -> Outlined Red
            self.otp_btn = outline_button(
                self, "Disable 2FA", self._handle_2fa_toggle,
                color="#ef4444", width=160, height=34
            )
        else:
            # Enable is "Primary" -> Filled Teal
            self.otp_btn = ModernButton(
                self, text="Enable 2FA", command=self._handle_2fa_toggle,
                bg_color="#00BCD4", hover_color="#00ACC1", fg_color="#ffffff",
                width=160, height=34, font_size=9
            )
        
        self.otp_vbox.addWidget(self.otp_btn, alignment=Qt.AlignmentFlag.AlignRight)

    def _update_otp_state(self):
        enabled = self.controller.otp_enabled if self.controller else False
        self._rebuild_otp_button(enabled)
        self.regen_btn.setVisible(enabled)

    def _handle_2fa_toggle(self):
        before = self.controller.otp_enabled if self.controller else False
        if before:
            disable_otp(self.root_window, fernet=self.fernet, controller=self.controller)
        else:
            enable_otp(self.root_window, self.fernet, self.controller)
        if self.controller and (self.controller.otp_enabled != before):
            self.refresh()

    # ── Auto Lock ─────────────────────────────────────────────────
    def _setup_autolock_actions(self):
        cur = (self.controller.idle_ms // 60000) if (
            self.controller and hasattr(self.controller, 'idle_ms')
        ) else get_idle_lock_minutes()
        is_on = cur > 0

        self.lock_container = QWidget()
        self.lock_container.setStyleSheet("background: transparent; border: none;")
        self.lock_vbox = QVBoxLayout(self.lock_container)
        self.lock_vbox.setContentsMargins(0, 0, 0, 0)
        self.lock_vbox.setSpacing(8)
        self.lock_vbox.setAlignment(Qt.AlignmentFlag.AlignRight)

        self._rebuild_lock_controls(is_on, cur)

        self.action_layout.addWidget(self.lock_container, alignment=Qt.AlignmentFlag.AlignRight)

    def _rebuild_lock_controls(self, is_on, cur):
        # Clear previous
        for i in reversed(range(self.lock_vbox.count())): 
            self.lock_vbox.itemAt(i).widget().setParent(None)

        h = QHBoxLayout()
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        h.setAlignment(Qt.AlignmentFlag.AlignRight)

        self.combo_widget = QWidget()
        self.combo_widget.setStyleSheet("background: transparent; border: none;")
        cl = QHBoxLayout(self.combo_widget)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(6)

        lbl = QLabel("Timeout:")
        lbl.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        lbl.setStyleSheet(f"color: {self.theme_colors['fg']}; border: none; background: transparent;")
        cl.addWidget(lbl)

        self.combo = QComboBox()
        self.combo.addItems(["1 min", "5 min", "15 min", "30 min", "1 hour"])
        if cur == 60:
            self.combo.setCurrentText("1 hour")
        elif cur > 0:
            self.combo.setCurrentText(f"{cur} min")
        else:
            self.combo.setCurrentText("1 min")
        self.combo.currentTextChanged.connect(self._on_idle_change)
        self.combo.setStyleSheet(f"""
            QComboBox {{
                background-color: {self.theme_colors['bg_card']};
                color: {self.theme_colors['fg']};
                border: 1px solid {self.theme_colors['border']};
                border-radius: 6px;
                padding: 3px 8px;
                min-width: 80px;
            }}
            QComboBox::drop-down {{ border: none; }}
            QComboBox QAbstractItemView {{
                background-color: {self.theme_colors['bg_card']};
                color: {self.theme_colors['fg']};
                selection-background-color: {self.theme_colors['button_bg']};
                selection-color: #ffffff;
                outline: none;
            }}
        """)
        cl.addWidget(self.combo)

        def _on_lock_toggle():
            new_on = "Enable" in self.toggle_btn.text()
            self._on_idle_change("1 min" if new_on else "0 min")
            self.refresh()

        if is_on:
            self.toggle_btn = outline_button(
                self, "Disable Auto Lock", _on_lock_toggle,
                color="#ef4444", width=160, height=34
            )
        else:
            self.toggle_btn = ModernButton(
                self, text="Enable Auto Lock", command=_on_lock_toggle,
                bg_color="#00BCD4", hover_color="#00ACC1", fg_color="#ffffff",
                width=160, height=34, font_size=9
            )

        h.addWidget(self.combo_widget)
        h.addWidget(self.toggle_btn)
        
        container_row = QWidget()
        container_row.setLayout(h)
        self.lock_vbox.addWidget(container_row)
        self.combo_widget.setVisible(is_on)

    def _update_autolock_state(self):
        cur = (self.controller.idle_ms // 60000) if (
            self.controller and hasattr(self.controller, 'idle_ms')
        ) else get_idle_lock_minutes()
        is_on = cur > 0
        self._rebuild_lock_controls(is_on, cur)

    def _on_idle_change(self, val):
        try:
            if "hour" in val:
                minutes = 60
            else:
                minutes = int(val.split()[0])
            set_idle_lock_minutes(minutes)
            if self.controller:
                self.controller.update_idle_timeout(minutes)
            show_toast(self.root_window, f"Auto-lock set to {val}", "success")
        except Exception as e:
            print(f"Error setting idle: {e}")


# ─────────────────────────────────────────────────────────────────────────────
class DangerCard(QFrame):
    """Red-bordered danger zone card for Logout."""
    def __init__(self, parent=None, title="", icon="", description="",
                 btn_text="", btn_cmd=None, theme_colors=None):
        super().__init__(parent)
        self.setStyleSheet("""
            QFrame {
                background-color: rgba(239, 68, 68, 0.06);
                border: 1.5px solid rgba(239, 68, 68, 0.4);
                border-radius: 12px;
            }
        """)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 14, 20, 14)

        info = QVBoxLayout()
        info.setSpacing(3)
        t = QLabel(f"{icon}  {title}")
        t.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        t.setStyleSheet("color: #ef4444; border: none; background: transparent;")
        info.addWidget(t)
        d = QLabel(description)
        d.setFont(QFont("Segoe UI", 9))
        d.setStyleSheet(
            f"color: {theme_colors['fg_secondary']}; border: none; background: transparent;"
        )
        info.addWidget(d)
        layout.addLayout(info, 2)

        btn = outline_button(parent, btn_text, btn_cmd, color="#ef4444")
        layout.addWidget(btn, alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)


# ─────────────────────────────────────────────────────────────────────────────
class SettingsScreen(QWidget):
    def __init__(self, root_window, fernet, controller=None):
        super().__init__(root_window)
        self.root_window = root_window
        self.fernet = fernet
        self.controller = controller
        self.fake_mode = getattr(controller, 'fake_mode', False)
        self.current_theme = get_theme()
        self.theme_colors = get_theme_colors(self.current_theme)
        self.is_dark = self.current_theme == "dark"

        self._create_ui()
        self.refresh()

    def _create_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(28, 28, 28, 0)
        main_layout.setSpacing(0)

        # ── Page title ────────────────────────────────────────────
        header = QHBoxLayout()
        title = QLabel("⚙  Settings")
        title.setFont(QFont("Segoe UI", 24, QFont.Weight.Bold))
        title.setStyleSheet(
            f"color: {self.theme_colors['fg']}; border: none; background: transparent;"
        )
        header.addWidget(title)
        header.addStretch()
        main_layout.addLayout(header)
        main_layout.addSpacing(4)

        sub = QLabel("Manage preferences, security and data")
        sub.setFont(QFont("Segoe UI", 11))
        fg2 = "#a78bfa" if self.is_dark else "#6366f1"
        sub.setStyleSheet(f"color: {fg2}; background: transparent;")
        main_layout.addWidget(sub)
        main_layout.addSpacing(16)

        # ── Gradient divider ──────────────────────────────────────
        div = QFrame()
        div.setFixedHeight(2)
        div.setStyleSheet("""
            QFrame {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #00b4d8, stop:0.5 #7b4fff, stop:1 transparent);
                border: none;
            }
        """)
        main_layout.addWidget(div)
        main_layout.addSpacing(10)

        # ── Scrollable content ────────────────────────────────────
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setStyleSheet(f"""
            QScrollArea {{ background: transparent; border: none; }}
            QScrollBar:vertical {{
                background: {'#1a1a2a' if self.is_dark else '#f3f4f6'};
                width: 8px; margin: 0;
            }}
            QScrollBar::handle:vertical {{
                background: {'#3a3a5a' if self.is_dark else '#c7d2fe'};
                min-height: 20px; border-radius: 4px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: #00b4d8;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0;
            }}
        """)

        scroll_content = QWidget()
        scroll_content.setStyleSheet("background: transparent;")
        self.scroll_layout = QVBoxLayout(scroll_content)
        self.scroll_layout.setContentsMargins(0, 4, 12, 40)
        self.scroll_layout.setSpacing(8)

        self.scroll.setWidget(scroll_content)
        main_layout.addWidget(self.scroll, 1)

        self.card_container = self.scroll_layout

    def refresh(self):
        if not hasattr(self, 'scroll') or not self.scroll.widget():
            return
        sk_enabled = bool(get_kdf_params().get("sk"))
        if hasattr(self, 'cards') and sk_enabled != getattr(self, "_sk_enabled", sk_enabled):
            while self.card_container.count():
                item = self.card_container.takeAt(0)
                widget = item.widget()
                if widget is not None:
                    widget.deleteLater()
            del self.cards
        if not hasattr(self, 'cards'):
            self._build_cards()
        self._sk_enabled = sk_enabled
        for card in self.cards:
            if hasattr(card, 'refresh'):
                card.refresh()

    def _build_cards(self):
        if hasattr(self, 'cards'):
            return
        sl = self.card_container
        self.cards = []

        def add(card):
            sl.addWidget(card)
            self.cards.append(card)

        def card(**kw):
            return SettingsCard(
                theme_colors=self.theme_colors,
                controller=self.controller,
                root_window=self.root_window,
                fernet=self.fernet,
                **kw
            )

        is_dark = self.is_dark

        if not self.fake_mode:
            sl.addWidget(_section_header("Application", self.theme_colors))
            self.update_card = UpdateSettingsCard(
                self.scroll.widget(), self.controller, self.theme_colors
            )
            add(self.update_card)

        # ── 🎨 Appearance ─────────────────────────────────────────
        sl.addWidget(_section_header("🎨  Appearance", self.theme_colors))
        add(card(
            title="Theme",
            icon="",
            description="Switch between Light and Dark interface theme.",
            actions=[{
                "type": "toggle",
                "state": is_dark,
                "cmd": self.controller.toggle_theme_mode if self.controller else None,
                "show_icon": True
            }]
        ))

        # ── 🔐 Security ───────────────────────────────────────────
        sl.addWidget(_section_header("🔐  Security", self.theme_colors))
        add(card(
            title="Master Password",
            icon="🔑",
            description="Change your primary vault access key.",
            actions=[{
                "text": "Change Password",
                "cmd": lambda: change_master_password(
                    self.root_window, self.fernet, self.controller
                ),
                "type": "primary"
            }]
        ))

        if not self.fake_mode:
            sk_enabled = get_kdf_params().get("sk", False)
            add(card(
                title="Secret Key",
                icon="🗝️",
                description=(
                    "Enabled - your vault needs this key as well as your password."
                    if sk_enabled else
                    "Add a second, offline key so a stolen database or backup alone "
                    "can never be cracked, even with the right password."
                ),
                actions=[
                    {"text": "Show Emergency Kit",
                     "cmd": lambda: show_emergency_kit_flow(self.controller),
                     "type": "secondary"},
                    {"text": "Verify my copy",
                     "cmd": lambda: verify_emergency_kit_flow(self.controller),
                     "type": "secondary"},
                ] if sk_enabled else [{
                    "text": "Add a Secret Key",
                    "cmd": lambda: enable_secret_key_flow(self.controller),
                    "type": "primary"
                }]
            ))
            add(card(
                title="Two-Factor Authentication",
                icon="🔐",
                description="Add an extra security layer using a TOTP authenticator app.",
                is_otp_card=True
            ))
            add(card(
                title="Auto Lock",
                icon="🔒",
                description="Automatically lock the vault after a period of inactivity.",
                is_autolock_card=True
            ))
            add(card(
                title="Lock on Minimize",
                icon="🗕️",
                description="Instantly lock the vault whenever the app window is minimized.",
                actions=[{
                    "type": "toggle",
                    "state": get_lock_on_minimize(),
                    "cmd": self._toggle_lock_on_minimize,
                }]
            ))
            add(card(
                title="🔒 Notes Encryption",
                icon="",
                description="All entry notes are AES-256 encrypted. They cannot be read without your master password.",
                status="Enabled",
                status_type="success"
            ))

        if not self.fake_mode:
            add(card(
                title="Decoy Vault",
                icon="🎭",
                description="Show fake passwords under duress to protect your real data.",
                actions=[{
                    "text": "Configure Decoy",
                    "cmd": lambda: open_decoy_settings(
                        self.root_window, self.fernet, self.controller
                    ),
                    "type": "primary"
                }]
            ))

        # ── ☁️ Backup & Data ──────────────────────────────────────
        sl.addWidget(_section_header("☁️  Backup & Data", self.theme_colors))
        from core.config import is_cloud_synced_path
        is_cloud = is_cloud_synced_path(BACKUP_DIR)
        if not self.fake_mode:      # a decoy session must never touch real backups
            add(card(
                title="Vault Backup",
                icon="☁️",
                description=(
                    "\u26a0 This backup is synced to the cloud and protected by your master password "
                    "only. Add a Secret Key (Security section) so a stolen cloud copy cannot be attacked."
                    if (is_cloud and not get_kdf_params().get("sk")) else
                    "Create a local or cloud backup of your encrypted vault."),
                status="Cloud Enabled" if is_cloud else "Local Only",
                status_type="success" if is_cloud else "warning",
                actions=[{
                    "text": "Backup Now",
                    "cmd": lambda: manual_backup(self.root_window, self.fernet),
                    "type": "primary"
                }]
            ))
            add(card(
                title="Export Vault",
                icon="📤",
                description="Export your vault data to a portable encrypted file.",
                actions=[{
                    "text": "Export",
                    "cmd": lambda: gui_export(self.root_window, self.fernet, self.controller),
                    "type": "secondary"
                }]
            ))
            add(card(
                title="Import Vault",
                icon="📥",
                description="Restore vault data from a previously exported file.",
                actions=[{
                    "text": "Import",
                    "cmd": lambda: gui_import(self.root_window, self.fernet, self.controller),
                    "type": "secondary"
                }]
            ))
        add(card(
            title="Import from Browser / Bitwarden",
            icon="🌐",
            description="Import passwords from Chrome, Firefox, or Bitwarden CSV export.",
            actions=[{
                "text": "Import CSV",
                "cmd": lambda: gui_csv_import(self.root_window, self.fernet, self.controller),
                "type": "secondary"
            }]
        ))

        # ── 🔔 Notifications ──────────────────────────────────────
        if not self.fake_mode:
            sl.addWidget(_section_header("🔔  Notifications", self.theme_colors))
            add(card(
                title="Email Notifications",
                icon="🔔",
                description="Receive security alerts and login notifications via email.",
                is_notification_card=True
            ))
        sl.addWidget(_section_header("⚙️  System", self.theme_colors))
        add(card(
            title="Clipboard Auto-Clear",
            icon="📋",
            description=f"Copied passwords are cleared from clipboard after {CLIPBOARD_CLEAR_SEC} seconds.",
            status="Enabled",
            status_type="success"
        ))

        # ── 🚨 Danger Zone ────────────────────────────────────────
        sl.addWidget(_section_header("🚨  Danger Zone", self.theme_colors))

        def _logout_confirm():
            if ask_yesno(self.root_window, "Log Out",
                         "Are you sure you want to end your session?",
                         yes_label="Log Out", no_label="Cancel",
                         accent_type="warning"):
                if self.controller:
                    self.controller.logout()

        danger = DangerCard(
            parent=self,
            title="Log Out",
            icon="🚪",
            description="End your current session and return to the login screen.",
            btn_text="Log Out",
            btn_cmd=_logout_confirm,
            theme_colors=self.theme_colors
        )
        sl.addWidget(danger)
        self.cards.append(danger)

        sl.addSpacing(40)

    def get_scroll_position(self):
        return self.scroll.verticalScrollBar().value() if hasattr(self, 'scroll') else 0

    def set_scroll_position(self, value):
        if hasattr(self, 'scroll'):
            self.scroll.verticalScrollBar().setValue(value)

    def _toggle_lock_on_minimize(self, *_):
        current = get_lock_on_minimize()
        set_lock_on_minimize(not current)
        show_toast(
            self.root_window,
            f"Lock on minimize {'enabled' if not current else 'disabled'}",
            "success", duration=2000
        )
