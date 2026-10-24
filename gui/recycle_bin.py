import sys
from datetime import datetime, timezone
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QFrame, QScrollArea, QSizePolicy, QPushButton,
                             QProgressBar)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont, QColor, QCursor, QPainter, QLinearGradient

from core.database import fetch_deleted_entries, restore_entry_db, hard_delete_entry_db, fetch_entry_details
from core.crypto import decrypt_entry
from gui.modern_dialogs import ask_yesno, show_error
from gui.toast import show_toast
from gui.components.buttons import ModernButton
from gui.theme import get_theme, get_theme_colors

try:
    from core.decoy import safe_decrypt_fake
except ImportError:
    safe_decrypt_fake = None


# ── Smart title helper — preserves brand capitalisation ──────────────────────
_BRAND_MAP = {
    "instagram": "Instagram", "linkedin": "LinkedIn", "youtube": "YouTube",
    "github": "GitHub", "gitlab": "GitLab", "paypal": "PayPal",
    "whatsapp": "WhatsApp", "ios": "iOS", "macos": "macOS",
    "icloud": "iCloud", "netflix": "Netflix", "spotify": "Spotify",
    "facebook": "Facebook", "twitter": "Twitter", "tiktok": "TikTok",
    "amazon": "Amazon", "gmail": "Gmail", "outlook": "Outlook",
    "discord": "Discord", "slack": "Slack", "reddit": "Reddit",
    "snapchat": "Snapchat", "twitch": "Twitch", "dropbox": "Dropbox",
    "microsoft": "Microsoft", "google": "Google", "apple": "Apple",
    "pinterest": "Pinterest", "tumblr": "Tumblr", "shopify": "Shopify",
}


def _smart_title(name: str) -> str:
    """Capitalise service names without mangling mixed-case brands like LinkedIn."""
    if not name:
        return name
    lower = name.strip().lower()
    if lower in _BRAND_MAP:
        return _BRAND_MAP[lower]
    # Capitalise only the very first letter; leave the rest untouched
    s = name.strip()
    return s[0].upper() + s[1:] if len(s) > 1 else s.upper()

def _outline_btn(parent, text, command, color, width=120, height=34):
    """Outlined button — transparent bg, colored border & text."""
    btn = QPushButton(text, parent)
    btn.setFixedSize(width, height)
    btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
    btn.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
    btn.setStyleSheet(f"""
        QPushButton {{
            background: transparent;
            color: {color};
            border: 1.5px solid {color};
            border-radius: 8px;
        }}
        QPushButton:hover {{
            background: rgba(255,255,255,0.07);
        }}
        QPushButton:disabled {{
            color: rgba(150,150,150,0.5);
            border-color: rgba(150,150,150,0.3);
        }}
    """)
    btn.clicked.connect(command)
    return btn


