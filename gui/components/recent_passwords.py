"""
RecentPasswordsWidget — Shows recently used/added passwords on the dashboard
with quick-copy and quick-view actions.
"""
import os
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QFrame, QPushButton, QGraphicsDropShadowEffect, QScrollArea)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer, QPropertyAnimation, QEasingCurve, QRectF
from PyQt6.QtGui import QFont, QColor, QCursor, QPixmap, QPainter, QLinearGradient, QPainterPath

from gui.theme import get_theme_colors, get_theme
from core.crypto import decrypt_entry
from core.database import fetch_vault_entries_paged, fetch_entry_details
from core.utils import password_strength_score, mask_login, time_ago

try:
    from core.decoy import safe_decrypt_fake
except ImportError:
    safe_decrypt_fake = None


class RecentEntryCard(QFrame):
    """A mini card showing a recent password entry with quick actions."""
    clicked = pyqtSignal(int)
    copy_clicked = pyqtSignal(int, str)

    def __init__(self, parent=None, theme_colors=None):
        super().__init__(parent)
        self.theme_colors = theme_colors or get_theme_colors()
        self.is_dark = self.theme_colors.get('bg') == "#121212"
        self.entry_data = None
        self.hovered = False
        self.entry_id = None
        self._password = ""

        self.setFixedHeight(72)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._update_style()

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(12)

        # Avatar circle
        self.avatar_lbl = QLabel()
        self.avatar_lbl.setFixedSize(40, 40)
        layout.addWidget(self.avatar_lbl, alignment=Qt.AlignmentFlag.AlignVCenter)

        # Text column
        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        text_col.setContentsMargins(0, 0, 0, 0)

        self.service_lbl = QLabel("...")
        self.service_lbl.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        self.service_lbl.setStyleSheet(
            f"color: {self.theme_colors['fg']}; border: none; background: transparent;"
        )
        text_col.addWidget(self.service_lbl)

        self.login_lbl = QLabel("")
        self.login_lbl.setFont(QFont("Segoe UI", 9))
        self.login_lbl.setStyleSheet(
            f"color: {self.theme_colors['fg_secondary']}; border: none; background: transparent;"
        )
        text_col.addWidget(self.login_lbl)

        layout.addLayout(text_col, 1)

        # Quick actions
        actions_col = QVBoxLayout()
        actions_col.setSpacing(2)
        actions_col.setContentsMargins(0, 0, 0, 0)
        actions_col.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        self.copy_btn = QPushButton("📋 Copy")
        self.copy_btn.setFixedSize(70, 28)
        self.copy_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.copy_btn.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        self.copy_btn.setStyleSheet(self._copy_btn_style())
        self.copy_btn.clicked.connect(self._on_copy)
        actions_col.addWidget(self.copy_btn, alignment=Qt.AlignmentFlag.AlignRight)

        self.time_lbl = QLabel("")
        self.time_lbl.setFont(QFont("Segoe UI", 8))
        self.time_lbl.setStyleSheet(
            f"color: {self.theme_colors['fg_secondary']}; border: none; background: transparent;"
        )
        self.time_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
        actions_col.addWidget(self.time_lbl)

        layout.addLayout(actions_col)

    def _copy_btn_style(self):
        bg = "#1e293b" if self.is_dark else "#f1f5f9"
        border = "#334155" if self.is_dark else "#cbd5e1"
        return f"""
            QPushButton {{
                background-color: {bg};
                color: {self.theme_colors['fg']};
                border: 1px solid {border};
                border-radius: 6px;
                font-size: 8pt;
            }}
            QPushButton:hover {{
                background-color: #00b4d8;
                color: #ffffff;
                border: 1px solid #00b4d8;
            }}
        """

    def _avatar_pixmap(self, letter, color, size=40):
        pixmap = QPixmap(size, size)
        pixmap.fill(QColor(0, 0, 0, 0))
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(color))
        painter.drawEllipse(0, 0, size, size)
        painter.setPen(QColor("white"))
        painter.setFont(QFont("Segoe UI", int(size * 0.45), QFont.Weight.Bold))
        painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, letter)
        painter.end()
        return pixmap

    def set_data(self, entry_id, service, login, updated, password=""):
        self.entry_id = entry_id
        self._password = password
        letter = service[0].upper() if service else "?"
        colors = ["#e74c3c", "#e67e22", "#f1c40f", "#2ecc71", "#1abc9c",
                  "#3498db", "#9b59b6", "#34495e"]
        color = colors[sum(ord(c) for c in service) % len(colors)] if service else "#666"
        self.avatar_lbl.setPixmap(self._avatar_pixmap(letter, color))
        self.service_lbl.setText(service)
        self.login_lbl.setText(mask_login(login) if login else "")
        self.time_lbl.setText(time_ago(updated) if updated else "")

    def _on_copy(self):
        if self._password:
            from core.utils import copy_and_clear
            copy_and_clear(self._password)
            from gui.toast import show_toast
            show_toast(self.window(), "📋 Password copied! Clears in 15s", "success", duration=3000)
            # Flash the button green briefly
            self.copy_btn.setStyleSheet("""
                QPushButton {
                    background-color: #22c55e; color: #ffffff;
                    border: 1px solid #22c55e; border-radius: 6px;
                    font-size: 8pt; font-weight: bold;
                }
            """)
            QTimer.singleShot(600, lambda: self.copy_btn.setStyleSheet(self._copy_btn_style()))

    def _update_style(self):
        bg = "#1e1e30" if self.is_dark else "#ffffff"
        border = "#2a2a3a" if self.is_dark else "#e8e8f0"
        self.setStyleSheet(f"""
            QFrame {{
                background-color: {bg};
                border: 1px solid {border};
                border-radius: 10px;
            }}
            QFrame:hover {{
                border: 1px solid #00b4d8;
            }}
        """)

    def enterEvent(self, event):
        self.hovered = True
        self._update_style()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.hovered = False
        self._update_style()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.entry_id:
            self.clicked.emit(self.entry_id)
        super().mousePressEvent(event)


