import time
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                             QFrame, QScrollArea, QSizePolicy, QCheckBox, QPushButton, QApplication,
                             QGraphicsOpacityEffect)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer, QSize, QEvent, QPropertyAnimation, QEasingCurve
from PyQt6.QtGui import QFont, QColor, QCursor, QPixmap, QPainter, QBrush, QPen

from gui.theme import get_theme_colors, get_theme
from core.crypto import decrypt_entry
from core.database import fetch_vault_entries_paged, count_vault_entries, fetch_entry_details

# Known brand capitalizations
_BRAND_MAP = {
    "linkedin": "LinkedIn",
    "youtube": "YouTube",
    "github": "GitHub",
    "gmail": "Gmail",
    "facebook": "Facebook",
    "instagram": "Instagram",
    "twitter": "Twitter",
    "whatsapp": "WhatsApp",
    "paypal": "PayPal",
    "netflix": "Netflix",
    "spotify": "Spotify",
    "amazon": "Amazon",
    "microsoft": "Microsoft",
    "google": "Google",
    "apple": "Apple",
    "discord": "Discord",
    "reddit": "Reddit",
    "snapchat": "Snapchat",
    "tiktok": "TikTok",
    "pinterest": "Pinterest",
    "dropbox": "Dropbox",
    "slack": "Slack",
    "zoom": "Zoom",
    "shopify": "Shopify",
    "wordpress": "WordPress",
    "twitch": "Twitch",
    "ebay": "eBay",
    "stackoverflow": "Stack Overflow",
    "bitbucket": "Bitbucket",
    "gitlab": "GitLab",
    "heroku": "Heroku",
    "digitalocean": "DigitalOcean",
}


def smart_capitalize(name: str) -> str:
    """Capitalize a service name, respecting known brand names."""
    if not name:
        return name
    key = name.strip().lower().replace(" ", "")
    if key in _BRAND_MAP:
        return _BRAND_MAP[key]
    # Title-case each word
    return " ".join(w.capitalize() for w in name.split())

try:
    from core.decoy import safe_decrypt_fake
except ImportError:
    safe_decrypt_fake = None


_avatar_cache = {}

class ServiceAvatar(QLabel):
    def __init__(self, parent=None, service_name="", size=40, bg_color=None):
        super().__init__(parent)
        self.service_name = service_name
        self.size_val = size
        self.bg_color = bg_color or "#1e1e1e"
        self.setFixedSize(size, size)
        self.render_avatar()

    def render_avatar(self):
        cache_key = f"{self.service_name}_{self.size_val}_{self.bg_color}"
        if cache_key in _avatar_cache:
            self.setPixmap(_avatar_cache[cache_key])
            return

        color = self._get_color(self.service_name)
        letter = self.service_name[0].upper() if self.service_name else "?"

        pixmap = QPixmap(self.size_val, self.size_val)
        pixmap.fill(QColor(self.bg_color))

        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(color)))
        painter.drawEllipse(0, 0, self.size_val, self.size_val)

        painter.setPen(QPen(QColor("white")))
        font = QFont("Segoe UI", int(self.size_val * 0.52), QFont.Weight.Bold)
        painter.setFont(font)
        painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, letter)
        painter.end()

        _avatar_cache[cache_key] = pixmap
        self.setPixmap(pixmap)

    def _get_color(self, text):
        colors = ["#e74c3c","#e67e22","#f1c40f","#2ecc71","#1abc9c","#3498db","#9b59b6","#34495e","#d35400","#c0392b","#27ae60","#2980b9","#8e44ad","#2c3e50"]
        hash_val = sum(ord(c) for c in text) if text else 0
        return colors[hash_val % len(colors)]

    def config_bg(self, color):
        if self.bg_color == color: return
        self.bg_color = color
        self.render_avatar()