class RecycleBinRow(QFrame):
    def __init__(self, parent=None, entry_id=None, service="", login="",
                 deleted_date_str="", days_left=30, theme_colors=None,
                 on_restore=None, on_hard_delete=None):
        super().__init__(parent)
        self.entry_id = entry_id
        self.service = service
        self.login = login
        self.theme_colors = theme_colors
        self.on_restore = on_restore
        self.on_hard_delete = on_hard_delete
        self.is_dark = theme_colors.get('bg') == "#121212"
        self.days_left = days_left

        self._base_bg = theme_colors['bg_card']
        self._base_border = "#2a2a3a" if self.is_dark else "#e8e8f0"
        self._apply_style(self._base_bg, self._base_border)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 12, 16, 12)
        main_layout.setSpacing(8)

        # Top row: info + actions
        top = QHBoxLayout()
        top.setSpacing(0)

        # Info
        info = QVBoxLayout()
        info.setSpacing(3)

        # Capitalize service name
        svc_display = _smart_title(service.strip()) if service else "Unknown"
        title_lbl = QLabel(svc_display)
        title_lbl.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        title_lbl.setStyleSheet(
            f"color: {theme_colors['fg']}; border: none; background: transparent;"
        )
        info.addWidget(title_lbl)

        if login:
            login_lbl = QLabel(login)
            login_lbl.setFont(QFont("Segoe UI", 9))
            login_lbl.setStyleSheet(
                f"color: {theme_colors['fg_secondary']}; border: none; background: transparent;"
            )
            info.addWidget(login_lbl)

        # Deletion info with urgency color
        meta_row = QHBoxLayout()
        meta_row.setSpacing(6)

        date_lbl = QLabel(deleted_date_str)
        date_lbl.setFont(QFont("Segoe UI", 8))
        date_lbl.setStyleSheet(
            f"color: {theme_colors['fg_secondary']}; border: none; background: transparent;"
        )
        meta_row.addWidget(date_lbl)

        sep = QLabel("•")
        sep.setStyleSheet(
            f"color: {theme_colors['fg_secondary']}; border: none; background: transparent;"
        )
        meta_row.addWidget(sep)

        # Color-code urgency and set dynamic text
        if days_left <= 1:
            urgency_color = "#ef4444"   # Red
            days_text = "⚠️ Deleting tomorrow!"
        elif days_left <= 6:
            urgency_color = "#ef4444"   # Red
            days_text = f"⚠️ Only {days_left} days left!"
        elif days_left <= 22:
            urgency_color = "#f59e0b"   # Orange
            days_text = f"Permanently deleted in {days_left} days"
        else:
            urgency_color = theme_colors['fg_secondary']
            days_text = f"Permanently deleted in {days_left} days"

        warn_lbl = QLabel(days_text)
        warn_lbl.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold if days_left <= 6 else QFont.Weight.Normal))
        warn_lbl.setStyleSheet(
            f"color: {urgency_color}; border: none; background: transparent;"
        )
        meta_row.addWidget(warn_lbl)
        meta_row.addStretch()

        info.addLayout(meta_row)
        top.addLayout(info, 1)

        # Action buttons — right side
        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        restore_btn = ModernButton(
            self, text="Restore",
            command=self._handle_restore,
            bg_color="#10b981", hover_color="#059669", fg_color="#ffffff",
            width=90, height=32, font_size=9
        )
        actions.addWidget(restore_btn)

        delete_btn = _outline_btn(
            self, "Delete Forever", self._handle_hard_delete,
            color="#ef4444", width=130, height=32
        )
        actions.addWidget(delete_btn)

        top.addLayout(actions)
        main_layout.addLayout(top)

        # Deletion progress bar (fills as 30-day window passes)
        progress_pct = max(0, min(100, int((30 - days_left) / 30 * 100)))
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(progress_pct)
        bar.setFixedHeight(4)
        bar.setTextVisible(False)
        bar_color = "#ef4444" if days_left <= 6 else "#f59e0b" if days_left <= 22 else "#00b4d8"
        bar.setStyleSheet(f"""
            QProgressBar {{
                background: {'#2a2a3a' if self.is_dark else '#e8e8f0'};
                border: none;
                border-radius: 2px;
            }}
            QProgressBar::chunk {{
                background: {bar_color};
                border-radius: 2px;
            }}
        """)
        main_layout.addWidget(bar)

    def _apply_style(self, bg, border):
        self.setStyleSheet(f"""
            QFrame {{
                background-color: {bg};
                border: 1.5px solid {border};
                border-radius: 12px;
            }}
        """)

    def _handle_restore(self):
        if self.on_restore:
            self.on_restore(self.entry_id)

    def _handle_hard_delete(self):
        if self.on_hard_delete:
            self.on_hard_delete(self.entry_id, self.service)

    def enterEvent(self, event):
        bg = "#1e1e30" if self.is_dark else "#f1f5ff"
        border = "#3b4a6b" if self.is_dark else "#c7d2fe"
        self._apply_style(bg, border)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._apply_style(self._base_bg, self._base_border)
        super().leaveEvent(event)


