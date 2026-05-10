import time
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                             QFrame, QScrollArea, QSizePolicy)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer, QSize, QEvent
from PyQt6.QtGui import QFont, QColor, QCursor, QPixmap, QPainter, QBrush, QPen

from gui.theme import get_theme_colors, get_theme
from core.crypto import decrypt_entry
from core.database import fetch_vault_entries_paged, count_vault_entries, fetch_entry_details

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

    def __init__(self, parent=None, entry_data=None, theme_colors=None):
        super().__init__(parent)
        self.entry_data = entry_data
        self.theme_colors = theme_colors
        self.selected = False
        self.hovered = False
        self.is_dark = theme_colors.get('bg') == "#121212"

        self.default_bg = theme_colors['bg_card']
        self.hover_bg = "#1e1e30" if self.is_dark else "#f1f5ff"

        self.setFixedHeight(72)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

        self.main_layout = QHBoxLayout(self)
        self.main_layout.setContentsMargins(12, 8, 12, 8)
        self.main_layout.setSpacing(0)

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
        right_col = QWidget()
        right_col.setStyleSheet("border: none; background: transparent;")
        right_col.setFixedWidth(140)
        right_layout = QVBoxLayout(right_col)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(4)
        right_layout.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.badge_lbl = QLabel("")
        self.badge_lbl.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        self.badge_lbl.setFixedHeight(20)
        self.badge_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.badge_lbl.setStyleSheet(
            "color: #ffffff; padding: 1px 8px; border-radius: 10px; border: none; background: transparent;"
        )
        right_layout.addWidget(self.badge_lbl, alignment=Qt.AlignmentFlag.AlignRight)

        self.time_lbl = QLabel("")
        self.time_lbl.setFont(QFont("Segoe UI", 8))
        self.time_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.time_lbl.setStyleSheet(
            f"color: {self.theme_colors['fg_secondary']}; border: none; background: transparent;"
        )
        right_layout.addWidget(self.time_lbl, alignment=Qt.AlignmentFlag.AlignRight)

        self.main_layout.addWidget(right_col)

        if entry_data:
            self.update_metadata(entry_data)
        self._update_style()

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
        self._update_style()




    def update_metadata(self, data, details=None):
        self.entry_data = data 
        self.selected = False
        self.hovered = False
        self.service_lbl.setText(data.get('service', 'Unknown'))
        self.fav_lbl.setText("⭐" if data.get('favorite') else "")
        self.avatar.service_name = data.get('service', 'Unknown')
        self.avatar.render_avatar()
        self.avatar.config_bg(self.default_bg)
        
        if details:
            self.update_details(details)
        else:
            self.login_lbl.setText(data.get('login', ''))
            self.login_lbl.setStyleSheet(f"color: {self.theme_colors['fg_secondary']}; border: none; background: transparent;")
            self.badge_lbl.setText("")
            self.badge_lbl.setStyleSheet("background: transparent;")
            self.time_lbl.setText("")
            
        self._update_style()

    def update_details(self, details):
        if not details:
            return
        self.entry_data.update(details)
        new_service = details.get('service')
        if new_service and self.service_lbl.text() in ["...", "Unknown", ""]:
            self.service_lbl.setText(new_service)
            self.avatar.service_name = new_service
            self.avatar.render_avatar()

        self.login_lbl.setText(details.get('login', ''))

        score_text = details.get('strength_text', '')
        strength_color = details.get('strength_color', 'transparent')

        # Compact badge: strip emoji, keep label + percentage small
        if score_text:
            # e.g. "✓ Strong (88%)" → show compact
            parts = score_text.split()
            # last token is (xx%)
            pct = parts[-1] if parts else ""
            # middle word is label
            label_parts = [p for p in parts if p not in (parts[0], pct)]
            label = " ".join(label_parts) if label_parts else score_text
            compact = f"{label}  {pct}"
        else:
            compact = score_text

        self.badge_lbl.setText(compact)
        if strength_color != 'transparent':
            self.badge_lbl.setStyleSheet(
                f"color: #ffffff; background-color: {strength_color}; "
                f"padding: 2px 10px; border-radius: 10px; border: none;"
            )
        else:
            self.badge_lbl.setStyleSheet("background: transparent;")

        # Color-coded timestamp
        updated = details.get('updated', '')
        self.time_lbl.setText(updated)
        time_color = self._time_color(updated)
        self.time_lbl.setStyleSheet(
            f"color: {time_color}; border: none; background: transparent;"
        )

    def _time_color(self, time_str):
        """Return green/yellow/red based on age freshness."""
        if not time_str:
            return self.theme_colors.get('fg_secondary', '#888888')
        s = time_str.lower()
        if 'year' in s or ('day' in s and any(str(d) in s for d in range(90, 999))):
            return '#ef4444'   # very old → red
        if 'month' in s or ('day' in s and any(str(d) in s for d in range(30, 90))):
            return '#f59e0b'   # old → amber
        if 'day' in s:
            return '#f59e0b'   # few days → amber
        return '#22c55e'       # fresh → green

    def _update_style(self):
        bg = self.hover_bg if self.hovered or self.selected else self.default_bg
        is_dark = self.theme_colors.get('bg') == "#121212"
        if self.selected:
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
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.hovered = False
        self._update_style()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self.entry_data:
                self.clicked.emit(self.entry_data['id'])
        elif event.button() == Qt.MouseButton.RightButton:
            if self.entry_data:
                self.rightClicked.emit(event.globalPosition().toPoint(), self.entry_data['id'])
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.entry_data:
            self.doubleClicked.emit(self.entry_data['id'])
        super().mouseDoubleClickEvent(event)

    def set_selected(self, is_selected):
        self.selected = is_selected
        self._update_style()