class VaultRow(QFrame):
    clicked = pyqtSignal(int)
    doubleClicked = pyqtSignal(int)
    rightClicked = pyqtSignal(object, int)
    editClicked = pyqtSignal(int)
    deleteClicked = pyqtSignal(int)

    def __init__(self, parent=None, entry_data=None, theme_colors=None):
        super().__init__(parent)
        self.entry_data = entry_data
        self.theme_colors = theme_colors
        self.selected = False
        self.hovered = False
        self.new_entry_highlight = False
        self.is_dark = theme_colors.get('bg') == "#121212"

        self.default_bg = theme_colors['bg_card']
        self.hover_bg = "#1e1e30" if self.is_dark else "#f1f5ff"

        self.setFixedHeight(72)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.main_layout = QHBoxLayout(self)
        self.main_layout.setContentsMargins(12, 8, 12, 8)
        self.main_layout.setSpacing(0)

        # Checkbox for bulk actions
        self.chk = QCheckBox()
        self.chk.setFixedSize(20, 20)
        self.chk.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.chk.setStyleSheet(self._checkbox_style())
        self.chk.stateChanged.connect(self._on_check_state_changed)
        self.main_layout.addWidget(self.chk)
        self.main_layout.addSpacing(6)

        # Favorite star
        self.fav_lbl = QLabel("")
        self.fav_lbl.setFont(QFont("Segoe UI Emoji", 10))
        self.fav_lbl.setFixedWidth(20)
        self.fav_lbl.setStyleSheet("color: #f59e0b; border: none; background: transparent;")
        self.main_layout.addWidget(self.fav_lbl)
        self.main_layout.addSpacing(6)

        # Avatar
        self.avatar = ServiceAvatar(self, "Unknown", 40, self.default_bg)
        self.avatar.setStyleSheet("border: none; background: transparent;")
        self.main_layout.addWidget(self.avatar)
        self.main_layout.addSpacing(12)

        # Text stack
        text_stack = QWidget()
        text_stack.setStyleSheet("border: none; background: transparent;")
        text_layout = QVBoxLayout(text_stack)
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(2)

        self.service_lbl = QLabel("...")
        self.service_lbl.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        self.service_lbl.setStyleSheet(
            f"color: {self.theme_colors['fg']}; border: none; background: transparent;"
        )
        text_layout.addWidget(self.service_lbl)

        self.login_lbl = QLabel("")
        self.login_lbl.setFont(QFont("Segoe UI", 9))
        self.login_lbl.setStyleSheet(
            f"color: {self.theme_colors['fg_secondary']}; border: none; background: transparent;"
        )
        text_layout.addWidget(self.login_lbl)
        self.main_layout.addWidget(text_stack, 1)

        # Right side column: badge + timestamp
        self.right_col = QWidget()
        self.right_col.setStyleSheet("border: none; background: transparent;")
        self.right_col.setFixedWidth(240)
        right_layout = QVBoxLayout(self.right_col)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(4)
        right_layout.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        badges_layout = QHBoxLayout()
        badges_layout.setContentsMargins(0, 0, 0, 0)
        badges_layout.setSpacing(6)
        badges_layout.setAlignment(Qt.AlignmentFlag.AlignRight)

        # 1. Reused Badge
        self.reused_badge_lbl = QLabel("")
        self.reused_badge_lbl.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        self.reused_badge_lbl.setFixedHeight(20)
        self.reused_badge_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.reused_badge_lbl.hide()
        badges_layout.addWidget(self.reused_badge_lbl)

        # 2. Age Warning Badge
        self.age_badge_lbl = QLabel("")
        self.age_badge_lbl.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        self.age_badge_lbl.setFixedHeight(20)
        self.age_badge_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.age_badge_lbl.hide()
        badges_layout.addWidget(self.age_badge_lbl)

        # 3. Strength Badge
        self.badge_lbl = QLabel("")
        self.badge_lbl.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        self.badge_lbl.setFixedHeight(20)
        self.badge_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.badge_lbl.setStyleSheet(
            "color: #ffffff; padding: 1px 8px; border-radius: 10px; border: none; background: transparent;"
        )
        badges_layout.addWidget(self.badge_lbl)

        right_layout.addLayout(badges_layout)

        self.time_lbl = QLabel("")
        self.time_lbl.setFont(QFont("Segoe UI", 8))
        self.time_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.time_lbl.setStyleSheet(
            f"color: {self.theme_colors['fg_secondary']}; border: none; background: transparent;"
        )
        right_layout.addWidget(self.time_lbl, alignment=Qt.AlignmentFlag.AlignRight)

        self.main_layout.addWidget(self.right_col)

        # Actions container (for hover actions)
        self.actions_container = QWidget()
        self.actions_container.setStyleSheet("border: none; background: transparent;")
        self.actions_container.setFixedWidth(240)
        actions_layout = QHBoxLayout(self.actions_container)
        actions_layout.setContentsMargins(0, 0, 0, 0)
        actions_layout.setSpacing(6)
        actions_layout.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        # Copy Action
        self.btn_copy = QPushButton("📋")
        self.btn_copy.setToolTip("Copy Password")
        self.btn_copy.setAccessibleName("Copy password")
        self.btn_copy.setFixedSize(30, 30)
        self.btn_copy.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_copy.setStyleSheet(self._action_btn_style("#00b4d8"))
        self.btn_copy.clicked.connect(self._handle_copy_clicked)
        self._copy_feedback_timer = QTimer(self)
        self._copy_feedback_timer.setSingleShot(True)
        self._copy_feedback_timer.timeout.connect(self._reset_copy_feedback)
        actions_layout.addWidget(self.btn_copy)

        # Edit Action
        self.btn_edit = QPushButton("✏️")
        self.btn_edit.setToolTip("Edit Entry")
        self.btn_edit.setAccessibleName("Edit password entry")
        self.btn_edit.setFixedSize(30, 30)
        self.btn_edit.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_edit.setStyleSheet(self._action_btn_style("#a78bfa"))
        self.btn_edit.clicked.connect(self._handle_edit_clicked)
        actions_layout.addWidget(self.btn_edit)

        # Delete Action
        self.btn_delete = QPushButton("🗑️")
        self.btn_delete.setToolTip("Delete Entry")
        self.btn_delete.setAccessibleName("Delete password entry")
        self.btn_delete.setFixedSize(30, 30)
        self.btn_delete.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_delete.setStyleSheet(self._action_btn_style("#ef4444"))
        self.btn_delete.clicked.connect(self._handle_delete_clicked)
        actions_layout.addWidget(self.btn_delete)

        self.main_layout.addWidget(self.actions_container)
        self.actions_container.hide()

        if entry_data:
            self.update_metadata(entry_data)
        self._update_style()

    def _checkbox_style(self):
        from core.app_context import get_resource_path
        check_path = get_resource_path("assets/check.svg").replace("\\", "/")
        border = "#555565" if self.is_dark else "#b4b4c4"
        bg = "#1e1e1e" if self.is_dark else "#ffffff"
        return f"""
            QCheckBox {{
                background: transparent;
                border: none;
            }}
            QCheckBox::indicator {{
                width: 16px;
                height: 16px;
                border-radius: 4px;
            }}
            QCheckBox::indicator:unchecked {{
                border: 2px solid {border};
                background-color: {bg};
            }}
            QCheckBox::indicator:unchecked:hover {{
                border: 2px solid #00b4d8;
                background-color: {bg};
            }}
            QCheckBox::indicator:checked {{
                border: 2px solid #00b4d8;
                background-color: #00b4d8;
                image: url({check_path});
            }}
            QCheckBox::indicator:checked:hover {{
                border: 2px solid #0096c7;
                background-color: #0096c7;
                image: url({check_path});
            }}
        """

    def _action_btn_style(self, hover_color):
        border = "#444" if self.is_dark else "#ccc"
        bg = "#2a2a2a" if self.is_dark else "#f3f4f6"
        return f"""
            QPushButton {{
                background-color: {bg};
                border: 1px solid {border};
                border-radius: 6px;
                font-size: 10pt;
                color: {self.theme_colors.get('fg', '#ffffff')};
            }}
            QPushButton:hover {{
                background-color: {hover_color};
                color: #ffffff;
                border: 1px solid {hover_color};
            }}
        """

    def _on_check_state_changed(self, state):
        if not self.entry_data:
            return
        eid = self.entry_data['id']
        p = self.parent()
        while p and not hasattr(p, "checked_ids"):
            p = p.parent()
        if p and hasattr(p, "checked_ids"):
            if state == 2: # Checked
                p.checked_ids.add(eid)
            else:
                p.checked_ids.discard(eid)
            p.checkedItemsChanged.emit(list(p.checked_ids))

    def _handle_edit_clicked(self):
        if self.entry_data:
            self.editClicked.emit(self.entry_data['id'])

    def _handle_delete_clicked(self):
        if self.entry_data:
            self.deleteClicked.emit(self.entry_data['id'])

    def _handle_copy_clicked(self):
        if not self.entry_data:
            return
        p = self.parent()
        while p and not hasattr(p, "fernet"):
            p = p.parent()
        if p and hasattr(p, "fernet"):
            fernet = p.fernet
            fake_mode = p.fake_mode
            eid = self.entry_data['id']
            details = p._details_cache.get(eid)
            pwd = ""
            if details and details.get('password'):
                pwd = details['password']
            else:
                from core.database import fetch_entry_details
                rows = fetch_entry_details([eid], fake_mode)
                if rows:
                    _, _, blob = rows[0]
                    try:
                        payload = safe_decrypt_fake(fernet, blob) if fake_mode else decrypt_entry(fernet, blob)
                        pwd = payload.get("password", "")
                    except Exception:
                        pwd = ""
            
            if pwd:
                from core.utils import copy_and_clear
                copy_and_clear(pwd)
                self.btn_copy.setText("\u2713")
                self.btn_copy.setStyleSheet(self._action_btn_style("#22c55e"))
                self._copy_feedback_timer.start(1100)
                from gui.toast import show_toast
                show_toast(self.window(), "Copied! Will clear in 15s", "success", duration=15000)

    def _reset_copy_feedback(self):
        self.btn_copy.setText("\U0001F4CB")
        self.btn_copy.setStyleSheet(self._action_btn_style("#00b4d8"))

    def apply_theme(self, theme_colors):
        self.theme_colors = theme_colors
        self.is_dark = theme_colors.get('bg') == "#121212"
        self.default_bg = theme_colors['bg_card']
        self.hover_bg = "#1e1e30" if self.is_dark else "#f1f5ff"
        self.service_lbl.setStyleSheet(
            f"color: {self.theme_colors['fg']}; border: none; background: transparent;"
        )
        self.login_lbl.setStyleSheet(
            f"color: {self.theme_colors['fg_secondary']}; border: none; background: transparent;"
        )
        self.time_lbl.setStyleSheet(
            f"color: {self.theme_colors['fg_secondary']}; border: none; background: transparent;"
        )
        self.chk.setStyleSheet(self._checkbox_style())
        self.btn_copy.setStyleSheet(self._action_btn_style("#00b4d8"))
        self.btn_edit.setStyleSheet(self._action_btn_style("#a78bfa"))
        self.btn_delete.setStyleSheet(self._action_btn_style("#ef4444"))
        self._update_style()

    def update_metadata(self, data, details=None):
        self.entry_data = data 
        self.selected = False
        self.hovered = False
        raw_service = data.get('service', 'Unknown')
        display_service = smart_capitalize(raw_service)
        self.service_lbl.setText(display_service)
        self.setAccessibleName(f"{display_service} password entry")
        self.setAccessibleDescription(
            f"Login {data.get('login', 'not shown')}. Press Enter to open, Space to select, or Delete to remove."
        )
        self.fav_lbl.setText("⭐" if data.get('favorite') else "")
        self.avatar.service_name = raw_service
        self.avatar.render_avatar()
        self.avatar.config_bg(self.default_bg)
        
        # Sync checkbox state
        p = self.parent()
        while p and not hasattr(p, "checked_ids"):
            p = p.parent()
        is_checked = False
        if p and hasattr(p, "checked_ids"):
            is_checked = data.get('id') in p.checked_ids
        self.chk.blockSignals(True)
        self.chk.setChecked(is_checked)
        self.chk.blockSignals(False)

        if details:
            self.update_details(details)
        else:
            self.login_lbl.setText(data.get('login', ''))
            self.login_lbl.setStyleSheet(f"color: {self.theme_colors['fg_secondary']}; border: none; background: transparent;")
            self.badge_lbl.setText("")
            self.badge_lbl.setStyleSheet("background: transparent;")
            self.age_badge_lbl.hide()
            self.reused_badge_lbl.hide()
            self.time_lbl.setText("")
            
        self._update_style()

    def update_details(self, details):
        if not details:
            return
        self.entry_data.update(details)
        new_service = details.get('service')
        if new_service and self.service_lbl.text() in ["...", "Unknown", ""]:
            self.service_lbl.setText(smart_capitalize(new_service))
            self.avatar.service_name = new_service
            self.avatar.render_avatar()

        self.login_lbl.setText(details.get('login', ''))

        # Update Age Warning Badge
        age_days = details.get("age_days", 0)
        if age_days >= 180:
            self.age_badge_lbl.setText("Very Old - Update!")
            self.age_badge_lbl.setStyleSheet(
                "color: #ffffff; background-color: #dc2626; "
                "padding: 2px 8px; border-radius: 10px; border: none;"
            )
            self.age_badge_lbl.show()
        elif age_days >= 90:
            self.age_badge_lbl.setText("Old")
            self.age_badge_lbl.setStyleSheet(
                "color: #ffffff; background-color: #d97706; "
                "padding: 2px 8px; border-radius: 10px; border: none;"
            )
            self.age_badge_lbl.show()
        else:
            self.age_badge_lbl.hide()

        # Update Reused Badge
        is_reused = details.get("is_reused", False)
        if is_reused:
            self.reused_badge_lbl.setText("⚠️ Reused")
            self.reused_badge_lbl.setStyleSheet(
                "color: #ffffff; background-color: #db2777; "
                "padding: 2px 8px; border-radius: 10px; border: none;"
            )
            self.reused_badge_lbl.show()
        else:
            self.reused_badge_lbl.hide()

        score_text = details.get('strength_text', '')
        strength_color = details.get('strength_color', 'transparent')

        if score_text:
            parts = score_text.split()
            pct = parts[-1] if parts else ""
            label_parts = [p for p in parts if p not in (parts[0], pct)]
            label = " ".join(label_parts) if label_parts else score_text
            compact = f"{label}  {pct}"
        else:
            compact = score_text

        self.badge_lbl.setText(compact)
        if strength_color != 'transparent':
            self.badge_lbl.setStyleSheet(
                f"color: #ffffff; background-color: {strength_color}; "
                f"padding: 2px 8px; border-radius: 10px; border: none;"
            )
        else:
            self.badge_lbl.setStyleSheet("background: transparent;")

        updated = details.get('updated', '')
        self.time_lbl.setText(updated)
        time_color = self._time_color(updated)
        self.time_lbl.setStyleSheet(
            f"color: {time_color}; border: none; background: transparent;"
        )

    def _time_color(self, time_str):
        if not time_str:
            return self.theme_colors.get('fg_secondary', '#888888')
        s = time_str.lower()
        if 'year' in s or ('day' in s and any(str(d) in s for d in range(90, 999))):
            return '#ef4444'
        if 'month' in s or ('day' in s and any(str(d) in s for d in range(30, 90))):
            return '#f59e0b'
        if 'day' in s:
            return '#f59e0b'
        return '#22c55e'

    def _update_style(self):
        bg = self.hover_bg if self.hovered or self.selected else self.default_bg
        is_dark = self.theme_colors.get('bg') == "#121212"
        if self.selected or self.new_entry_highlight:
            border = self.theme_colors['button_bg']
            if self.new_entry_highlight and not self.selected:
                bg = "#1b3540" if is_dark else "#e8f8ff"
        elif self.hasFocus():
            border = self.theme_colors['button_bg']
        elif self.hovered:
            border = "#3b4a6b" if is_dark else "#c7d2fe"
        else:
            border = "#2a2a3a" if is_dark else "#e8e8f0"
        self.setStyleSheet(
            f"QFrame {{ background-color: {bg}; border: 1.5px solid {border}; border-radius: 10px; }}"
        )
        if hasattr(self, 'avatar') and self.avatar:
            self.avatar.config_bg(bg)

    def enterEvent(self, event):
        self.hovered = True
        self._update_style()
        if hasattr(self, 'actions_container') and hasattr(self, 'right_col'):
            self.right_col.hide()
            self.actions_container.show()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.hovered = False
        self._update_style()
        if hasattr(self, 'actions_container') and hasattr(self, 'right_col'):
            self.actions_container.hide()
            self.right_col.show()
        super().leaveEvent(event)

    def focusInEvent(self, event):
        self._update_style()
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self._update_style()
        super().focusOutEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self.entry_data:
                self.clicked.emit(self.entry_data['id'])
        elif event.button() == Qt.MouseButton.RightButton:
            if self.entry_data:
                self.rightClicked.emit(event.globalPosition().toPoint(), self.entry_data['id'])
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        parent = self.parent()
        while parent and not hasattr(parent, "_move_selection"):
            parent = parent.parent()
        if parent and self.entry_data:
            entry_id = self.entry_data.get("id")
            if event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                parent._move_selection(-1 if event.key() == Qt.Key.Key_Up else 1)
                return
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                parent.rowDoubleClicked.emit(entry_id)
                return
            if event.key() == Qt.Key.Key_Delete:
                if parent.checked_ids:
                    parent.deleteCheckedRequested.emit()
                else:
                    parent.deleteRequested.emit(entry_id)
                return
            if event.key() == Qt.Key.Key_Space:
                self.chk.toggle()
                return
        super().keyPressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.entry_data:
            self.doubleClicked.emit(self.entry_data['id'])
        super().mouseDoubleClickEvent(event)

    def set_selected(self, is_selected):
        self.selected = is_selected
        self._update_style()

    def highlight_new_entry(self):
        self.new_entry_highlight = True
        self._update_style()
        QTimer.singleShot(1300, self._clear_new_entry_highlight)

    def _clear_new_entry_highlight(self):
        self.new_entry_highlight = False
        self._update_style()


