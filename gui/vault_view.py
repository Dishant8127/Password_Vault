import os
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QPushButton, QLineEdit, QComboBox, QFrame, QSizePolicy,
                             QGridLayout)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer, QPropertyAnimation, QEasingCurve
from PyQt6.QtGui import QFont, QIcon, QCursor, QKeySequence, QShortcut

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
        self._entry_reveal_played = False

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
            self, text="＋ Add",
            command=lambda: add_dialog(self.controller),
            bg_color=self.colors['button_bg'],
            hover_color=self.colors['button_hover'],
            fg_color=self.colors.get('button_fg', '#ffffff'),
            width=130, height=38, font_size=10
        )
        self.add_btn.setAccessibleName("Add a password entry")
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
        self.gen_btn.setAccessibleName("Generate a strong password")
        header_layout.addWidget(self.gen_btn)
        header_layout.addSpacing(8)

        self.edit_btn = self._ghost_btn("✏ Edit", lambda: edit_selected(self.controller), width=90)
        header_layout.addWidget(self.edit_btn)
        header_layout.addSpacing(8)

        self.delete_btn = self._danger_outline_btn("🗑 Delete", self._on_delete_action)
        self.delete_btn.setAccessibleName("Delete selected password entries")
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
        filter_layout = QGridLayout()
        filter_layout.setContentsMargins(0, 0, 0, 0)
        filter_layout.setHorizontalSpacing(8)
        filter_layout.setVerticalSpacing(8)
        self.filter_layout = filter_layout

        # Filter chips
        self.fav_btn = self._filter_chip("☆ Favorites", self._toggle_favorites)
        filter_layout.addWidget(self.fav_btn, 0, 0)
        self.fav_btn.setAccessibleName("Show favorite passwords only")

        self.old_btn = self._filter_chip("⏳ Old Passwords", self._toggle_old)
        filter_layout.addWidget(self.old_btn, 0, 1)
        self.old_btn.setAccessibleName("Show old passwords only")

        self.weak_btn = self._filter_chip("⚠️ Weak", self._toggle_weak)
        filter_layout.addWidget(self.weak_btn, 0, 2)
        self.weak_btn.setAccessibleName("Show weak passwords only")

        # Category combo
        self.category_combo = QComboBox()
        self.category_combo.setFixedHeight(36)
        from core.database import get_all_categories
        cats = ["All"] + get_all_categories()
        self.category_combo.addItems(cats)
        self.category_combo.setStyleSheet(self._combo_style())
        self.category_combo.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.category_combo.setAccessibleName("Filter passwords by category")
        self.category_combo.setToolTip("Filter passwords by category")
        self.category_combo.currentTextChanged.connect(self._on_filter_change)
        filter_layout.addWidget(self.category_combo, 0, 3)

        # Sort combo — load saved preference
        self.sort_combo = QComboBox()
        self.sort_combo.setFixedHeight(36)
        self.sort_combo.addItems(["🕐 Recent", "🔤 A → Z", "🔡 Z → A"])
        self.sort_combo.setStyleSheet(self._combo_style())
        self.sort_combo.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.sort_combo.setAccessibleName("Sort passwords")
        self.sort_combo.setToolTip("Choose how passwords are sorted")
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
        filter_layout.addWidget(self.sort_combo, 0, 4)

        # Search bar — max-width constrained
        self.search_frame = QFrame()
        self.search_frame.setFixedHeight(36)
        self.search_frame.setMinimumWidth(0)
        self.search_frame.setStyleSheet(self._search_frame_style(focused=False))
        search_layout = QHBoxLayout(self.search_frame)
        search_layout.setContentsMargins(10, 0, 8, 0)
        search_layout.setSpacing(6)

        search_icon = QLabel("🔍")
        search_icon.setStyleSheet("border: none; background: transparent;")
        search_layout.addWidget(search_icon)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search service or email…")
        self.search_input.setAccessibleName("Search saved passwords by service or email")
        self.search_input.setClearButtonEnabled(False)
        self.search_input.setFont(QFont("Segoe UI", 10))
        self.search_input.setStyleSheet(
            f"background: transparent; color: {self.colors['fg']}; border: none;"
        )
        self.search_input.textChanged.connect(self._on_filter_change)
        self.search_input.textChanged.connect(self._update_clear_button)
        self.search_input.installEventFilter(self)
        search_layout.addWidget(self.search_input, 1)

        self.clear_btn = QPushButton("✕")
        self.clear_btn.setFixedSize(22, 22)
        self.clear_btn.setAccessibleName("Clear password search")
        self.clear_btn.setToolTip("Clear search")
        self.clear_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.clear_btn.setStyleSheet(
            f"color: {self.colors['fg_secondary']}; background: transparent; border: none;"
        )
        self.clear_btn.clicked.connect(lambda: self.search_input.clear())
        self.clear_btn.hide()
        search_layout.addWidget(self.clear_btn)

        self.main_layout.addLayout(filter_layout)
        self._reflow_filter_controls(self.width() < 850)
        self.main_layout.addSpacing(8)
        self.main_layout.addWidget(self.search_frame)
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
        self.vault_list.deleteCheckedRequested.connect(self._on_bulk_delete)
        self.vault_list.checkedItemsChanged.connect(self._on_checked_items_changed)
        self.vault_list.emptyActionRequested.connect(self._on_empty_action)
        self.main_layout.addWidget(self.vault_list, 1)

        self._search_shortcut = QShortcut(QKeySequence("Ctrl+F"), self)
        self._search_shortcut.activated.connect(self.search_input.setFocus)

        # ── Bulk Action Panel ─────────────────────────────────────
        self.bulk_panel = QFrame()
        self.bulk_panel.setMinimumHeight(0)
        self.bulk_panel.setMaximumHeight(0)
        self._bulk_panel_showing = False
        self._bulk_panel_anim = QPropertyAnimation(self.bulk_panel, b"maximumHeight", self)
        self._bulk_panel_anim.setDuration(220)
        self._bulk_panel_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._bulk_panel_anim.finished.connect(self._on_bulk_panel_animation_finished)
        self._bulk_panel_style()
        self.bulk_panel.hide()
        
        bulk_layout = QHBoxLayout(self.bulk_panel)
        bulk_layout.setContentsMargins(18, 0, 18, 0)
        bulk_layout.setSpacing(14)
        
        self.bulk_count_lbl = QLabel("0 Items Selected")
        self.bulk_count_lbl.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        self.bulk_count_lbl.setStyleSheet(
            f"color: {self.colors['fg']}; border: none; background: transparent;"
        )
        bulk_layout.addWidget(self.bulk_count_lbl)
        
        bulk_layout.addStretch()
        
        self.bulk_del_btn = QPushButton("🗑️ Delete Selected")
        self.bulk_del_btn.setFixedSize(140, 34)
        self.bulk_del_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.bulk_del_btn.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        self.bulk_del_btn.setStyleSheet("""
            QPushButton {
                background-color: #ef4444;
                color: #ffffff;
                border: none;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #dc2626;
            }
        """)
        self.bulk_del_btn.clicked.connect(self._on_bulk_delete)
        bulk_layout.addWidget(self.bulk_del_btn)
        
        self.bulk_exp_btn = QPushButton("📥 Export Selected")
        self.bulk_exp_btn.setFixedSize(140, 34)
        self.bulk_exp_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.bulk_exp_btn.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        self.bulk_exp_btn.setStyleSheet("""
            QPushButton {
                background-color: #087f8c;
                color: #ffffff;
                border: none;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #066d78;
            }
            QPushButton:focus { border: 2px solid #102a43; }
        """)
        self.bulk_exp_btn.clicked.connect(self._on_bulk_export)
        bulk_layout.addWidget(self.bulk_exp_btn)
        
        self.main_layout.addWidget(self.bulk_panel)

        # ── Footer status ─────────────────────────────────────────
        self.main_layout.addSpacing(6)
        self.status_lbl = QLabel()
        self.status_lbl.setFont(QFont("Segoe UI", 9))
        self.status_lbl.setAccessibleName("Vault result count")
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
            QPushButton:focus {{ border: 2px solid {self.colors['button_bg']}; }}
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
            QPushButton:focus { border: 2px solid #7f1d1d; }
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
                "QPushButton { background: #00b4d8; color: #06202a; border: none; "
                "padding: 4px 14px; border-radius: 18px; font-weight: bold; }"
                "QPushButton:hover { background: #33c5df; }"
                f"QPushButton:focus {{ border: 2px solid {self.colors['fg']}; }}"
            )
        bg = "#2a2a2a" if self.is_dark else "#f3f4f6"
        fg = "#a0a0a0" if self.is_dark else "#555555"
        bg_h = "#333" if self.is_dark else "#e5e7eb"
        return (
            f"QPushButton {{ background: {bg}; color: {fg}; border: none; "
            f"padding: 4px 14px; border-radius: 18px; }}"
            f"QPushButton:hover {{ background: {bg_h}; }}"
            f"QPushButton:focus {{ border: 2px solid {self.colors['button_bg']}; }}"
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
            QComboBox:focus {{ border: 2px solid {self.colors['button_bg']}; }}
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

    def _reflow_filter_controls(self, compact):
        if not all(hasattr(self, name) for name in (
            "filter_layout", "fav_btn", "old_btn", "weak_btn",
            "category_combo", "sort_combo",
        )):
            return
        if getattr(self, "_filters_compact", None) == compact:
            return
        self._filters_compact = compact
        for control in (self.fav_btn, self.old_btn, self.weak_btn,
                        self.category_combo, self.sort_combo):
            self.filter_layout.removeWidget(control)
        if compact:
            self.filter_layout.addWidget(self.fav_btn, 0, 0)
            self.filter_layout.addWidget(self.old_btn, 0, 1)
            self.filter_layout.addWidget(self.weak_btn, 0, 2)
            self.filter_layout.addWidget(self.category_combo, 1, 0, 1, 2)
            self.filter_layout.addWidget(self.sort_combo, 1, 2, 1, 2)
        else:
            self.filter_layout.addWidget(self.fav_btn, 0, 0)
            self.filter_layout.addWidget(self.old_btn, 0, 1)
            self.filter_layout.addWidget(self.weak_btn, 0, 2)
            self.filter_layout.addWidget(self.category_combo, 0, 3)
            self.filter_layout.addWidget(self.sort_combo, 0, 4)

    def resizeEvent(self, event):
        self._reflow_filter_controls(event.size().width() < 850)
        super().resizeEvent(event)

    def eventFilter(self, obj, event):
        if obj == self.search_input:
            if event.type() == event.Type.FocusIn:
                self.search_frame.setStyleSheet(self._search_frame_style(focused=True))
            elif event.type() == event.Type.FocusOut:
                self.search_frame.setStyleSheet(self._search_frame_style(focused=False))
            elif event.type() == event.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
                if self.search_input.text():
                    self.search_input.clear()
                    return True
        return super().eventFilter(obj, event)

    def _update_clear_button(self, text):
        self.clear_btn.setVisible(bool(text))

    def _on_empty_action(self, has_entries):
        if not has_entries:
            if self.controller:
                add_dialog(self.controller)
            return
        self.search_input.blockSignals(True)
        self.search_input.clear()
        self.search_input.blockSignals(False)
        self._update_clear_button("")
        self.category_combo.blockSignals(True)
        self.category_combo.setCurrentText("All")
        self.category_combo.blockSignals(False)
        self._set_active_filter("")

    # ── Filter toggles ────────────────────────────────────────────

    def _toggle_favorites(self):
        active = self.fav_btn.isChecked()
        if active:
            self.old_btn.setChecked(False)
            self.old_btn.setText("⏳  Old Passwords")
            self.old_btn.setStyleSheet(self._chip_style(False))
            self.weak_btn.setChecked(False)
            self.weak_btn.setText("⚠️ Weak")
            self.weak_btn.setStyleSheet(self._chip_style(False))
        self.fav_btn.setText("⭐  Favorites Only" if active else "☆  Favorites")
        self._on_filter_change()

    def _toggle_old(self):
        active = self.old_btn.isChecked()
        if active:
            self.fav_btn.setChecked(False)
            self.fav_btn.setText("☆  Favorites")
            self.fav_btn.setStyleSheet(self._chip_style(False))
            self.weak_btn.setChecked(False)
            self.weak_btn.setText("⚠️ Weak")
            self.weak_btn.setStyleSheet(self._chip_style(False))
        self.old_btn.setText("⚠  Old Only" if active else "⏳  Old Passwords")
        self._on_filter_change()

    def _toggle_weak(self):
        active = self.weak_btn.isChecked()
        if active:
            self.fav_btn.setChecked(False)
            self.fav_btn.setText("☆  Favorites")
            self.fav_btn.setStyleSheet(self._chip_style(False))
            self.old_btn.setChecked(False)
            self.old_btn.setText("⏳  Old Passwords")
            self.old_btn.setStyleSheet(self._chip_style(False))
        self.weak_btn.setText("⚠️ Weak Only" if active else "⚠️ Weak")
        self._on_filter_change()

    def _set_active_filter(self, filter_name):
        self.fav_btn.setChecked(filter_name == "favorites")
        self.fav_btn.setStyleSheet(self._chip_style(filter_name == "favorites"))
        self.fav_btn.setText("⭐  Favorites Only" if filter_name == "favorites" else "☆  Favorites")

        self.old_btn.setChecked(filter_name == "old")
        self.old_btn.setStyleSheet(self._chip_style(filter_name == "old"))
        self.old_btn.setText("⚠  Old Only" if filter_name == "old" else "⏳  Old Passwords")

        self.weak_btn.setChecked(filter_name == "weak")
        self.weak_btn.setStyleSheet(self._chip_style(filter_name == "weak"))
        self.weak_btn.setText("⚠️ Weak Only" if filter_name == "weak" else "⚠️ Weak")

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
        try:
            from core.database import get_all_categories
            cats = ["All"] + get_all_categories()
            self.category_combo.blockSignals(True)
            current = self.category_combo.currentText()
            self.category_combo.clear()
            self.category_combo.addItems(cats)
            if current in cats:
                self.category_combo.setCurrentText(current)
            else:
                self.category_combo.setCurrentText("All")
            self.category_combo.blockSignals(False)
        except Exception:
            pass
            
        if self.controller:
            refresh_list(self.controller)

    def play_entry_reveal_once(self):
        """Reveal the first visible batch once, after the vault is populated."""
        if self._entry_reveal_played or not self.vault_list.total_count:
            return
        self._entry_reveal_played = True
        QTimer.singleShot(80, self.vault_list.reveal_visible_rows)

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
        if hasattr(self, 'weak_btn'):
            self.weak_btn.setStyleSheet(self._chip_style(self.weak_btn.isChecked()))

        # Re-style action buttons
        self.add_btn.bg_color = self.colors['button_bg']
        self.add_btn.hover_color = self.colors['button_hover']
        self.add_btn.fg_color = self.colors.get('button_fg', '#ffffff')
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
            QPushButton:focus {{ border: 2px solid {self.colors['button_bg']}; }}
        """)

        self.status_lbl.setStyleSheet(
            f"color: {self.colors['fg_secondary']}; background: transparent;"
        )

        if hasattr(self.vault_list, "apply_theme"):
            self.vault_list.apply_theme(theme)
            
        if hasattr(self, 'bulk_panel'):
            self._bulk_panel_style()

    def _bulk_panel_style(self):
        bg = "#1f1f2e" if self.is_dark else "#f3f4f6"
        border = "#00b4d8"
        self.bulk_panel.setStyleSheet(f"""
            QFrame {{
                background-color: {bg};
                border: 2px solid {border};
                border-radius: 10px;
            }}
        """)
        if hasattr(self, "bulk_count_lbl"):
            self.bulk_count_lbl.setStyleSheet(
                f"color: {self.colors['fg']}; border: none; background: transparent;"
            )

    def _on_checked_items_changed(self, checked_ids):
        count = len(checked_ids)
        self.delete_btn.setText(f"Delete ({count})" if count else "🗑 Delete")
        self.delete_btn.setToolTip(
            f"Move {count} checked passwords to the Recycle Bin"
            if count else "Delete the focused password, or all checked passwords"
        )
        self.delete_btn.setAccessibleName(
            f"Delete {count} selected password entries" if count
            else "Delete selected password entries"
        )
        if count > 0:
            self.bulk_count_lbl.setText(f"🗳️  {count} Item{'s' if count > 1 else ''} Selected")
            self._animate_bulk_panel(True)
        else:
            self._animate_bulk_panel(False)

    def _on_delete_action(self):
        """Delete all checked rows from the header action when present."""
        if self.vault_list.checked_ids:
            self._on_bulk_delete()
        else:
            delete_selected(self.controller)

    def _animate_bulk_panel(self, show):
        self._bulk_panel_anim.stop()
        self._bulk_panel_showing = show
        if show:
            if self.bulk_panel.isHidden():
                self.bulk_panel.setMaximumHeight(0)
                self.bulk_panel.show()
            self._bulk_panel_anim.setStartValue(min(self.bulk_panel.maximumHeight(), 54))
            self._bulk_panel_anim.setEndValue(54)
        else:
            if self.bulk_panel.isHidden():
                return
            self._bulk_panel_anim.setStartValue(min(self.bulk_panel.maximumHeight(), 54))
            self._bulk_panel_anim.setEndValue(0)
        self._bulk_panel_anim.start()

    def _on_bulk_panel_animation_finished(self):
        if self._bulk_panel_showing:
            self.bulk_panel.setMaximumHeight(54)
        else:
            self.bulk_panel.hide()
            self.bulk_panel.setMaximumHeight(0)

    def _on_bulk_delete(self):
        checked_ids = list(self.vault_list.checked_ids)
        if not checked_ids:
            return
        
        from gui.modern_dialogs import ask_yesno
        confirm = ask_yesno(
            self.window(),
            "Confirm Bulk Delete",
            f"Are you sure you want to move {len(checked_ids)} selected item{'s' if len(checked_ids) > 1 else ''} to the Recycle Bin?",
            yes_label="Delete All",
            no_label="Cancel",
            accent_type="danger"
        )
        if confirm:
            from core.database import delete_vault_entries_batch
            delete_vault_entries_batch(checked_ids, self.vault_list.fake_mode)
            
            self.vault_list.checked_ids.clear()
            self.vault_list.checkedItemsChanged.emit([])
            
            self.refresh_list()

            # Bulk delete must refresh the backup like single delete does
            if not self.vault_list.fake_mode:
                from gui.vault_actions import run_backup_silent
                run_backup_silent(self.fernet)

            from gui.toast import show_toast
            show_toast(self.window(), f"🗑️ Selected items moved to Recycle Bin", "info")

    def _on_bulk_export(self):
        checked_ids = list(self.vault_list.checked_ids)
        if not checked_ids:
            return

        from PyQt6.QtWidgets import QFileDialog
        import os
        
        out_file, _ = QFileDialog.getSaveFileName(
            self.window(),
            "Export Selected Passwords",
            os.path.expanduser("~/Desktop/Passwords_Export_Selected.vault"),
            "Vault Files (*.vault)"
        )
        if not out_file:
            return

        try:
            from core.backup import export_encrypted_selected_entries
            export_encrypted_selected_entries(
                self.fernet, checked_ids, out_file,
                fake=self.vault_list.fake_mode
            )
            
            self.vault_list.checked_ids.clear()
            self.vault_list.checkedItemsChanged.emit([])
            
            self.refresh_list()
            from gui.toast import show_toast
            show_toast(self.window(), f"📥 Successfully exported {len(checked_ids)} selected items!", "success")
        except Exception as e:
            from gui.toast import show_toast
            show_toast(self.window(), f"❌ Export failed: {str(e)}", "error")