class RecentPasswordsWidget(QWidget):
    """Container showing recent passwords on the dashboard."""

    def __init__(self, parent=None, fernet=None, fake_mode=False, on_view_all=None, theme_colors=None):
        super().__init__(parent)
        self.fernet = fernet
        self.fake_mode = fake_mode
        self.on_view_all = on_view_all
        self.theme_colors = theme_colors or get_theme_colors()
        self.is_dark = self.theme_colors.get('bg') == "#121212"
        self._entries = []

        self._create_ui()

    def _create_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        # Section header
        header_row = QHBoxLayout()
        header_row.setSpacing(0)

        title = QLabel("🕐 Recent Passwords")
        title.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        title.setStyleSheet(
            f"color: {self.theme_colors['fg']}; border: none; background: transparent;"
        )
        header_row.addWidget(title)
        header_row.addStretch()

        if self.on_view_all:
            view_all_btn = QPushButton("View All →")
            view_all_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            view_all_btn.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
            view_all_btn.setStyleSheet(f"""
                QPushButton {{
                    color: #00b4d8; background: transparent; border: none;
                    font-size: 9pt; font-weight: bold;
                }}
                QPushButton:hover {{ color: #0096c7; }}
            """)
            view_all_btn.clicked.connect(self.on_view_all)
            header_row.addWidget(view_all_btn)

        layout.addLayout(header_row)

        # Cards container (vertical list of max 5)
        self.cards_container = QVBoxLayout()
        self.cards_container.setSpacing(8)
        self.cards_container.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(self.cards_container)

        # Pre-create card slots
        self._cards = []
        for _ in range(5):
            card = RecentEntryCard(theme_colors=self.theme_colors)
            card.hide()
            self.cards_container.addWidget(card)
            self._cards.append(card)

        # Empty state
        self.empty_lbl = QLabel("🔒 Add your first password to get started!")
        self.empty_lbl.setFont(QFont("Segoe UI", 10))
        self.empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_lbl.setStyleSheet(
            f"color: {self.theme_colors['fg_secondary']}; border: none; background: transparent;"
        )
        self.cards_container.addWidget(self.empty_lbl)

    def refresh(self):
        """Fetch and display recent passwords."""
        try:
            rows = fetch_vault_entries_paged(
                self.fake_mode, limit=5, offset=0,
                search_query=None, category="All",
                filter_type="all", sort_by="recent", fernet=self.fernet
            )
            if not rows:
                for card in self._cards:
                    card.hide()
                self.empty_lbl.show()
                return

            self.empty_lbl.hide()
            ids = [r[0] for r in rows]
            details = fetch_entry_details(ids, self.fake_mode)

            detail_map = {}
            for eid, updated, blob in details:
                try:
                    payload = safe_decrypt_fake(self.fernet, blob) if self.fake_mode else decrypt_entry(self.fernet, blob)
                    detail_map[eid] = {
                        "service": payload.get("service", "Unknown"),
                        "login": payload.get("login", ""),
                        "password": payload.get("password", ""),
                        "updated": updated,
                    }
                except Exception:
                    pass

            for i, row in enumerate(rows):
                eid = row[0]
                if i < len(self._cards) and eid in detail_map:
                    d = detail_map[eid]
                    self._cards[i].set_data(eid, d["service"], d["login"], d["updated"], d["password"])
                    self._cards[i].show()
                elif i < len(self._cards):
                    self._cards[i].hide()

            # Hide remaining cards
            for j in range(len(rows), len(self._cards)):
                self._cards[j].hide()

        except Exception:
            for card in self._cards:
                card.hide()
            self.empty_lbl.show()