class VaultList(QWidget):
    rowSelected = pyqtSignal(int)
    rowDoubleClicked = pyqtSignal(int)
    rowRightClicked = pyqtSignal(object, int)
    deleteRequested = pyqtSignal(int)
    deleteCheckedRequested = pyqtSignal()
    checkedItemsChanged = pyqtSignal(list)
    emptyActionRequested = pyqtSignal(bool)


    def __init__(self, parent=None, theme_colors=None, fernet=None, fake_mode=False):
        super().__init__(parent)
        self.theme_colors = theme_colors
        self.fernet = fernet
        self.fake_mode = fake_mode
        
        self.search_query = None
        self.category = "All"
        self.filter_type = "all"
        self.sort_by = "recent"   # "recent" | "alpha_asc" | "alpha_desc"
        self.total_count = 0
        self.selected_id = None
        self.checked_ids = set()
        
        self.top_index = 0
        self.visible_count = 0
        self.row_height = 76  # 72px row + spacing
        
        self._metadata = [] 
        self._details_cache = {} 
        self._lazy_timer = QTimer(self)
        self._lazy_timer.setSingleShot(True)
        self._lazy_timer.timeout.connect(self._lazy_fetch_visible)
        
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        
        self.scroll_area = QScrollArea()
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setStyleSheet("background: transparent;")
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_area.verticalScrollBar().valueChanged.connect(self._on_scrollbar)
        
        # Modern vertical scrollbar styling
        self.scroll_area.verticalScrollBar().setStyleSheet(f"""
            QScrollBar:vertical {{
                background: {self.theme_colors['bg']};
                width: 10px;
                margin: 0px;
            }}
            QScrollBar::handle:vertical {{
                background: {self.theme_colors['border']};
                min-height: 20px;
                border-radius: 5px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: {self.theme_colors['button_bg']};
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0px;
            }}
        """)
        
        self.container = QWidget()
        self.container.setStyleSheet("background: transparent;")
        
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setWidget(self.container)
        self.main_layout.addWidget(self.scroll_area)
        
        # 🔍 Center empty widget for "No matching passwords"
        self.empty_widget = QWidget()
        self.empty_widget.setStyleSheet("background: transparent;")
        empty_layout = QVBoxLayout(self.empty_widget)
        empty_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.setSpacing(12)
        
        self.empty_icon = QLabel("🔍")
        self.empty_icon.setFont(QFont("Segoe UI Emoji", 42))
        self.empty_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_icon.setStyleSheet("background: transparent; border: none;")
        empty_layout.addWidget(self.empty_icon)
        
        self.empty_title = QLabel("No Matching Passwords Found")
        self.empty_title.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        self.empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_title.setStyleSheet("color: #7b4fff; background: transparent; border: none;")
        empty_layout.addWidget(self.empty_title)
        
        self.empty_subtitle = QLabel("Double check your spelling or filter settings.")
        self.empty_subtitle.setFont(QFont("Segoe UI", 10))
        self.empty_subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_subtitle.setStyleSheet("color: #888888; background: transparent; border: none;")
        empty_layout.addWidget(self.empty_subtitle)

        self.empty_action_btn = QPushButton()
        self.empty_action_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.empty_action_btn.setMinimumHeight(38)
        self.empty_action_btn.setStyleSheet(
            f"QPushButton {{ background: {self.theme_colors['button_bg']}; "
            f"color: {self.theme_colors.get('button_fg', '#ffffff')}; "
            "border: none; border-radius: 8px; padding: 8px 16px; font-weight: 600; }"
            f"QPushButton:hover {{ background: {self.theme_colors['button_hover']}; }}"
            f"QPushButton:focus {{ border: 2px solid {self.theme_colors['fg']}; }}"
        )
        self.empty_action_btn.clicked.connect(
            lambda: self.emptyActionRequested.emit(self._has_vault_entries)
        )
        empty_layout.addWidget(self.empty_action_btn, alignment=Qt.AlignmentFlag.AlignHCenter)
        
        self.main_layout.addWidget(self.empty_widget)
        self.empty_widget.hide()
        self._has_vault_entries = False
        self._empty_icon_opacity = QGraphicsOpacityEffect(self.empty_icon)
        self.empty_icon.setGraphicsEffect(self._empty_icon_opacity)
        self._empty_icon_pulse = QPropertyAnimation(self._empty_icon_opacity, b"opacity", self)
        self._empty_icon_pulse.setDuration(1800)
        self._empty_icon_pulse.setStartValue(0.68)
        self._empty_icon_pulse.setKeyValueAt(0.5, 1.0)
        self._empty_icon_pulse.setEndValue(0.68)
        self._empty_icon_pulse.setEasingCurve(QEasingCurve.Type.InOutSine)
        self._empty_icon_pulse.setLoopCount(-1)
        
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.row_pool = []


    def apply_theme(self, theme):
        self.theme_colors = get_theme_colors(theme)
        self.empty_action_btn.setStyleSheet(
            f"QPushButton {{ background: {self.theme_colors['button_bg']}; "
            f"color: {self.theme_colors.get('button_fg', '#ffffff')}; "
            "border: none; border-radius: 8px; padding: 8px 16px; font-weight: 600; }"
            f"QPushButton:hover {{ background: {self.theme_colors['button_hover']}; }}"
            f"QPushButton:focus {{ border: 2px solid {self.theme_colors['fg']}; }}"
        )
        
        # Update scrollbar
        self.scroll_area.verticalScrollBar().setStyleSheet(f"""
            QScrollBar:vertical {{
                background: {self.theme_colors['bg']};
                width: 10px;
                margin: 0px;
            }}
            QScrollBar::handle:vertical {{
                background: {self.theme_colors['border']};
                min-height: 20px;
                border-radius: 5px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: {self.theme_colors['button_bg']};
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0px;
            }}
        """)
        
        # Update all rows in pool
        for row in self.row_pool:
            row.apply_theme(self.theme_colors)

        
    def resizeEvent(self, event):
        self.fit_count = event.size().height() // self.row_height
        new_visible = self.fit_count + 3
        if new_visible != self.visible_count:
            self.visible_count = new_visible
            self._adjust_pool()
        
        self._refresh_viewport()
        super().resizeEvent(event)

    def _adjust_pool(self):
        while len(self.row_pool) < self.visible_count:
            row = VaultRow(self.container, None, self.theme_colors)
            row.clicked.connect(self._handle_row_click)
            row.doubleClicked.connect(self.rowDoubleClicked.emit)
            row.rightClicked.connect(self.rowRightClicked.emit)
            row.editClicked.connect(self._handle_row_edit)
            row.deleteClicked.connect(self._handle_row_delete)
            row.show()
            self.row_pool.append(row)
            
        while len(self.row_pool) > self.visible_count:
            row = self.row_pool.pop()
            row.deleteLater()

    def _handle_row_edit(self, entry_id):
        self.selected_id = entry_id
        p = self.parent()
        while p and not hasattr(p, "controller"):
            p = p.parent()
        if p and p.controller:
            from gui.vault_actions import edit_selected
            edit_selected(p.controller)

    def _handle_row_delete(self, entry_id):
        self.selected_id = entry_id
        p = self.parent()
        while p and not hasattr(p, "controller"):
            p = p.parent()
        if p and p.controller:
            from gui.vault_actions import delete_selected
            delete_selected(p.controller)

    def refresh_data(self, search_query=None, category="All", filter_type="all"):
        self.search_query = search_query
        self.category = category
        self.filter_type = filter_type

        # Calculate duplicate passwords map
        from core.utils import get_duplicate_passwords_map
        self.reused_passwords = get_duplicate_passwords_map(self.fernet, self.fake_mode)
        
        self.checked_ids.clear()
        self.checkedItemsChanged.emit([])
        
        self._fetch_all_metadata()
        self._has_vault_entries = bool(
            self.total_count or count_vault_entries(self.fake_mode)
        )
        self.top_index = 0
        self._details_cache.clear()
        
        if self.total_count == 0:
            self.scroll_area.hide()
            self.empty_widget.show()
            if self._has_vault_entries:
                self.empty_icon.setText("\U0001F50D")
                self.empty_title.setText("No passwords match these filters")
                self.empty_subtitle.setText("Adjust your search or clear the active filters.")
                self.empty_action_btn.setText("Clear search and filters")
                self.empty_action_btn.setAccessibleName("Clear search and filters")
            else:
                self.empty_icon.setText("\U0001F511")
                self.empty_title.setText("Your vault is ready")
                self.empty_subtitle.setText("Add your first login to keep it safe here.")
                self.empty_action_btn.setText("Add your first password")
                self.empty_action_btn.setAccessibleName("Add your first password")
            if self._empty_icon_pulse.state() != QPropertyAnimation.State.Running:
                self._empty_icon_pulse.start()
        else:
            self.empty_widget.hide()
            self._empty_icon_pulse.stop()
            self._empty_icon_opacity.setOpacity(1.0)
            self.scroll_area.show()
        
        total_height = self.total_count * self.row_height
        self.container.setFixedHeight(max(total_height, self.scroll_area.viewport().height()))
        self.scroll_area.verticalScrollBar().setValue(0)
        
        self._refresh_viewport()

    def reveal_visible_rows(self):
        """Play a short, one-shot entrance for the rows currently on screen."""
        rows = [row for row in self.row_pool if not row.isHidden() and row.entry_data]
        for index, row in enumerate(rows):
            effect = getattr(row, "_reveal_effect", None)
            if effect is None:
                effect = QGraphicsOpacityEffect(row)
                row.setGraphicsEffect(effect)
                row._reveal_effect = effect

            animation = QPropertyAnimation(effect, b"opacity", row)
            animation.setDuration(280)
            animation.setStartValue(0.0)
            animation.setEndValue(1.0)
            animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            row._reveal_animation = animation  # keep a Python reference while it runs
            effect.setOpacity(0.0)
            QTimer.singleShot(index * 38, animation.start)

    def highlight_entry(self, entry_id):
        """Briefly accent a newly created entry if it is in the active results."""
        index = next(
            (i for i, item in enumerate(self._metadata) if item.get("id") == entry_id),
            None,
        )
        if index is None:
            return
        self.scroll_area.verticalScrollBar().setValue(index * self.row_height)
        self.top_index = self.scroll_area.verticalScrollBar().value() // self.row_height
        self._refresh_viewport()
        for row in self.row_pool:
            if not row.isHidden() and row.entry_data and row.entry_data.get("id") == entry_id:
                row.highlight_new_entry()
                break

    def _fetch_all_metadata(self):
        has_search = self.search_query and self.search_query.strip()
        
        if self.filter_type == "weak" or has_search:
            # Fetch all rows for the current category and filter type to filter in memory
            rows = fetch_vault_entries_paged(
                self.fake_mode, limit=5000, offset=0,
                search_query=None,
                category=self.category,
                filter_type="all" if self.filter_type == "weak" else self.filter_type,
                sort_by=self.sort_by, fernet=self.fernet
            )
            candidate_ids = [r[0] for r in rows]
            if not candidate_ids:
                self._metadata = []
                self.total_count = 0
                return
            
            from core.utils import mask_login, password_strength_score, get_strength_display, time_ago
            details = fetch_entry_details(candidate_ids, self.fake_mode)
            filtered_metadata = []
            
            search_lower = self.search_query.strip().lower() if has_search else None
            
            for d in details:
                eid, updated_time, blob = d
                try:
                    payload = safe_decrypt_fake(self.fernet, blob) if self.fake_mode else decrypt_entry(self.fernet, blob)
                    pwd = payload.get("password", "")
                    login = payload.get("login", "")
                    service_name = payload.get("service", "")
                    
                    if self.filter_type == "weak":
                        score = password_strength_score(pwd)
                        if score >= 70:
                            continue
                            
                    if has_search:
                        matches_service = search_lower in service_name.lower()
                        matches_login = search_lower in login.lower()
                        if not (matches_service or matches_login):
                            continue
                            
                    filtered_metadata.append({"id": eid, "service": service_name, "favorite": payload.get("favorite", False)})
                    
                    score = password_strength_score(pwd)
                    emoji, text = get_strength_display(score)
                    from core.utils import get_password_age_days
                    age_days = get_password_age_days(updated_time)
                    is_reused = pwd in getattr(self, "reused_passwords", set())
                    self._details_cache[eid] = {
                        "login": mask_login(login),
                        "password": pwd,
                        "service": service_name,
                        "strength_text": f"{emoji} {text} ({score}%)",
                        "strength_color": "#27ae60" if score >= 80 else "#f39c12" if score >= 50 else "#e74c3c",
                        "updated": time_ago(updated_time),
                        "favorite": payload.get("favorite", False),
                        "age_days": age_days,
                        "is_reused": is_reused
                    }
                except Exception:
                    pass
            self._metadata = filtered_metadata
            self.total_count = len(self._metadata)
        else:
            self.total_count = count_vault_entries(self.fake_mode, self.search_query, self.category, self.filter_type, self.fernet)
            rows = fetch_vault_entries_paged(
                self.fake_mode, limit=5000, offset=0,
                search_query=self.search_query,
                category=self.category,
                filter_type=self.filter_type,
                sort_by=self.sort_by, fernet=self.fernet
            )
            self._metadata = [{"id": r[0], "service": r[1], "favorite": False} for r in rows]

    def _refresh_viewport(self):
        width = self.container.width()
        
        for i, row in enumerate(self.row_pool):
            idx = i + self.top_index
            if 0 <= idx < len(self._metadata):
                meta = self._metadata[idx]
                details = self._details_cache.get(meta['id'])
                row.update_metadata(meta, details)
                row.set_selected(meta['id'] == self.selected_id)
                
                row.setGeometry(0, idx * self.row_height, width, self.row_height - 4)
                row.show()
            else:
                row.hide()
        
        self._lazy_timer.start(10)

    def _lazy_fetch_visible(self):
        visible_ids = []
        for i in range(self.visible_count):
            idx = i + self.top_index
            if 0 <= idx < len(self._metadata):
                eid = self._metadata[idx]['id']
                if eid not in self._details_cache: visible_ids.append(eid)
        if not visible_ids: return

        from core.utils import mask_login, password_strength_score, get_strength_display, time_ago
        details = fetch_entry_details(visible_ids, self.fake_mode)
        for d in details:
            eid, updated_time, blob = d
            try:
                payload = safe_decrypt_fake(self.fernet, blob) if self.fake_mode else decrypt_entry(self.fernet, blob)
                pwd = payload.get("password", "")
                score = password_strength_score(pwd)
                emoji, text = get_strength_display(score)
                from core.utils import get_password_age_days
                age_days = get_password_age_days(updated_time)
                is_reused = pwd in getattr(self, "reused_passwords", set())
                info = {
                    "login": mask_login(payload.get("login", "")),
                    "password": pwd,
                    "service": payload.get("service", ""),
                    "strength_text": f"{emoji} {text} ({score}%)",
                    "strength_color": "#27ae60" if score >= 80 else "#f39c12" if score >= 50 else "#e74c3c",
                    "updated": time_ago(updated_time),
                    "favorite": payload.get("favorite", False),
                    "age_days": age_days,
                    "is_reused": is_reused
                }
                self._details_cache[eid] = info
            except Exception: pass
            
        for row in self.row_pool:
            if not row.isHidden() and row.entry_data:
                eid = row.entry_data.get('id')
                if eid in self._details_cache:
                    row.update_details(self._details_cache[eid])
                    row.fav_lbl.setText("⭐" if self._details_cache[eid]['favorite'] else "")

    def _on_scrollbar(self, value):
        new_top = value // self.row_height
        if new_top != self.top_index:
            self.top_index = new_top
            self._refresh_viewport()

    def _handle_row_click(self, entry_id):
        self.selected_id = entry_id
        for row in self.row_pool:
            is_selected = not row.isHidden() and row.entry_data and row.entry_data.get('id') == entry_id
            row.set_selected(is_selected)
            if is_selected:
                row.setFocus(Qt.FocusReason.MouseFocusReason)
        self.rowSelected.emit(entry_id)

    def _move_selection(self, offset):
        if not self._metadata:
            return
        current = next(
            (i for i, item in enumerate(self._metadata) if item.get("id") == self.selected_id),
            -1,
        )
        index = max(0, min(len(self._metadata) - 1, current + offset))
        entry_id = self._metadata[index]["id"]
        self.selected_id = entry_id
        self.scroll_area.verticalScrollBar().setValue(index * self.row_height)
        self.top_index = self.scroll_area.verticalScrollBar().value() // self.row_height
        self._refresh_viewport()
        self._handle_row_click(entry_id)

    def set_sort(self, sort_by):
        """Change sort order and refresh. sort_by: 'recent'|'alpha_asc'|'alpha_desc'"""
        self.sort_by = sort_by
        self.refresh_data(self.search_query, self.category, self.filter_type)

    def remove_entry(self, entry_id):
        self.refresh_data(self.search_query, self.category, self.filter_type)

    def get_selected_id(self): return self.selected_id
    def see(self, entry_id): pass

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Delete:
            if self.checked_ids:
                self.deleteCheckedRequested.emit()
            elif self.selected_id:
                self.deleteRequested.emit(self.selected_id)
        else:
            super().keyPressEvent(event)

