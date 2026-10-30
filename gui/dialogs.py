from core.timeutil import utc_now_iso
from datetime import datetime
from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QGroupBox,
                             QPushButton, QLineEdit, QWidget, QApplication, QFrame,
                             QScrollArea, QCheckBox, QComboBox, QTextEdit, QSlider, QSizePolicy, QGridLayout)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer, QEvent, QSize
from PyQt6.QtGui import QFont, QColor, QKeyEvent, QIcon, QClipboard, QCursor

from core.utils import generate_password, password_strength_score, set_app_icon
from core.config import DEFAULT_PWD_LENGTH
from gui.theme import get_theme, get_theme_colors, apply_title_bar_theme
from core.database import get_all_categories, get_custom_categories, save_custom_categories

from gui.toast import show_toast
from gui.modern_dialogs import show_error, ModernInputDialog, ModernDialog, ask_string
from gui.components.buttons import ModernButton, ModernCheckbutton
from gui.components.entries import NativePlaceholderEntry, toggle_password_visibility
from gui.components.scroll_frame import ScrollableFrame
from core.passphrase import generate_passphrase
from core.ai_categorizer import predict_category

try:
    import pyperclip
    PYPERCLIP_AVAILABLE = True
except Exception:
    PYPERCLIP_AVAILABLE = False


class MasterPasswordDialog:
    def __init__(self, parent, title="Master Password", prompt="Enter your master password:", ok_label="Continue", accent_color=None, show_strength=False, confirm_password=False, warning=None):
        self.result = None
        dlg = ModernInputDialog(parent, title, prompt, password=True, ok_label=ok_label, show_strength=show_strength, confirm_password=confirm_password, warning=warning)
        if accent_color:
            dlg.ok_btn.set_colors(accent_color, accent_color)
        dlg.exec()
        self.result = dlg.result


