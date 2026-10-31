import os
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                             QFrame, QPushButton, QProgressBar, QSpacerItem, QSizePolicy)
from PyQt6.QtCore import Qt, QTimer, QPropertyAnimation, QEasingCurve
from PyQt6.QtGui import QFont, QColor, QCursor

from gui.modern_dialogs import show_info
from gui.theme import get_theme, get_theme_colors
from gui.dialogs import AddEditDialog
from core.utils import password_strength_score
from core.config import BACKUP_DIR

class OnboardingScreen(QWidget):
    """
    Onboarding wizard for first-time users
    """
    
    def __init__(self, root_window, fernet, on_complete=None):
        super().__init__(root_window)
        self.root_window = root_window
        self.fernet = fernet
        self.on_complete = on_complete
        self.current_step = 1
        self.total_steps = 3
        
        self.current_theme = get_theme()
        self.theme_colors = get_theme_colors(self.current_theme)
        
        self.root_window.setWindowTitle("Password_Vault - Welcome")
            
        if hasattr(self.root_window, 'setCentralWidget'):
            self.root_window.setCentralWidget(self)
        
        from gui.theme import apply_title_bar_theme
        apply_title_bar_theme(self.root_window, self.current_theme == "dark")
        
        self._create_ui()

    def _create_ui(self):
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(40, 40, 40, 40)
        self.main_layout.setSpacing(30)
        
        # Header
        header_layout = QVBoxLayout()
        header_layout.setSpacing(4)
        
        title_layout = QHBoxLayout()
        title_layout.setSpacing(10)
        
        header_icon = QLabel("🔐")
        header_icon.setFont(QFont("Segoe UI", 32, QFont.Weight.Bold))
        header_icon.setStyleSheet("color: #f39c12; border: none; background: transparent;")
        title_layout.addWidget(header_icon)
        
        title_lbl = QLabel("Welcome to Password Vault")
        title_lbl.setFont(QFont("Segoe UI", 32, QFont.Weight.Bold))
        title_lbl.setStyleSheet(f"color: {self.theme_colors['fg']}; border: none; background: transparent; letter-spacing: 1px;")
        title_layout.addWidget(title_lbl)
        title_layout.addStretch()
        
        header_layout.addLayout(title_layout)
        
        subtitle_lbl = QLabel("Let's secure your vault and your future.")
        subtitle_lbl.setFont(QFont("Segoe UI", 12))
        subtitle_lbl.setStyleSheet(f"color: {self.theme_colors['fg_secondary']}; border: none; background: transparent;")
        header_layout.addWidget(subtitle_lbl)
        
        self.main_layout.addLayout(header_layout)
        
        # Progress
        progress_layout = QVBoxLayout()
        progress_layout.setSpacing(8)
        
        self.progress_lbl = QLabel(f"Step {self.current_step} of {self.total_steps}")
        self.progress_lbl.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        self.progress_lbl.setStyleSheet(f"color: {self.theme_colors['button_bg']}; border: none; background: transparent;")
        progress_layout.addWidget(self.progress_lbl)
        
        self.progress_bar = QProgressBar()
        self.progress_bar.setMinimum(0)
        self.progress_bar.setMaximum(self.total_steps)
        self.progress_bar.setValue(self.current_step)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(10)
        self.progress_bar.setStyleSheet(f"""
            QProgressBar {{
                background-color: {self.theme_colors['bg_secondary']};
                border: none;
                border-radius: 5px;
            }}
            QProgressBar::chunk {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #00E5FF, stop:1 #00BCD4);
                border-radius: 5px;
            }}
        """)
        progress_layout.addWidget(self.progress_bar)
        
        self.main_layout.addLayout(progress_layout)
        
        self.content_card = QFrame()
        self.content_card.setFixedWidth(640)
        self.content_card.setStyleSheet(f"""
            QFrame {{
                background-color: {self.theme_colors['bg_card']};
                border: 1px solid {self.theme_colors['border']};
                border-radius: 16px;
            }}
        """)
        self.card_layout = QVBoxLayout(self.content_card)
        self.card_layout.setContentsMargins(50, 50, 50, 50)
        self.card_layout.setSpacing(20)
        
        # Center the card
        center_layout = QHBoxLayout()
        center_layout.addStretch()
        center_layout.addWidget(self.content_card)
        center_layout.addStretch()
        
        self.main_layout.addLayout(center_layout, 1)
        
        self._show_step(1)

    def _clear_layout(self, layout):
        while layout.count():
            child = layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
            elif child.layout():
                self._clear_layout(child.layout())

    def _show_step(self, step):
        self.current_step = step
        self.progress_lbl.setText(f"Step {step} of {self.total_steps}")
        
        # Smooth progress
        self.prog_anim = QPropertyAnimation(self.progress_bar, b"value")
        self.prog_anim.setDuration(400)
        self.prog_anim.setEndValue(step)
        self.prog_anim.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self.prog_anim.start()
        
        self._clear_layout(self.card_layout)
        
        if step == 1:
            self._show_step1()
        elif step == 2:
            self._show_step2()
        elif step == 3:
            self._show_step3()

    def _show_step1(self):
        icon_lbl = QLabel("🔐")
        icon_lbl.setFont(QFont("Segoe UI", 64))
        icon_lbl.setStyleSheet("color: #00BCD4; border: none; background: transparent;")
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.card_layout.addWidget(icon_lbl)
        
        title_lbl = QLabel("Step 1: Master Password")
        title_lbl.setFont(QFont("Segoe UI", 22, QFont.Weight.Bold))
        title_lbl.setStyleSheet(f"color: {self.theme_colors['fg']}; border: none; background: transparent;")
        title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.card_layout.addWidget(title_lbl)
        
        desc_text = (
            "<div style='line-height: 1.6;'>"
            "<span style='color: #00BCD4;'>✓</span> Make it strong (12+ characters)<br>"
            "<span style='color: #00BCD4;'>✓</span> Use a mix of letters, numbers, and symbols<br>"
            "<span style='color: #00BCD4;'>✓</span> Don't share it with anyone<br><br>"
            "🔒 Your master password is never stored or sent.<br>"
            "🛡️ It is the key to all your encrypted data."
            "</div>"
        )
        desc_lbl = QLabel(desc_text)
        desc_lbl.setFont(QFont("Segoe UI", 11))
        desc_lbl.setStyleSheet(f"color: {self.theme_colors['fg_secondary']}; border: none; background: transparent;")
        desc_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.card_layout.addWidget(desc_lbl)
        self.card_layout.addSpacing(10)
        
        next_btn = QPushButton("Continue →")
        next_btn.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        next_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {self.theme_colors['button_bg']};
                color: {self.theme_colors['button_fg']};
                border: none;
                border-radius: 4px;
                padding: 12px 32px;
            }}
            QPushButton:hover {{
                background-color: {self.theme_colors['button_hover']};
            }}
        """)
        next_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        next_btn.clicked.connect(lambda: self._show_step(2))
        self.card_layout.addWidget(next_btn, alignment=Qt.AlignmentFlag.AlignCenter)
        self.card_layout.addStretch()

    def _show_step2(self):
        icon_lbl = QLabel("🛡️")
        icon_lbl.setFont(QFont("Segoe UI", 64))
        icon_lbl.setStyleSheet("color: #3498db; border: none; background: transparent;")
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.card_layout.addWidget(icon_lbl)
        
        title_lbl = QLabel("Step 2: Add First Account")
        title_lbl.setFont(QFont("Segoe UI", 22, QFont.Weight.Bold))
        title_lbl.setStyleSheet(f"color: {self.theme_colors['fg']}; border: none; background: transparent;")
        title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.card_layout.addWidget(title_lbl)
        
        desc_text = (
            "<div style='line-height: 1.6;'>"
            "Service <span style='color: #3498db;'>•</span> Login <span style='color: #3498db;'>•</span> Password<br><br>"
            "🔒 Your passwords are encrypted immediately.<br>"
            "🛡️ Zero-knowledge architecture by design."
            "</div>"
        )
        desc_lbl = QLabel(desc_text)
        desc_lbl.setFont(QFont("Segoe UI", 11))
        desc_lbl.setStyleSheet(f"color: {self.theme_colors['fg_secondary']}; border: none; background: transparent;")
        desc_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.card_layout.addWidget(desc_lbl)
        self.card_layout.addSpacing(30)
        
        btn_layout = QHBoxLayout()
        btn_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        add_btn = QPushButton("➕ Add Your First Account")
        add_btn.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        add_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {self.theme_colors['button_bg']};
                color: {self.theme_colors['button_fg']};
                border: none;
                border-radius: 4px;
                padding: 12px 32px;
            }}
            QPushButton:hover {{
                background-color: {self.theme_colors['button_hover']};
            }}
        """)
        add_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        add_btn.clicked.connect(self._add_first_account)
        btn_layout.addWidget(add_btn)
        
        skip_btn = QPushButton("Skip for now →")
        skip_btn.setFont(QFont("Segoe UI", 10))
        skip_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {self.theme_colors['bg_secondary']};
                color: {self.theme_colors['button_bg']};
                border: none;
                border-radius: 4px;
                padding: 12px 20px;
            }}
            QPushButton:hover {{
                background-color: {self.theme_colors['bg_card']};
                color: {self.theme_colors['fg']};
            }}
        """)
        skip_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        skip_btn.clicked.connect(lambda: self._show_step(3))
        btn_layout.addWidget(skip_btn)
        
        self.card_layout.addLayout(btn_layout)
        self.card_layout.addStretch()

    def _show_step3(self):
        icon_lbl = QLabel("✅")
        icon_lbl.setFont(QFont("Segoe UI", 64))
        icon_lbl.setStyleSheet("color: #2ecc71; border: none; background: transparent;")
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.card_layout.addWidget(icon_lbl)
        
        title_lbl = QLabel("Step 3: Backup Active")
        title_lbl.setFont(QFont("Segoe UI", 22, QFont.Weight.Bold))
        title_lbl.setStyleSheet(f"color: {self.theme_colors['fg']}; border: none; background: transparent;")
        title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.card_layout.addWidget(title_lbl)
        
        is_cloud_backup = "OneDrive" in BACKUP_DIR
        backup_location = "OneDrive" if is_cloud_backup else "this device"
        recovery_note = (
            "OneDrive must finish syncing before you reset or replace this PC."
            if is_cloud_backup else
            "This local backup will not survive a drive format or PC reset. Export/copy a backup to OneDrive or an external drive."
        )
        desc_text = (
            "<div style='line-height: 1.6;'>"
            "<span style='color: #2ecc71;'>✓</span> Automatically backed up to: <b>" + backup_location + "</b><br>"
            "<span style='color: #2ecc71;'>✓</span> Rolling backups on every change<br>"
            "<span style='color: #2ecc71;'>✓</span> AES-256 Encrypted backup files<br><br>"
            "<span style='color: #f59e0b;'>Recovery note:</span> " + recovery_note +
            "</div>"
        )
        desc_lbl = QLabel(desc_text)
        desc_lbl.setFont(QFont("Segoe UI", 11))
        desc_lbl.setStyleSheet(f"color: {self.theme_colors['fg_secondary']}; border: none; background: transparent;")
        desc_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.card_layout.addWidget(desc_lbl)
        self.card_layout.addSpacing(30)
        
        complete_btn = QPushButton("Get Started →")
        complete_btn.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        complete_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {self.theme_colors['button_bg']};
                color: {self.theme_colors['button_fg']};
                border: none;
                border-radius: 4px;
                padding: 14px 40px;
            }}
            QPushButton:hover {{
                background-color: {self.theme_colors['button_hover']};
            }}
        """)
        complete_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        complete_btn.clicked.connect(self._complete_onboarding)
        self.card_layout.addWidget(complete_btn, alignment=Qt.AlignmentFlag.AlignCenter)
        self.card_layout.addStretch()

    def _add_first_account(self):
        from gui.vault_actions import add_entry_db
        from core.backup import auto_export_backup, rotate_backups
        from core.config import BACKUP_DIR, BACKUP_KEEP
        
        dlg = AddEditDialog(self.root_window, None, self.fernet)
        dlg.exec()
        if dlg.result:
            add_entry_db(self.fernet, dlg.result, fake=False)
            try:
                auto_export_backup(self.fernet)
                rotate_backups(BACKUP_DIR, BACKUP_KEEP)
            except Exception:
                pass
            
            from gui.toast import show_toast
            show_toast(self.root_window, "First account added successfully!", toast_type="success", duration=1500)
            
            QTimer.singleShot(1500, lambda: self._show_step(3))

    def _complete_onboarding(self):
        from gui.toast import show_toast
        show_toast(self.root_window, "🎉 Setup Complete! Welcome to your vault.", toast_type="success", duration=2000)
        if self.on_complete:
            QTimer.singleShot(500, self.on_complete)