class RecycleBinScreen(QWidget):
    """Recycle Bin UI showing soft-deleted passwords."""

    def __init__(self, root_window, fernet, theme_colors, fake_mode=False,
                 controller=None, on_back=None):
        super().__init__(root_window)
        self.root_window = root_window
        self.fernet = fernet
        self.theme_colors = theme_colors
        self.fake_mode = fake_mode
        self.controller = controller
        self.on_back = on_back
        self.is_dark = theme_colors.get('bg') == "#121212"

        self.all_rows_data = []
        self.displayed_count = 0
        self.PAGE_SIZE = 20
        self._is_rendering = False
        self.rows_widgets = {}

        self._setup_layout()
        self.refresh_list()

    def _setup_layout(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(28, 28, 28, 16)
        main_layout.setSpacing(0)

        # ── Header ────────────────────────────────────────────────
        header = QHBoxLayout()

        title_lbl = QLabel("🗑  Recycle Bin")
        title_lbl.setFont(QFont("Segoe UI", 24, QFont.Weight.Bold))
        title_lbl.setStyleSheet(
            f"color: {self.theme_colors['fg']}; border: none; background: transparent;"
        )
        header.addWidget(title_lbl)
        header.addStretch()

        self.empty_btn = _outline_btn(
            self, "Empty Recycle Bin",
            self.empty_bin, color="#ef4444",
            width=190, height=38
        )
        header.addWidget(self.empty_btn)

        main_layout.addLayout(header)
        main_layout.addSpacing(4)

        sub = QLabel("Deleted passwords reside here for 30 days before permanent removal.")
        sub.setFont(QFont("Segoe UI", 11))
        fg2 = "#a78bfa" if self.is_dark else "#6366f1"
        sub.setStyleSheet(f"color: {fg2}; background: transparent; border: none;")
        main_layout.addWidget(sub)
        main_layout.addSpacing(16)

        # ── Gradient divider ──────────────────────────────────────
        div = QFrame()
        div.setFixedHeight(2)
        div.setStyleSheet("""
            QFrame {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #ef4444, stop:0.5 #7b4fff, stop:1 transparent);
                border: none;
            }
        """)
        main_layout.addWidget(div)
        main_layout.addSpacing(12)

        # ── Scroll area ───────────────────────────────────────────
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
            QScrollBar::handle:vertical:hover {{ background: #ef4444; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
        """)

        self.scroll_content = QWidget()
        self.scroll_content.setStyleSheet("background: transparent;")
        self.list_layout = QVBoxLayout(self.scroll_content)
        self.list_layout.setContentsMargins(0, 0, 8, 20)
        self.list_layout.setSpacing(10)
        self.list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self.scroll.setWidget(self.scroll_content)
        main_layout.addWidget(self.scroll, 1)

    def _empty_state(self):
        """Rich centered empty state widget."""
        w = QWidget()
        w.setStyleSheet("background: transparent;")
        vb = QVBoxLayout(w)
        vb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        vb.setSpacing(10)

        icon = QLabel("🗑")
        icon.setFont(QFont("Segoe UI Emoji", 48))
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setStyleSheet("border: none; background: transparent;")
        vb.addWidget(icon)

        t = QLabel("Your Recycle Bin is Empty")
        t.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t.setStyleSheet(
            f"color: {self.theme_colors['fg']}; border: none; background: transparent;"
        )
        vb.addWidget(t)

        s = QLabel("Deleted passwords will appear here for 30 days\nbefore being permanently removed.")
        s.setFont(QFont("Segoe UI", 10))
        s.setAlignment(Qt.AlignmentFlag.AlignCenter)
        s.setWordWrap(True)
        s.setStyleSheet(
            f"color: {self.theme_colors['fg_secondary']}; border: none; background: transparent;"
        )
        vb.addWidget(s)
        return w

    def refresh_list(self):
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        self.rows_widgets = {}
        self.all_rows_data = fetch_deleted_entries(fake=self.fake_mode, fernet=self.fernet)
        self.displayed_count = 0
        self._is_rendering = False

        current_count = len(self.all_rows_data) if self.all_rows_data else 0

        if current_count == 0:
            self.empty_btn.setEnabled(False)
            self.list_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.list_layout.addWidget(self._empty_state())
            return

        self.list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.empty_btn.setEnabled(True)
        self.empty_btn.setText(f"Empty Recycle Bin ({current_count})")
        self._render_next_page()

    def _render_next_page(self):
        if self._is_rendering:
            return
        start_idx = self.displayed_count
        if start_idx >= len(self.all_rows_data):
            return

        self._is_rendering = True
        end_idx = min(start_idx + self.PAGE_SIZE, len(self.all_rows_data))
        batch = self.all_rows_data[start_idx:end_idx]

        batch_ids = [r[0] for r in batch]
        detailed_rows = fetch_entry_details(batch_ids, fake=self.fake_mode)
        details_lookup = {r[0]: (r[1], r[2]) for r in detailed_rows}

        for id_, service_name in batch:
            updated_at_raw, blob = details_lookup.get(id_, (None, None))
            if not blob:
                continue

            try:
                payload = (
                    safe_decrypt_fake(self.fernet, blob)
                    if self.fake_mode and safe_decrypt_fake
                    else decrypt_entry(self.fernet, blob)
                )
            except Exception:
                continue

            service = payload.get("service", "Unknown")
            login = payload.get("login", "")

            deleted_date_str = "Deleted recently"
            days_left = 30
            if updated_at_raw and updated_at_raw != "—":
                try:
                    dt = datetime.fromisoformat(updated_at_raw.replace("Z", "+00:00"))
                    deleted_date_str = f"Deleted: {dt.strftime('%b %d, %Y')}"
                    now = datetime.now(timezone.utc)
                    days_passed = (now.date() - dt.date()).days
                    days_left = max(0, 30 - days_passed)
                except Exception:
                    pass

            row = RecycleBinRow(
                self.scroll_content,
                entry_id=id_,
                service=service,
                login=login,
                deleted_date_str=deleted_date_str,
                days_left=days_left,
                theme_colors=self.theme_colors,
                on_restore=self.restore_item,
                on_hard_delete=self.hard_delete_item
            )
            self.list_layout.addWidget(row)
            self.rows_widgets[id_] = row

        self.displayed_count = end_idx
        self._is_rendering = False

    def remove_item_ui(self, entry_id):
        if entry_id in self.rows_widgets:
            widget = self.rows_widgets[entry_id]
            self.list_layout.removeWidget(widget)
            widget.deleteLater()
            del self.rows_widgets[entry_id]

            current_count = len(self.rows_widgets)
            if current_count == 0:
                self.refresh_list()
            else:
                self.empty_btn.setText(f"Empty Recycle Bin ({current_count})")

    def _backup_after_change(self):
        """Keep the OneDrive backup in sync with any Recycle Bin change."""
        if self.fake_mode:
            return
        try:
            from gui.vault_actions import run_backup_silent
            run_backup_silent(self.fernet)
        except Exception:
            pass

    def restore_item(self, entry_id):
        restore_entry_db(entry_id, fake=self.fake_mode)
        if self.controller:
            self.controller.data_stale = True
        self._backup_after_change()
        show_toast(self.root_window, "Entry Restored!", "success", 2000)
        self.remove_item_ui(entry_id)

    def hard_delete_item(self, entry_id, service_name):
        confirm = ask_yesno(
            self.root_window,
            "Permanent Delete",
            f"Are you sure you want to permanently delete '{_smart_title(service_name)}'?\n\nThis cannot be undone.",
            yes_label="Delete Forever",
            no_label="Cancel",
            accent_type="warning"
        )
        if confirm:
            hard_delete_entry_db(entry_id, fake=self.fake_mode)
            self._backup_after_change()
            show_toast(self.root_window, "Permanently Deleted", "success", 2000)
            self.remove_item_ui(entry_id)

    def empty_bin(self):
        rows = fetch_deleted_entries(fake=self.fake_mode, fernet=self.fernet)
        if not rows:
            return
        count = len(rows)
        confirm = ask_yesno(
            self.root_window,
            "Empty Recycle Bin",
            f"This will permanently delete all {count} password{'s' if count != 1 else ''}.\n\nThis cannot be undone.",
            yes_label="Yes, Empty All",
            no_label="Cancel",
            accent_type="warning"
        )
        if confirm:
            for id_, _ in rows:
                hard_delete_entry_db(id_, fake=self.fake_mode)
            self._backup_after_change()
            show_toast(self.root_window, "Recycle Bin Emptied", "success", 3000)
            self.refresh_list()