class AddEditDialog(QDialog):
    def __init__(self, parent, payload, fernet):
        super().__init__(parent)
        self.payload = payload
        self.fernet = fernet
        self.result = None
        self._showing = False
        
        self.setWindowTitle("Add Entry" if payload is None else "Edit Entry")
        self.setModal(True)
        
        screen = QApplication.primaryScreen().availableGeometry()
        w = min(620, max(420, int(screen.width() * 0.92)))
        h = min(720, max(460, int(screen.height() * 0.90)))
        self.resize(w, h)
        self.setMinimumSize(min(w, 520), min(h, 460))
        self.setMaximumHeight(max(h, int(screen.height() * 0.95)))

        # A modal dialog should follow its owner when the main vault window is
        # minimized/restored. Otherwise Windows can leave this dialog visible
        # by itself, often at a compact size that clips the form.
        self._owner_window = parent
        if parent is not None:
            parent.installEventFilter(self)
        
        set_app_icon(self)
        
        self.current_theme = get_theme()
        self.theme_colors = get_theme_colors(self.current_theme)
        apply_title_bar_theme(self, self.current_theme == "dark")

        
        self.setStyleSheet(f"""
            QDialog {{ background-color: {self.theme_colors['bg_secondary']}; }}
            QGroupBox {{
                font-family: 'Segoe UI'; font-size: 11pt; font-weight: bold;
                color: {self.theme_colors['fg']};
                border: 1px solid {self.theme_colors['border']};
                margin-top: 2ex;
                padding: 10px;
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                subcontrol-position: top left;
                padding: 0 3px;
                background-color: {self.theme_colors['bg_secondary']};
            }}
        """)
        
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(15, 15, 15, 15)
        self.main_layout.setSpacing(10)
        
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("background: transparent;")
        
        self.scroll_content = QWidget()
        self.scroll_content.setStyleSheet("background: transparent;")
        self.scroll_layout = QVBoxLayout(self.scroll_content)
        self.scroll_layout.setContentsMargins(0, 0, 0, 0)
        self.scroll_layout.setSpacing(10)
        
        self._build_credentials_group()
        self._build_organization_group()
        self._build_generator_group()
        self._build_notes_group()
        
        self.scroll_layout.addStretch(1)
        self.scroll.setWidget(self.scroll_content)
        self.main_layout.addWidget(self.scroll)
        
        self._build_buttonbox()
        self._validate_form()
        
        # Track if user manually changed category to prevent AI from overwriting
        self.user_selected_category = bool(self.payload and self.payload.get("category"))
        
        # Trigger initial AI check if creating new entry
        if not self.payload:
            self._run_ai_categorizer()

    def eventFilter(self, watched, event):
        if watched is self._owner_window and event.type() == QEvent.Type.WindowStateChange:
            minimized = bool(
                self._owner_window.windowState() & Qt.WindowState.WindowMinimized
            )
            if minimized:
                self.hide()
            elif self._owner_window.isVisible():
                self.show()
                self.raise_()
                self.activateWindow()
        return super().eventFilter(watched, event)

    def _create_entry(self, placeholder="", is_password=False):
        entry = QLineEdit()
        entry.setFont(QFont("Segoe UI", 10))
        if is_password:
            entry.setEchoMode(QLineEdit.EchoMode.Password)
        if placeholder:
            entry.setPlaceholderText(placeholder)
        entry.setStyleSheet(f"""
            QLineEdit {{
                background-color: {self.theme_colors['entry_bg']};
                color: {self.theme_colors['entry_fg']};
                border: 1px solid {self.theme_colors['border']};
                padding: 6px 8px;
                border-radius: 6px;
            }}
            QLineEdit:focus {{
                border: 1px solid {self.theme_colors.get('button_bg', '#00BCD4')};
            }}
        """)
        return entry

    def _make_label(self, text):
        """Fixed-width right-aligned label for consistent form alignment."""
        lbl = QLabel(text)
        lbl.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        lbl.setFixedWidth(110)
        lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lbl.setStyleSheet(f"color: {self.theme_colors['fg']}; background: transparent;")
        return lbl

    def _build_credentials_group(self):
        group = QGroupBox("🔐 Credentials")
        layout = QGridLayout(group)
        layout.setColumnStretch(1, 1)
        
        # Service
        self.service_entry = self._create_entry("e.g. Gmail")
        if self.payload and self.payload.get("service"):
            self.service_entry.setText(self.payload.get("service"))
        layout.addWidget(self._make_label("Service *"), 0, 0)
        layout.addWidget(self.service_entry, 0, 1)
        
        # Login
        self.login_entry = self._create_entry("e.g. user@gmail.com")
        if self.payload and self.payload.get("login"):
            self.login_entry.setText(self.payload.get("login"))
        layout.addWidget(self._make_label("Login *"), 1, 0)
        layout.addWidget(self.login_entry, 1, 1)
        
        # URL
        self.url_entry = self._create_entry("e.g. https://example.com")
        if self.payload and self.payload.get("url"):
            self.url_entry.setText(self.payload.get("url"))
        layout.addWidget(self._make_label("URL (Optional)"), 2, 0)
        layout.addWidget(self.url_entry, 2, 1)
        
        # Password
        lbl = QLabel("Password *")
        lbl.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        lbl.setStyleSheet(f"color: {self.theme_colors['fg']};")
        
        # Password Box with internal icons
        pwd_container = QFrame()
        pwd_container.setStyleSheet(f"""
            QFrame {{
                background-color: {self.theme_colors['entry_bg']};
                border: 1px solid {self.theme_colors['border']};
                border-radius: 6px;
            }}
            QFrame:focus-within {{
                border: 1px solid {self.theme_colors.get('button_bg', '#00BCD4')};
            }}
        """)
        pwd_layout = QHBoxLayout(pwd_container)
        pwd_layout.setContentsMargins(8, 0, 4, 0)
        pwd_layout.setSpacing(2)
        
        self.pwd_entry = QLineEdit()
        self.pwd_entry.setEchoMode(QLineEdit.EchoMode.Password)
        self.pwd_entry.setFont(QFont("Segoe UI", 10))
        if self.payload and self.payload.get("password"):
            self.pwd_entry.setText(self.payload.get("password"))
        self.pwd_entry.setStyleSheet(f"background: transparent; border: none; color: {self.theme_colors['entry_fg']}; padding: 6px 0;")
        pwd_layout.addWidget(self.pwd_entry, 1)
        
        # Internal Toggle button
        self.toggle_btn = QPushButton("👁")
        self.toggle_btn.setFont(QFont("Segoe UI", 10))
        self.toggle_btn.setFixedSize(28, 28)
        self.toggle_btn.setStyleSheet(f"background: transparent; border: none; color: {self.theme_colors['button_bg']};")
        self.toggle_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.toggle_btn.clicked.connect(self.toggle_password)
        pwd_layout.addWidget(self.toggle_btn)
        
        # History button (edit mode only)
        if self.payload:
            self._entry_id = None  # Will be resolved in vault_actions
            self.history_btn = QPushButton("📜 History")
            self.history_btn.setFont(QFont("Segoe UI", 9))
            self.history_btn.setFixedSize(90, 28)
            self.history_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            self.history_btn.setStyleSheet(f"""
                QPushButton {{
                    background: transparent;
                    color: {self.theme_colors['fg_secondary']};
                    border: 1px solid {self.theme_colors['border']};
                    border-radius: 5px;
                }}
                QPushButton:hover {{
                    color: {self.theme_colors['button_bg']};
                    border-color: {self.theme_colors['button_bg']};
                }}
            """)
            self.history_btn.clicked.connect(self._show_password_history)
            pwd_layout.addWidget(self.history_btn)

        layout.addWidget(self._make_label("Password *"), 3, 0)
        layout.addWidget(pwd_container, 3, 1)
        
        # Strength bar — hidden when empty
        str_container = QWidget()
        str_layout = QHBoxLayout(str_container)
        str_layout.setContentsMargins(0, 2, 0, 0)
        str_layout.setSpacing(8)
        
        self.str_bar = QFrame()
        self.str_bar.setFixedHeight(6)
        self.str_bar.setStyleSheet(f"background-color: {self.theme_colors['entry_bg']}; border-radius: 3px;")
        str_layout.addWidget(self.str_bar, 1)
        
        self.str_lbl = QLabel("")
        self.str_lbl.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        self.str_lbl.setFixedWidth(100)
        str_layout.addWidget(self.str_lbl)
        
        self.str_container = str_container
        self.str_container.setVisible(False)
        layout.addWidget(str_container, 4, 1)
        
        self.service_entry.textChanged.connect(self._validate_form)
        self.login_entry.textChanged.connect(self._validate_form)
        self.pwd_entry.textChanged.connect(self._validate_form)
        self.pwd_entry.textChanged.connect(self.update_strength)
        
        self.update_strength()
        self.scroll_layout.addWidget(group)

    def _build_organization_group(self):
        group = QGroupBox("🏷️ Organization")
        layout = QGridLayout(group)
        layout.setColumnStretch(1, 1)
        
        lbl = QLabel("Category")
        lbl.setFont(QFont("Segoe UI", 9))
        lbl.setFixedWidth(110)
        lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lbl.setStyleSheet(f"color: {self.theme_colors['fg_secondary']}; background: transparent;")
        
        self.category_combo = QComboBox()
        categories = get_all_categories()
        self.category_combo.addItems(categories)
        self.category_combo.setStyleSheet(f"""
            QComboBox {{
                background-color: {self.theme_colors['entry_bg']};
                color: {self.theme_colors['entry_fg']};
                border: 1px solid {self.theme_colors['border']};
                padding: 4px;
            }}
            QComboBox QAbstractItemView {{
                background-color: {self.theme_colors['entry_bg']};
                color: {self.theme_colors['entry_fg']};
                selection-background-color: {self.theme_colors['button_bg']};
                selection-color: #ffffff;
                outline: none;
            }}
        """)
        if self.payload and self.payload.get("category"):
            idx = self.category_combo.findText(self.payload.get("category"))
            if idx >= 0:
                self.category_combo.setCurrentIndex(idx)
            else:
                self.category_combo.addItem(self.payload.get("category"))
                self.category_combo.setCurrentText(self.payload.get("category"))
        else:
            self.category_combo.setCurrentText("Personal")
            
        layout.addWidget(lbl, 0, 0, Qt.AlignmentFlag.AlignRight)
        
        combo_layout = QHBoxLayout()
        combo_layout.setContentsMargins(0, 0, 0, 0)
        combo_layout.addWidget(self.category_combo)
        
        self.ai_badge = QLabel("✨ AI Suggested")
        self.ai_badge.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        self.ai_badge.setStyleSheet("""
            background-color: rgba(0, 188, 212, 0.15);
            color: #00BCD4;
            border: 1px solid #00BCD4;
            border-radius: 4px;
            padding: 2px 6px;
        """)
        self.ai_badge.setVisible(False)
        combo_layout.addWidget(self.ai_badge)

        # Inline "＋" button placed inside combo row (avoids grid column conflict)
        add_cat_btn = QPushButton("＋")
        add_cat_btn.setFixedSize(26, 26)
        add_cat_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        add_cat_btn.setToolTip("Add custom category")
        add_cat_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                border: 1px solid {self.theme_colors['border']};
                color: {self.theme_colors['button_bg']};
                border-radius: 5px;
                font-size: 13pt;
                padding-bottom: 2px;
            }}
            QPushButton:hover {{ background: rgba(0,188,212,0.12); }}
        """)
        add_cat_btn.clicked.connect(self._add_custom_category)
        combo_layout.addWidget(add_cat_btn)
        combo_layout.addStretch()
        
        layout.addLayout(combo_layout, 0, 1)

        # Hook up events for AI categorizer
        self.category_combo.activated.connect(self._on_category_manual_change)
        self.service_entry.textChanged.connect(self._run_ai_categorizer)
        self.url_entry.textChanged.connect(self._run_ai_categorizer)

        self.favorite = self.payload.get("favorite", False) if self.payload else False
        self.fav_btn = QPushButton("☆ Mark as Favorite" if not self.favorite else "⭐ Favorite")
        self.fav_btn.setFont(QFont("Segoe UI", 9))
        self.fav_btn.setFixedWidth(140)
        self.fav_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.fav_btn.clicked.connect(self._toggle_favorite)
        self._update_fav_btn_style()
        layout.addWidget(self.fav_btn, 0, 2)

        self.tags_entry = QLineEdit()
        self.tags_entry.setVisible(False)

        self.scroll_layout.addWidget(group)

    def _build_generator_group(self):
        group = QGroupBox("⚙️ Password Generator")
        layout = QVBoxLayout(group)
        
        opts_layout = QHBoxLayout()
        lbl = QLabel("Length:")
        lbl.setStyleSheet(f"color: {self.theme_colors['fg']};")
        opts_layout.addWidget(lbl)
        
        self.len_slider = QSlider(Qt.Orientation.Horizontal)
        self.len_slider.setRange(8, 64)
        self.len_slider.setValue(DEFAULT_PWD_LENGTH)
        self.len_slider.setFixedWidth(120)
        opts_layout.addWidget(self.len_slider)
        
        self.len_lbl = QLabel(str(DEFAULT_PWD_LENGTH))
        self.len_lbl.setStyleSheet(f"color: {self.theme_colors['fg']};")
        opts_layout.addWidget(self.len_lbl)
        self.len_slider.valueChanged.connect(lambda v: [self.len_lbl.setText(str(v)), self._generate_and_set_password()])
        
        self.use_upper = ModernCheckbutton(text="ABC", fg_color=self.theme_colors['fg'], select_color=self.theme_colors.get('button_bg', '#00BCD4'))
        self.use_upper.setChecked(True)
        opts_layout.addWidget(self.use_upper)
        
        self.use_digits = ModernCheckbutton(text="123", fg_color=self.theme_colors['fg'], select_color=self.theme_colors.get('button_bg', '#00BCD4'))
        self.use_digits.setChecked(True)
        opts_layout.addWidget(self.use_digits)
        
        self.use_symbols = ModernCheckbutton(text="#$%", fg_color=self.theme_colors['fg'], select_color=self.theme_colors.get('button_bg', '#00BCD4'))
        self.use_symbols.setChecked(True)
        opts_layout.addWidget(self.use_symbols)
        
        self.use_upper.stateChanged.connect(lambda _: self._generate_and_set_password())
        self.use_digits.stateChanged.connect(lambda _: self._generate_and_set_password())
        self.use_symbols.stateChanged.connect(lambda _: self._generate_and_set_password())
        
        mode_layout = QHBoxLayout()
        mode_lbl = QLabel("Mode:")
        mode_lbl.setStyleSheet(f"color: {self.theme_colors['fg_secondary']};")
        mode_layout.addWidget(mode_lbl)
        
        self.gen_mode = QComboBox()
        self.gen_mode.addItems(["Characters", "Passphrase"])
        self.gen_mode.setStyleSheet(f"""
            QComboBox {{
                background-color: {self.theme_colors['entry_bg']};
                color: {self.theme_colors['fg']};
                border: 1px solid {self.theme_colors['border']};
                border-radius: 4px;
                padding: 2px 8px;
                min-width: 100px;
            }}
            QComboBox::drop-down {{
                border: none;
                width: 20px;
            }}
            QComboBox QAbstractItemView {{
                background-color: {self.theme_colors['entry_bg']};
                color: {self.theme_colors['fg']};
                border: 1px solid {self.theme_colors['border']};
                selection-background-color: {self.theme_colors['button_bg']};
                selection-color: #ffffff;
                outline: none;
            }}
        """)
        self.gen_mode.currentIndexChanged.connect(self._on_gen_mode_changed)
        mode_layout.addWidget(self.gen_mode)
        mode_layout.addStretch()
        
        opts_layout.addLayout(mode_layout)

        
        opts_layout.addStretch()
        layout.addLayout(opts_layout)
        
        action_layout = QHBoxLayout()
        gen_btn = QPushButton("⚡ Generate")
        gen_btn.setFixedSize(110, 36)
        gen_btn.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        gen_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        gen_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                color: #00BCD4;
                border: 1.5px solid #00BCD4;
                border-radius: 8px;
            }
            QPushButton:hover {
                background: rgba(0,188,212,0.10);
            }
        """)
        gen_btn.clicked.connect(self._generate_and_set_password)
        action_layout.addWidget(gen_btn)
        
        self.gen_pwd_entry = QLineEdit()
        self.gen_pwd_entry.setReadOnly(True)
        self.gen_pwd_entry.setFont(QFont("Courier New", 10))
        self.gen_pwd_entry.setStyleSheet(f"""
            QLineEdit {{
                background-color: {'#1a1a2a' if self.current_theme == 'dark' else '#f0fffe'};
                color: #00BCD4;
                border: 1.5px solid #00BCD4;
                border-radius: 6px;
                padding: 4px 8px;
                letter-spacing: 1px;
            }}
        """)
        action_layout.addWidget(self.gen_pwd_entry, 1)
        
        use_btn = ModernButton(self, text="✅ Use", command=self._use_generated_password,
                               bg_color=self.theme_colors['button_bg'], hover_color=self.theme_colors['button_hover'],
                               width=80, height=36)
        action_layout.addWidget(use_btn)
        
        self.auto_copy = ModernCheckbutton(text="Auto-copy", fg_color=self.theme_colors['fg'], select_color=self.theme_colors.get('button_bg', '#00BCD4'))
        self.auto_copy.setChecked(True)
        action_layout.addWidget(self.auto_copy)

        
        layout.addLayout(action_layout)
        
        self.gen_str_bar = QFrame()
        self.gen_str_bar.setFixedHeight(4)
        self.gen_str_bar.setStyleSheet(f"background-color: {self.theme_colors['entry_bg']};")
        layout.addWidget(self.gen_str_bar)
        
        self.scroll_layout.addWidget(group)

    def _build_notes_group(self):
        # Header row with title + encryption badge
        header_row = QHBoxLayout()
        notes_title = QLabel("📝 Notes")
        notes_title.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        notes_title.setStyleSheet(f"color: {self.theme_colors['fg']}; background: transparent;")
        header_row.addWidget(notes_title)
        enc_badge = QLabel("🔒 Encrypted")
        enc_badge.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        enc_badge.setStyleSheet("""
            background: rgba(0,188,212,0.12); color: #00BCD4;
            border: 1px solid #00BCD4; border-radius: 4px; padding: 1px 6px;
        """)
        enc_badge.setToolTip("Notes are AES-256 encrypted with your master password")
        header_row.addWidget(enc_badge)
        header_row.addStretch()

        container = QWidget()
        container.setStyleSheet("background: transparent;")
        c_layout = QVBoxLayout(container)
        c_layout.setContentsMargins(0, 0, 0, 0)
        c_layout.setSpacing(4)
        c_layout.addLayout(header_row)

        self.notes_txt = QTextEdit()
        self.notes_txt.setFont(QFont("Segoe UI", 10))
        self.notes_txt.setStyleSheet(f"""
            QTextEdit {{
                background-color: {self.theme_colors['entry_bg']};
                color: {self.theme_colors['entry_fg']};
                border: 1px solid {self.theme_colors['border']};
                padding: 4px;
            }}
        """)
        self.notes_txt.setFixedHeight(80)
        if self.payload and self.payload.get("notes"):
            self.notes_txt.setPlainText(self.payload.get("notes"))
        c_layout.addWidget(self.notes_txt)
        self.scroll_layout.addWidget(container)

    def _build_buttonbox(self):
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        cancel_bg = "#333333" if self.theme_colors.get('bg') == "#121212" else "#e2e6ea"
        cancel_hover = "#4d4d4d" if self.theme_colors.get('bg') == "#121212" else "#dae0e5"
        cancel_fg = "white" if self.theme_colors.get('bg') == "#121212" else "#2c3e50"
        cancel_btn = ModernButton(self, text="Cancel", command=self.reject,
                                  bg_color=cancel_bg, hover_color=cancel_hover, fg_color=cancel_fg,
                                  width=120, height=45)
                                  
        self.save_btn = ModernButton(self, text="💾 Save Entry", command=self.accept,
                                     bg_color=self.theme_colors['button_bg'], hover_color=self.theme_colors['button_hover'],
                                     width=200, height=45)
                                     
        btn_layout.addWidget(cancel_btn)
        btn_layout.addWidget(self.save_btn)
        self.main_layout.addLayout(btn_layout)

    def _validate_form(self):
        s = self.service_entry.text().strip()
        l = self.login_entry.text().strip()
        p = self.pwd_entry.text().strip()
        
        is_valid = bool(s and l and p)
        self.save_btn.setEnabled(is_valid)

    def _on_category_manual_change(self):
        self.user_selected_category = True
        self.ai_badge.setVisible(False)

    def _run_ai_categorizer(self):
        if getattr(self, "user_selected_category", False):
            return
            
        svc = self.service_entry.text().strip()
        url = self.url_entry.text().strip()
        
        predicted = predict_category(svc, url)
        if predicted and self.category_combo.currentText() != predicted:
            # Prevent the change from triggering the manual change flag
            self.category_combo.blockSignals(True)
            self.category_combo.setCurrentText(predicted)
            self.category_combo.blockSignals(False)
            self.ai_badge.setVisible(True)
        elif not predicted and self.ai_badge.isVisible():
            self.category_combo.blockSignals(True)
            self.category_combo.setCurrentText("Personal")
            self.category_combo.blockSignals(False)
            self.ai_badge.setVisible(False)

    def _add_custom_category(self):
        """Let user add a custom category inline and select it immediately."""
        name = ask_string(self, "New Category", "Enter a name for your custom category:")
        if not name:
            return
        name = name.strip()
        if not name:
            return
        # Add to DB
        existing = get_custom_categories()
        if name not in existing:
            existing.append(name)
            save_custom_categories(existing)
        # Add to combo if not already there
        if self.category_combo.findText(name) < 0:
            self.category_combo.addItem(name)
        self.category_combo.setCurrentText(name)
        self.user_selected_category = True

    def _show_password_history(self):
        """Open the password history dialog for this entry."""
        # entry_id is set externally by vault_actions before opening dialog,
        # OR we look it up by reading payload's created_at as a fallback.
        entry_id = getattr(self, '_entry_id', None)
        if not entry_id:
            from gui.toast import show_toast
            show_toast(self, "Save the entry first to view history", "info", duration=2000)
            return
        dlg = PasswordHistoryDialog(self, self.fernet, entry_id, self.theme_colors)
        dlg.exec()

    def toggle_password(self):
        self._showing = toggle_password_visibility(
            self.pwd_entry, self.toggle_btn, self._showing
        )
        self.toggle_btn.setStyleSheet(
            f"background: transparent; border: none; color: "
            f"{self.theme_colors['fg_secondary'] if self._showing else self.theme_colors['button_bg']};"
        )


    def _on_gen_mode_changed(self):
        is_passphrase = self.gen_mode.currentText() == "Passphrase"
        if is_passphrase:
            self.len_lbl.setText("Words:")
            self.len_slider.setRange(3, 8)
            self.len_slider.setValue(4)
            self.use_upper.hide()
            self.use_digits.hide()
            self.use_symbols.hide()
        else:
            self.len_lbl.setText("Length:")
            self.len_slider.setRange(8, 32)
            self.len_slider.setValue(16)
            self.use_upper.show()
            self.use_digits.show()
            self.use_symbols.show()
        self._generate_and_set_password()

    def _generate_and_set_password(self):
        if self.gen_mode.currentText() == "Passphrase":
            pwd = generate_passphrase(word_count=self.len_slider.value())
        else:
            pwd = generate_password(
                self.len_slider.value(),
                use_upper=self.use_upper.isChecked(),
                use_digits=self.use_digits.isChecked(),
                use_symbols=self.use_symbols.isChecked()
            )
        self.gen_pwd_entry.setText(pwd)
        self._update_strength_for_password(pwd, is_gen=True)

    def _use_generated_password(self):
        gen_pwd = self.gen_pwd_entry.text()
        if gen_pwd:
            self.pwd_entry.setText(gen_pwd)
            self.pwd_entry.setFocus()
            if PYPERCLIP_AVAILABLE and self.auto_copy.isChecked():
                from gui.toast import copy_with_feedback
                copy_with_feedback(self, gen_pwd)
            else:
                show_toast(self, "✅ Password set", "success", duration=2000)

    def update_strength(self):
        pwd = self.pwd_entry.text()
        # Show/hide strength bar based on content
        self.str_container.setVisible(bool(pwd))
        if pwd:
            self._update_strength_for_password(pwd)

    def _update_strength_for_password(self, pwd, is_gen=False):
        score = password_strength_score(pwd)
        
        if score >= 90:
            text, color = "Very Strong", "#22c55e"
        elif score >= 70:
            text, color = "Strong", "#16a34a"
        elif score >= 50:
            text, color = "Good", "#f59e0b"
        elif score >= 30:
            text, color = "Fair", "#f97316"
        else:
            text, color = "Weak", "#ef4444"
            
        if is_gen:
            self.gen_str_bar.setStyleSheet(f"background-color: {color}; border-radius: 2px;")
        else:
            self.str_lbl.setText(text)
            self.str_lbl.setStyleSheet(f"color: {color}; background: transparent; font-weight: bold;")
            self.str_bar.setStyleSheet(f"background-color: {color}; border-radius: 3px;")
            
    def _toggle_favorite(self):
        self.favorite = not self.favorite
        self._update_fav_btn_style()

    def _update_fav_btn_style(self):
        if self.favorite:
            self.fav_btn.setText("⭐ Favorite")
            self.fav_btn.setStyleSheet(f"""
                QPushButton {{
                    color: #f1c40f; 
                    background: transparent; 
                    border: none;
                    text-align: left;
                    padding-left: 10px;
                }}
            """)
        else:
            self.fav_btn.setText("☆ Mark as Favorite")
            self.fav_btn.setStyleSheet(f"""
                QPushButton {{
                    color: {self.theme_colors['fg']}; 
                    background: transparent; 
                    border: none;
                    text-align: left;
                    padding-left: 10px;
                }}
            """)

    def accept(self):
        svc = self.service_entry.text().strip()
        if not svc:
            show_error(self, "Required field", "Service name is required.")
            return
            
        tags_str = self.tags_entry.text().strip()
        tags = [t.strip() for t in tags_str.split(",") if t.strip()] if tags_str else []
        
        self.result = {
            "service": svc,
            "login": self.login_entry.text().strip(),
            "password": self.pwd_entry.text().strip(),
            "url": self.url_entry.text().strip(),
            "category": self.category_combo.currentText(),
            "tags": tags,
            "notes": self.notes_txt.toPlainText().strip(),
            "favorite": self.favorite,
            "created_at": self.payload.get("created_at") if self.payload and self.payload.get("created_at") else utc_now_iso(),
            "updated_at": utc_now_iso(),
        }
        if self.payload and self.payload.get("label"):
            self.result["label"] = self.payload.get("label")
            
        super().accept()