class VaultList(QWidget):
    rowSelected = pyqtSignal(int)
    rowDoubleClicked = pyqtSignal(int)
    rowRightClicked = pyqtSignal(object, int)
    deleteRequested = pyqtSignal(int)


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
        
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.row_pool = []


    def apply_theme(self, theme):
        self.theme_colors = get_theme_colors(theme)
        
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
            row.show()
            self.row_pool.append(row)
            
        while len(self.row_pool) > self.visible_count:
            row = self.row_pool.pop()
            row.deleteLater()

    def refresh_data(self, search_query=None, category="All", filter_type="all"):
        self.search_query = search_query
        self.category = category
        self.filter_type = filter_type
        self._fetch_all_metadata()
        self.top_index = 0
        self._details_cache.clear()
        
        total_height = self.total_count * self.row_height
        self.container.setFixedHeight(max(total_height, self.scroll_area.viewport().height()))
        self.scroll_area.verticalScrollBar().setValue(0)
        
        self._refresh_viewport()

    def _fetch_all_metadata(self):
        self.total_count = count_vault_entries(self.fake_mode, self.search_query, self.category, self.filter_type)
        rows = fetch_vault_entries_paged(
            self.fake_mode, limit=5000, offset=0,
            search_query=self.search_query,
            category=self.category,
            filter_type=self.filter_type,
            sort_by=self.sort_by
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
                score = password_strength_score(payload.get("password", ""))
                emoji, text = get_strength_display(score)
                info = {
                    "login": mask_login(payload.get("login", "")),
                    "password": payload.get("password", ""),
                    "service": payload.get("service", ""),
                    "strength_text": f"{emoji} {text} ({score}%)",
                    "strength_color": "#27ae60" if score >= 80 else "#f39c12" if score >= 50 else "#e74c3c",
                    "updated": time_ago(updated_time),
                    "favorite": payload.get("favorite", False)
                }
                self._details_cache[eid] = info
            except: pass
            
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
            row.set_selected(not row.isHidden() and row.entry_data and row.entry_data.get('id') == entry_id)
        self.rowSelected.emit(entry_id)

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
            if self.selected_id:
                self.deleteRequested.emit(self.selected_id)
        else:
            super().keyPressEvent(event)

