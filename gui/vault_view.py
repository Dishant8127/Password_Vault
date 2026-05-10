import os
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QPushButton, QLineEdit, QComboBox, QFrame, QSizePolicy)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QIcon, QCursor

from gui.theme import get_theme, get_theme_colors
from gui.components.vault_list import VaultList
from gui.components.buttons import ModernButton
from gui.vault_actions import (
    add_dialog, edit_selected, delete_selected, refresh_list,
    clear_search, view_selected, show_generated
)


class VaultViewScreen(QWidget):
    def __init__(self, parent, fernet, controller=None):
        super().__init__(parent)
        self.fernet = fernet
        self.controller = controller
        self.current_theme = get_theme()
        self.colors = get_theme_colors(self.current_theme)
        self.is_dark = self.current_theme == "dark"

        self._init_ui()

    def _init_ui(self):
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(28, 28, 28, 16)
        self.main_layout.setSpacing(0)

        # ── Header Row ────────────────────────────────────────────
        header_layout = QHBoxLayout()
        header_layout.setSpacing(0)

        self.title_lbl = QLabel("Passwords")
        self.title_lbl.setFont(QFont("Segoe UI", 24, QFont.Weight.Bold))
        self.title_lbl.setStyleSheet(
            f"color: {self.colors['fg']}; border: none; background: transparent;"
        )
        header_layout.addWidget(self.title_lbl)
        header_layout.addStretch()

        # Action buttons — clear hierarchy
        self.add_btn = ModernButton(
            self, text="＋ Add Item",
            command=lambda: add_dialog(self.controller),
            bg_color=self.colors['button_bg'],
            hover_color=self.colors['button_hover'],
            fg_color="#ffffff",
            width=130, height=38, font_size=10
        )
        header_layout.addWidget(self.add_btn)
        header_layout.addSpacing(8)

        self.gen_btn = ModernButton(
            self, text="⚡ Generate",
            command=lambda: show_generated(self.controller),
            bg_color="#7c3aed" if self.is_dark else "#6d28d9",
            hover_color="#6d28d9" if self.is_dark else "#5b21b6",
            fg_color="#ffffff",
            width=120, height=38, font_size=10
        )
        header_layout.addWidget(self.gen_btn)
        header_layout.addSpacing(8)

        self.edit_btn = self._ghost_btn("✏ Edit", lambda: edit_selected(self.controller), width=90)
        header_layout.addWidget(self.edit_btn)
        header_layout.addSpacing(8)

        self.delete_btn = self._danger_outline_btn("🗑 Delete", lambda: delete_selected(self.controller))
        header_layout.addWidget(self.delete_btn)

        self.main_layout.addLayout(header_layout)
        self.main_layout.addSpacing(18)

        # ── Gradient accent divider ───────────────────────────────
        div = QFrame()
        div.setFixedHeight(2)
        div.setStyleSheet("""
            QFrame {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #00b4d8, stop:0.5 #7b4fff, stop:1 transparent);
                border: none;
            }
        """)
        self.main_layout.addWidget(div)
        self.main_layout.addSpacing(16)

        # ── Filters + Search ──────────────────────────────────────
        filter_layout = QHBoxLayout()
        filter_layout.setSpacing(8)

        # Filter chips
        self.fav_btn = self._filter_chip("☆ Favorites", self._toggle_favorites)
        filter_layout.addWidget(self.fav_btn)

        self.old_btn = self._filter_chip("⏳ Old Passwords", self._toggle_old)
        filter_layout.addWidget(self.old_btn)

        filter_layout.addSpacing(12)

        # Category combo
        self.category_combo = QComboBox()
        self.category_combo.setFixedHeight(36)
        self.category_combo.addItems([
            "All", "Personal", "Work", "Finance", "Social Media",
            "Shopping", "Entertainment", "Education", "Other"
        ])
        self.category_combo.setStyleSheet(self._combo_style())
        self.category_combo.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.category_combo.currentTextChanged.connect(self._on_filter_change)
        filter_layout.addWidget(self.category_combo)

        filter_layout.addSpacing(8)

        # Sort combo — load saved preference
        self.sort_combo = QComboBox()
        self.sort_combo.setFixedHeight(36)
        self.sort_combo.addItems(["🕐 Recent", "🔤 A → Z", "🔡 Z → A"])
        self.sort_combo.setStyleSheet(self._combo_style())
        self.sort_combo.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        # Restore saved sort before connecting signal (avoid premature refresh)
        try:
            from core.prefs import get_sort_pref
            _saved = get_sort_pref()
            _idx = {"recent": 0, "alpha_asc": 1, "alpha_desc": 2}.get(_saved, 0)
            self.sort_combo.blockSignals(True)
            self.sort_combo.setCurrentIndex(_idx)
            self.sort_combo.blockSignals(False)
        except Exception:
            pass
        self.sort_combo.currentIndexChanged.connect(self._on_sort_change)
        filter_layout.addWidget(self.sort_combo)

        filter_layout.addSpacing(8)

        # Search bar — max-width constrained
        self.search_frame = QFrame()
        self.search_frame.setFixedHeight(36)
        self.search_frame.setMaximumWidth(340)
        self.search_frame.setMinimumWidth(200)
        self.search_frame.setStyleSheet(self._search_frame_style(focused=False))
        search_layout = QHBoxLayout(self.search_frame)
        search_layout.setContentsMargins(10, 0, 8, 0)
        search_layout.setSpacing(6)

        search_icon = QLabel("🔍")
        search_icon.setStyleSheet("border: none; background: transparent;")
        search_layout.addWidget(search_icon)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search service or email…")
        self.search_input.setFont(QFont("Segoe UI", 10))
        self.search_input.setStyleSheet(
            f"background: transparent; color: {self.colors['fg']}; border: none;"
        )
        self.search_input.textChanged.connect(self._on_filter_change)
        self.search_input.installEventFilter(self)
        search_layout.addWidget(self.search_input, 1)

        self.clear_btn = QPushButton("✕")
        self.clear_btn.setFixedSize(22, 22)
        self.clear_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.clear_btn.setStyleSheet(
            f"color: {self.colors['fg_secondary']}; background: transparent; border: none;"
        )
        self.clear_btn.clicked.connect(lambda: self.search_input.clear())
        search_layout.addWidget(self.clear_btn)

        filter_layout.addWidget(self.search_frame, 1)
        self.main_layout.addLayout(filter_layout)
        self.main_layout.addSpacing(14)

        # ── Vault List — apply saved sort preference before first render ──
        self.vault_list = VaultList(
            self, self.colors,
            fernet=self.fernet,
            fake_mode=getattr(self.controller, 'fake_mode', False)
        )
        # Set initial sort from saved pref so first load is sorted correctly
        try:
            from core.prefs import get_sort_pref
            _sort_map = {"recent": 0, "alpha_asc": 1, "alpha_desc": 2}
            self.vault_list.sort_by = get_sort_pref()
        except Exception:
            pass
        self.vault_list.rowDoubleClicked.connect(lambda eid: view_selected(self.controller))
        self.vault_list.deleteRequested.connect(lambda eid: delete_selected(self.controller))
        self.main_layout.addWidget(self.vault_list, 1)

        # ── Footer status ─────────────────────────────────────────
        self.main_layout.addSpacing(6)
        self.status_lbl = QLabel()
        self.status_lbl.setFont(QFont("Segoe UI", 9))
        self.status_lbl.setStyleSheet(
            f"color: {self.colors['fg_secondary']}; background: transparent;"
        )
        self.main_layout.addWidget(self.status_lbl)

    # ── Style helpers ─────────────────────────────────────────────

    def _ghost_btn(self, text, command, width=100):
        """Secondary ghost button with border."""
        btn = QPushButton(text)
        btn.setFixedSize(width, 38)
        btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        is_dark = self.is_dark
        border = "#555" if is_dark else "#c8c8c8"
        bg_h = "#2a2a2a" if is_dark else "#f0f0f0"
        btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                color: {self.colors['fg']};
                border: 1.5px solid {border};
                border-radius: 8px;
                font-size: 10pt;
            }}
            QPushButton:hover {{
                background-color: {bg_h};
            }}
        """)
        btn.clicked.connect(command)
        return btn

    def _danger_outline_btn(self, text, command, width=110):
        """Red outlined (NOT filled) danger button."""
        btn = QPushButton(text)
        btn.setFixedSize(width, 38)
        btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                color: #ef4444;
                border: 1.5px solid #ef4444;
                border-radius: 8px;
                font-size: 10pt;
            }
            QPushButton:hover {
                background-color: rgba(239, 68, 68, 0.12);
            }
        """)
        btn.clicked.connect(command)
        return btn

    def _filter_chip(self, text, handler):
        """Toggleable filter chip button."""
        btn = QPushButton(text)
        btn.setCheckable(True)
        btn.setFixedHeight(36)
        btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn.setFont(QFont("Segoe UI", 9))
        btn.setStyleSheet(self._chip_style(False))
        btn.clicked.connect(lambda checked: (
            btn.setStyleSheet(self._chip_style(checked)),
            handler()
        ))
        return btn

    def _chip_style(self, active):
        if active:
            return (
                "QPushButton { background: #00b4d8; color: #ffffff; border: none; "
                "padding: 4px 14px; border-radius: 18px; font-weight: bold; }"
                "QPushButton:hover { background: #0096c7; }"
            )
        bg = "#2a2a2a" if self.is_dark else "#f3f4f6"
        fg = "#a0a0a0" if self.is_dark else "#555555"
        bg_h = "#333" if self.is_dark else "#e5e7eb"
        return (
            f"QPushButton {{ background: {bg}; color: {fg}; border: none; "
            f"padding: 4px 14px; border-radius: 18px; }}"
            f"QPushButton:hover {{ background: {bg_h}; }}"
        )

    def _combo_style(self):
        return f"""
            QComboBox {{
                background-color: {self.colors['entry_bg']};
                color: {self.colors['fg']};
                border: 1.5px solid {self.colors['border']};
                padding: 4px 10px;
                border-radius: 8px;
                font-family: 'Segoe UI';
                font-size: 10pt;
            }}
            QComboBox::drop-down {{ border: none; }}
            QComboBox QAbstractItemView {{
                background-color: {self.colors['bg_secondary']};
                color: {self.colors['fg']};
                selection-background-color: {self.colors['button_bg']};
                selection-color: #ffffff;
                outline: none;
                border-radius: 4px;
            }}
        """

    def _search_frame_style(self, focused=False):
        border = "#00b4d8" if focused else self.colors['border']
        width = "2px" if focused else "1.5px"
        return (
            f"QFrame {{ background-color: {self.colors['entry_bg']}; "
            f"border: {width} solid {border}; border-radius: 8px; }}"
        )

    def eventFilter(self, obj, event):
        if obj == self.search_input:
            if event.type() == event.Type.FocusIn:
                self.search_frame.setStyleSheet(self._search_frame_style(focused=True))
            elif event.type() == event.Type.FocusOut:
                self.search_frame.setStyleSheet(self._search_frame_style(focused=False))
        return super().eventFilter(obj, event)

    # ── Filter toggles ────────────────────────────────────────────

    def _toggle_favorites(self):
        active = self.fav_btn.isChecked()
        self.fav_btn.setText("⭐  Favorites Only" if active else "☆  Favorites")
        self._on_filter_change()

    def _toggle_old(self):
        active = self.old_btn.isChecked()
        self.old_btn.setText("⚠  Old Only" if active else "⏳  Old Passwords")
        self._on_filter_change()

    def _on_filter_change(self):
        if self.controller:
            refresh_list(self.controller)

    def _on_sort_change(self, index):
        """Called when the sort combo changes — save + apply."""
        sort_map = {0: "recent", 1: "alpha_asc", 2: "alpha_desc"}
        sort_by = sort_map.get(index, "recent")
        # Persist preference immediately
        try:
            from core.prefs import save_sort_pref
            save_sort_pref(sort_by)
        except Exception:
            pass
        if hasattr(self, 'vault_list'):
            self.vault_list.set_sort(sort_by)

    def refresh_list(self):
        if self.controller:
            refresh_list(self.controller)

    def apply_theme(self, theme):
        self.current_theme = theme
        self.is_dark = theme == "dark"
        self.colors = get_theme_colors(theme)

        self.title_lbl.setStyleSheet(
            f"color: {self.colors['fg']}; border: none; background: transparent;"
        )
        self.search_frame.setStyleSheet(self._search_frame_style(False))
        self.search_input.setStyleSheet(
            f"background: transparent; color: {self.colors['fg']}; border: none;"
        )
        self.category_combo.setStyleSheet(self._combo_style())
        self.sort_combo.setStyleSheet(self._combo_style())

        self.fav_btn.setStyleSheet(self._chip_style(self.fav_btn.isChecked()))
        self.old_btn.setStyleSheet(self._chip_style(self.old_btn.isChecked()))

        # Re-style action buttons
        self.add_btn.bg_color = self.colors['button_bg']
        self.add_btn.hover_color = self.colors['button_hover']
        self.add_btn._update_style()

        self.gen_btn.bg_color = "#7c3aed" if self.is_dark else "#6d28d9"
        self.gen_btn.hover_color = "#6d28d9" if self.is_dark else "#5b21b6"
        self.gen_btn._update_style()

        # Ghost & danger buttons rebuild their style
        border = "#555" if self.is_dark else "#c8c8c8"
        bg_h = "#2a2a2a" if self.is_dark else "#f0f0f0"
        self.edit_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                color: {self.colors['fg']};
                border: 1.5px solid {border};
                border-radius: 8px;
                font-size: 10pt;
            }}
            QPushButton:hover {{ background-color: {bg_h}; }}
        """)

        self.status_lbl.setStyleSheet(
            f"color: {self.colors['fg_secondary']}; background: transparent;"
        )

        if hasattr(self.vault_list, "apply_theme"):
            self.vault_list.apply_theme(theme)