class DecoySettingsDialog:
    def __init__(self, parent, auth_aux):
        self.auth_aux = auth_aux[:]
        self.result = None
        
        self.dialog = ModernDialog(parent, "Decoy Password Settings", width=720, height=580)
        
        title_lbl = QLabel("Decoy Passwords (Fake Vault Access)")
        title_lbl.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        title_lbl.setStyleSheet(f"color: {self.dialog.theme_colors['fg']}; background: transparent;")
        self.dialog.container_layout.addWidget(title_lbl)
        
        warn_lbl1 = QLabel("⚠️ Do NOT use your real master password here.")
        warn_lbl1.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        warn_lbl1.setStyleSheet("color: #e74c3c; background: transparent;")
        self.dialog.container_layout.addWidget(warn_lbl1)
        
        warn_lbl2 = QLabel("These passwords grant access to a fake vault only.")
        warn_lbl2.setFont(QFont("Segoe UI", 9))
        is_dark = self.dialog.theme_colors.get('bg') == "#121212"
        secondary_color = self.dialog.theme_colors['fg_secondary']
        if not is_dark: secondary_color = "#555555" # Slightly darker for light mode readability
        
        warn_lbl2.setStyleSheet(f"color: {secondary_color}; background: transparent;")
        self.dialog.container_layout.addWidget(warn_lbl2)
        
        trust_points = [
            "✔ Unlimited login attempts allowed",
            "✔ Decoy vault contains non-sensitive dummy data",
            "✔ Real vault remains encrypted and hidden"
        ]
        for point in trust_points:
            lbl = QLabel(point)
            lbl.setFont(QFont("Segoe UI", 9))
            lbl.setStyleSheet(f"color: {secondary_color}; background: transparent;")
            self.dialog.container_layout.addWidget(lbl)
            
        action_layout = QHBoxLayout()
        add_btn = ModernButton(self.dialog, text="＋  Add Decoy Password", command=self.add_pw,
                               bg_color=self.dialog.theme_colors['button_bg'], hover_color=self.dialog.theme_colors['button_hover'],
                               width=300, height=40)
        add_btn.setAutoDefault(False)
        action_layout.addWidget(add_btn)
        action_layout.addStretch()
        
        self.show_passwords = ModernCheckbutton(self.dialog, text="Reveal Passwords")
        self.show_passwords.stateChanged.connect(self._refresh_list)
        action_layout.addWidget(self.show_passwords)
        self.dialog.container_layout.addLayout(action_layout)
        
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet(f"background-color: {self.dialog.theme_colors['bg_card']}; border: 1px solid {self.dialog.theme_colors['border']}; border-radius: 8px;")
        self.scroll.setMinimumHeight(60)
        self.scroll.setMaximumHeight(250) # Cap at 250px
        self.scroll_content = QWidget()
        self.scroll_content.setStyleSheet("background: transparent;")
        self.scroll_layout = QVBoxLayout(self.scroll_content)
        self.scroll_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroll_layout.setSpacing(8)
        self.scroll.setWidget(self.scroll_content)
        self.dialog.container_layout.addWidget(self.scroll) # Remove stretch to keep it compact
        
        ack_layout = QHBoxLayout()
        ack_layout.addStretch()
        self.var_understand = ModernCheckbutton(self.dialog, text="I understand these passwords do not unlock my real vault.")
        self.var_understand.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        self.var_understand.stateChanged.connect(self.toggle_save_btn)
        self.var_understand.returnPressed.connect(self._save)
        ack_layout.addWidget(self.var_understand)
        self.dialog.container_layout.addLayout(ack_layout)
        
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        cancel_bg = "#333333" if self.dialog.theme_colors.get('bg') == "#121212" else "#e2e6ea"
        cancel_hover = "#4d4d4d" if self.dialog.theme_colors.get('bg') == "#121212" else "#dae0e5"
        cancel_fg = "white" if self.dialog.theme_colors.get('bg') == "#121212" else "#2c3e50"
        self.cancel_btn = ModernButton(self.dialog, text="Cancel", command=self._cancel,
                                       bg_color=cancel_bg, hover_color=cancel_hover, fg_color=cancel_fg,
                                       width=120, height=45)
        self.cancel_btn.setAutoDefault(False)
                                       
        self.save_btn = ModernButton(self.dialog, text="Save Decoy Passwords", command=self._save,
                                     width=240, height=45)
        self.save_btn.setEnabled(False)
        # Apply disabled theme style
        is_dark = self.dialog.theme_colors.get('bg') == "#121212"
        disabled_bg = "#333333" if is_dark else "#e2e6ea"
        disabled_fg = "#888888" if is_dark else "#adb5bd"
        self.save_btn.set_colors(disabled_bg, disabled_bg)
        self.save_btn.config_fg(disabled_fg)
        
        btn_layout.addWidget(self.cancel_btn)
        btn_layout.addWidget(self.save_btn)
        self.dialog.container_layout.addLayout(btn_layout)
        
        self._refresh_list()
        self.dialog.exec()
        
    def _refresh_list(self):
        while self.scroll_layout.count():
            item = self.scroll_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
                
        reveal = self.show_passwords.isChecked()
        is_dark = self.dialog.theme_colors.get('bg') == "#121212"
        card_bg = "#2a2a2a" if is_dark else "#f4f5f7"
        card_border = "#444444" if is_dark else "#d0d3d8"
        
        for idx, pw in enumerate(self.auth_aux):
            card = QFrame()
            card.setStyleSheet(f"background-color: {card_bg}; border: 1px solid {card_border}; border-radius: 4px;")
            card_layout = QHBoxLayout(card)
            
            icon = QLabel("🔑")
            icon.setStyleSheet(f"color: {self.dialog.theme_colors['button_bg']}; border: none; font-size: 14pt;")
            card_layout.addWidget(icon)
            
            # Label for row
            label_lbl = QLabel(f"Decoy Password #{idx+1}")
            label_lbl.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
            label_lbl.setStyleSheet(f"color: {self.dialog.theme_colors['fg_secondary']}; border: none;")
            card_layout.addWidget(label_lbl)
            
            card_layout.addSpacing(10)

            mask_text = pw if reveal else ("●" * min(len(pw), 8) if len(pw) <= 8 else "●" * 8 + f"  (+{len(pw)-8})")
            pw_lbl = QLabel(mask_text)
            pw_lbl.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
            pw_lbl.setStyleSheet(f"color: {self.dialog.theme_colors['fg']}; border: none;")
            card_layout.addWidget(pw_lbl, 1)
            
            del_btn = QPushButton("🗑")
            del_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            del_btn.setStyleSheet(f"color: #e74c3c; background: transparent; border: none; font-size: 14pt;")
            del_btn.clicked.connect(lambda checked, i=idx: self.remove_pw(i))
            card_layout.addWidget(del_btn)
            
            self.scroll_layout.addWidget(card)

        # Dynamically resize the scroll area based on item count
        item_height = 52  # approx height per card row (px)
        spacing = 8       # scroll_layout spacing
        n = len(self.auth_aux)
        if n == 0:
            dynamic_h = 60
        else:
            dynamic_h = min(250, max(60, n * (item_height + spacing) + 16))
        self.scroll.setMinimumHeight(dynamic_h)
        self.scroll.setMaximumHeight(dynamic_h)

    def add_pw(self):
        pw = ask_string(
            self.dialog,
            "Add Decoy Password",
            "Enter new decoy password:",
            password=True,
            ok_label="Add Password"
        )
        if not pw: return
        if pw in self.auth_aux:
            show_toast(self.dialog, "❌ Duplicate password", "error")
            return
        self.auth_aux.append(pw)
        self._refresh_list()

    def remove_pw(self, idx):
        self.auth_aux.pop(idx)
        self._refresh_list()

    def toggle_save_btn(self):
        is_dark = self.dialog.theme_colors.get('bg') == "#121212"
        if self.var_understand.isChecked():
            self.save_btn.setEnabled(True)
            self.save_btn.set_colors(self.dialog.theme_colors['button_bg'], self.dialog.theme_colors['button_hover'])
            self.save_btn.config_fg("white")
        else:
            self.save_btn.setEnabled(False)
            disabled_bg = "#333333" if is_dark else "#e2e6ea"
            disabled_fg = "#888888" if is_dark else "#adb5bd"
            self.save_btn.set_colors(disabled_bg, disabled_bg)
            self.save_btn.config_fg(disabled_fg)

    def _save(self):
        if not self.var_understand.isChecked():
            show_toast(self.dialog, "⚠️ Please tick the checkbox first before saving", "warning")
            return
        self.result = self.auth_aux
        self.dialog.accept()
        
    def _cancel(self):
        self.result = None
        self.dialog.reject()


# ─────────────────────────────────────────────────────────────────────────────
class PasswordHistoryDialog(QDialog):
    """Premium history viewer — shows last 5 passwords for an entry."""

    def __init__(self, parent, fernet, entry_id: int, theme_colors: dict):
        super().__init__(parent)
        self.setWindowTitle("Password History")
        self.setModal(True)
        self.resize(500, 400)
        self.setMinimumWidth(420)

        tc = theme_colors
        is_dark = tc.get('bg') == "#121212"
        self.setStyleSheet(f"QDialog {{ background-color: {tc['bg_secondary']}; }}")
        from gui.theme import apply_title_bar_theme
        apply_title_bar_theme(self, is_dark)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)

        # Title
        title = QLabel("📜  Password History")
        title.setFont(QFont("Segoe UI", 15, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {tc['fg']}; background: transparent;")
        layout.addWidget(title)

        sub = QLabel("Last 5 passwords — click 🔑 to copy")
        sub.setFont(QFont("Segoe UI", 9))
        sub.setStyleSheet(f"color: {tc['fg_secondary']}; background: transparent;")
        layout.addWidget(sub)

        # Divider
        div = QFrame()
        div.setFixedHeight(2)
        div.setStyleSheet("""
            QFrame { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                stop:0 #00b4d8, stop:0.5 #7b4fff, stop:1 transparent); border: none; }
        """)
        layout.addWidget(div)

        # Fetch history
        from core.database import get_password_history
        history = get_password_history(fernet, entry_id)

        if not history:
            empty = QLabel("No password history yet.\nHistory is saved when you change a password.")
            empty.setFont(QFont("Segoe UI", 10))
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setStyleSheet(f"color: {tc['fg_secondary']}; background: transparent; padding: 30px;")
            layout.addWidget(empty, 1)
        else:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setStyleSheet("background: transparent;")
            content = QWidget()
            content.setStyleSheet("background: transparent;")
            c_layout = QVBoxLayout(content)
            c_layout.setContentsMargins(0, 0, 0, 0)
            c_layout.setSpacing(8)

            for i, item in enumerate(history):
                pwd = item["password"]
                when = item["changed_at"]
                # Human-readable date
                try:
                    from core.utils import utc_to_ist_display
                    when_str = utc_to_ist_display(when)
                except Exception:
                    when_str = when[:19].replace("T", " ")

                card = QFrame()
                card.setStyleSheet(f"""
                    QFrame {{
                        background: {tc['bg_card']};
                        border: 1.5px solid {'#2a2a3a' if is_dark else '#e8e8f0'};
                        border-radius: 10px;
                    }}
                """)
                c_row = QHBoxLayout(card)
                c_row.setContentsMargins(14, 10, 10, 10)
                c_row.setSpacing(10)

                # Number badge
                num = QLabel(f"#{i+1}")
                num.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
                num.setFixedWidth(24)
                num.setStyleSheet(f"color: {tc['fg_secondary']}; background: transparent;")
                c_row.addWidget(num)

                # Masked password display
                masked = QLabel("●" * min(len(pwd), 12))
                masked.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
                masked.setStyleSheet(f"color: {tc['fg']}; background: transparent;")
                masked.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                c_row.addWidget(masked, 1)

                reveal_btn = QPushButton("\U0001F441")
                reveal_btn.setFixedSize(30, 30)
                reveal_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
                reveal_btn.setCheckable(True)
                reveal_btn.setToolTip("Show this password")
                reveal_btn.setStyleSheet(
                    f"background: transparent; border: none; font-size: 14pt; color: {tc['fg_secondary']};"
                )

                def toggle_history_password(visible, label=masked, password=pwd, button=reveal_btn):
                    label.setText(password if visible else "\u2022" * min(len(password), 12))
                    button.setToolTip("Hide this password" if visible else "Show this password")

                reveal_btn.toggled.connect(toggle_history_password)
                c_row.addWidget(reveal_btn)

                # Date
                date_lbl = QLabel(when_str)
                date_lbl.setFont(QFont("Segoe UI", 8))
                date_lbl.setStyleSheet(f"color: {tc['fg_secondary']}; background: transparent;")
                c_row.addWidget(date_lbl)

                # Copy button
                copy_btn = QPushButton("🔑")
                copy_btn.setFixedSize(30, 30)
                copy_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
                copy_btn.setToolTip("Copy this password")
                copy_btn.setStyleSheet(f"background: transparent; border: none; font-size: 14pt; color: {tc['button_bg']};")
                _pwd = pwd
                _parent = self
                from gui.toast import copy_with_feedback
                copy_btn.clicked.connect(
                    lambda _, p=_pwd: copy_with_feedback(_parent, p)
                )
                c_row.addWidget(copy_btn)

                c_layout.addWidget(card)

            c_layout.addStretch()
            scroll.setWidget(content)
            layout.addWidget(scroll, 1)

        # Close button
        close_btn = ModernButton(
            self, text="Close", command=self.accept,
            bg_color=tc['button_bg'], hover_color=tc['button_hover'],
            width=140, height=42
        )
        close_btn.setAutoDefault(False)
        h = QHBoxLayout()
        h.addStretch()
        h.addWidget(close_btn)
        layout.addLayout(h)
