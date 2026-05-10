import time
import threading
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                             QPushButton, QFrame, QScrollArea, QProgressBar)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer, QSize
from PyQt6.QtGui import QFont, QIcon, QColor

from gui.theme import get_theme_colors
from gui.components.buttons import ModernButton
from core.database import fetch_all_entries
from core.crypto import decrypt_entry
from core.hibp import check_hibp_pwned
from core.utils import password_strength_score

class SecurityDashboardScreen(QWidget):
    # Signals for thread safety
    audit_progress = pyqtSignal(int, int) # current, total
    audit_result = pyqtSignal(dict)       # results summary
    audit_item_found = pyqtSignal(dict)   # specific risky item
    audit_finished = pyqtSignal()

    def __init__(self, parent, fernet, controller=None):
        super().__init__(parent)
        self.fernet = fernet
        self.controller = controller
        self.colors = get_theme_colors()
        self.is_dark = self.colors['bg'] == "#121212"
        
        self.risky_items = []
        self.is_auditing = False
        
        self._init_ui()
        
        # Connect signals
        self.audit_progress.connect(self._update_progress)
        self.audit_result.connect(self._update_summary)
        self.audit_item_found.connect(self._add_risky_item)
        self.audit_finished.connect(self._on_audit_finished)

    def _init_ui(self):
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(30, 30, 30, 20)
        self.main_layout.setSpacing(20)

        # ── Header ──────────────────────────────────────────────
        header_layout = QHBoxLayout()
        title_lbl = QLabel("Security Dashboard")
        title_lbl.setFont(QFont("Segoe UI", 24, QFont.Weight.Bold))
        title_lbl.setStyleSheet(f"color: {self.colors['fg']}; background: transparent;")
        header_layout.addWidget(title_lbl)
        header_layout.addStretch()
        
        self.audit_btn = ModernButton(
            self, text="🛡️ Start Full Security Audit",
            command=self.start_audit,
            bg_color=self.colors['button_bg'],
            hover_color=self.colors['button_hover'],
            width=220, height=45
        )
        header_layout.addWidget(self.audit_btn)
        self.main_layout.addLayout(header_layout)

        # ── Health Score Area ───────────────────────────────────
        health_layout = QHBoxLayout()
        health_layout.setContentsMargins(10, 0, 10, 10)
        
        self.score_container = QFrame()
        self.score_container.setFixedSize(160, 160)
        self.score_container.setStyleSheet(f"""
            QFrame {{
                background-color: {self.colors['bg_card']};
                border: 2px solid {self.colors['button_bg']};
                border-radius: 80px;
            }}
        """)
        score_vbox = QVBoxLayout(self.score_container)
        self.score_val = QLabel("0%")
        self.score_val.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.score_val.setFont(QFont("Segoe UI", 32, QFont.Weight.Bold))
        self.score_val.setStyleSheet(f"color: {self.colors['button_bg']}; border: none; background: transparent;")
        score_vbox.addWidget(self.score_val)
        
        score_lbl = QLabel("Health Score")
        score_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        score_lbl.setFont(QFont("Segoe UI", 9))
        score_lbl.setStyleSheet(f"color: {self.colors['fg_secondary']}; border: none; background: transparent;")
        score_vbox.addWidget(score_lbl)
        
        health_layout.addStretch()
        health_layout.addWidget(self.score_container)
        health_layout.addStretch()
        
        self.main_layout.addLayout(health_layout)

        # ── Summary Cards ───────────────────────────────────────
        cards_layout = QHBoxLayout()
        cards_layout.setSpacing(15)
        
        self.card_total = self._create_stat_card("Total Items", "0", "#00E5FF")
        self.card_breached = self._create_stat_card("Breached", "0", "#FF5252")
        self.card_weak = self._create_stat_card("Weak", "0", "#FFAB40")
        self.card_reused = self._create_stat_card("Reused", "0", "#E040FB")
        
        cards_layout.addWidget(self.card_total)
        cards_layout.addWidget(self.card_breached)
        cards_layout.addWidget(self.card_weak)
        cards_layout.addWidget(self.card_reused)
        self.main_layout.addLayout(cards_layout)

        # ── Progress Bar (Hidden by default) ────────────────────
        self.progress_container = QWidget()
        self.progress_layout = QVBoxLayout(self.progress_container)
        self.progress_layout.setContentsMargins(0, 10, 0, 10)
        
        self.progress_lbl = QLabel("Auditing your vault security...")
        self.progress_lbl.setStyleSheet(f"color: {self.colors['fg_secondary']};")
        self.progress_layout.addWidget(self.progress_lbl)
        
        self.pbar = QProgressBar()
        self.pbar.setFixedHeight(8)
        self.pbar.setTextVisible(False)
        self.pbar.setStyleSheet(f"""
            QProgressBar {{
                background-color: {self.colors['bg_secondary']};
                border: none;
                border-radius: 4px;
            }}
            QProgressBar::chunk {{
                background-color: {self.colors['button_bg']};
                border-radius: 4px;
            }}
        """)
        self.progress_layout.addWidget(self.pbar)
        self.progress_container.hide()
        self.main_layout.addWidget(self.progress_container)

        # ── Risky Items List ────────────────────────────────────
        list_lbl = QLabel("Critical Security Issues")
        list_lbl.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        list_lbl.setStyleSheet(f"color: {self.colors['fg']}; margin-top: 10px;")
        self.main_layout.addWidget(list_lbl)
        
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setStyleSheet("background: transparent;")
        
        self.list_container = QWidget()
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(10)
        self.list_layout.addStretch()
        
        self.scroll.setWidget(self.list_container)
        self.main_layout.addWidget(self.scroll, 1)

    def _create_stat_card(self, title, value, accent_color):
        card = QFrame()
        card.setMinimumHeight(120)
        card.setStyleSheet(f"""
            QFrame {{
                background-color: {self.colors['bg_card']};
                border: 1px solid {self.colors['border']};
                border-radius: 12px;
            }}
        """)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 20, 20, 20)
        
        val_lbl = QLabel(value)
        val_lbl.setObjectName("value")
        val_lbl.setFont(QFont("Segoe UI", 28, QFont.Weight.Bold))
        val_lbl.setStyleSheet(f"color: {accent_color}; border: none; background: transparent;")
        layout.addWidget(val_lbl)
        
        tit_lbl = QLabel(title)
        tit_lbl.setFont(QFont("Segoe UI", 10))
        tit_lbl.setStyleSheet(f"color: {self.colors['fg_secondary']}; border: none; background: transparent;")
        layout.addWidget(tit_lbl)
        
        return card

    def start_audit(self):
        if self.is_auditing:
            return
            
        self.is_auditing = True
        self.audit_btn.setEnabled(False)
        self.audit_btn.setText("🛡️ Auditing...")
        self.progress_container.show()
        
        # Clear previous results
        self.risky_items = []
        for i in reversed(range(self.list_layout.count() - 1)):
            self.list_layout.itemAt(i).widget().setParent(None)
            
        # Run audit in background thread
        threading.Thread(target=self._run_audit_logic, daemon=True).start()

    def _run_audit_logic(self):
        try:
            rows = fetch_all_entries(fake=False)
            total = len(rows)
            self.audit_progress.emit(0, total)
            
            stats = {"total": total, "breached": 0, "weak": 0, "reused": 0}
            passwords_seen = {} # pwd -> list of service names
            
            for i, (id_, service, blob) in enumerate(rows):
                try:
                    payload = decrypt_entry(self.fernet, blob)
                    pwd = payload.get("password", "")
                    
                    issues = []
                    
                    # 1. Check Strength
                    score = password_strength_score(pwd)
                    if score < 50:
                        stats["weak"] += 1
                        issues.append(("weak", f"Weak Password (Score: {score}/100)"))
                    
                    # 2. Check Reused
                    if pwd in passwords_seen:
                        stats["reused"] += 1
                        passwords_seen[pwd].append(service)
                        issues.append(("reused", "Reused Password"))
                    else:
                        passwords_seen[pwd] = [service]
                    
                    # 3. Check Breached (HIBP)
                    # We add a small delay to avoid rate limiting and allow stopping on error
                    breach_count = 0
                    if stats.get("hibp_enabled", True):
                        breach_count = check_hibp_pwned(pwd)
                        if breach_count == -1: # Network/DNS error
                            stats["hibp_enabled"] = False # Stop trying for this session
                            breach_count = 0
                        elif breach_count > 0:
                            stats["breached"] += 1
                            issues.append(("breached", f"Found in {breach_count:,} data breaches!"))
                        
                        # Mandatory delay between HIBP calls (HIBP has rate limits)
                        time.sleep(0.5)
                        
                    if issues:
                        svc_name = payload.get("service", service)
                        if not svc_name or not str(svc_name).strip():
                            svc_name = "Unknown Service"
                        
                        self.audit_item_found.emit({
                            "id": id_,
                            "service": svc_name,
                            "login": payload.get("login", ""),
                            "issues": issues,
                            "payload": payload
                        })
                        
                    # Slow down slightly for visual feedback
                    time.sleep(0.05)
                    
                except Exception:
                    continue
                
                self.audit_progress.emit(i + 1, total)
            
            self.audit_result.emit(stats)
        finally:
            self.audit_finished.emit()

    def _update_progress(self, current, total):
        self.pbar.setMaximum(total)
        self.pbar.setValue(current)
        self.progress_lbl.setText(f"Auditing item {current} of {total}...")

    def _update_summary(self, stats):
        self.card_total.findChild(QLabel, "value").setText(str(stats["total"]))
        self.card_breached.findChild(QLabel, "value").setText(str(stats["breached"]))
        self.card_weak.findChild(QLabel, "value").setText(str(stats["weak"]))
        self.card_reused.findChild(QLabel, "value").setText(str(stats["reused"]))
        
        # Calculate Health Score
        if stats["total"] > 0:
            risky = stats["breached"] + stats["weak"] + stats["reused"]
            safe_pct = max(0, int(((stats["total"] - risky) / stats["total"]) * 100))
            self.score_val.setText(f"{safe_pct}%")
            
            # Dynamic color for score
            if safe_pct >= 90: color = "#2ecc71"
            elif safe_pct >= 70: color = "#f1c40f"
            else: color = "#e74c3c"
            
            self.score_val.setStyleSheet(f"color: {color}; border: none; background: transparent;")
            self.score_container.setStyleSheet(f"""
                QFrame {{
                    background-color: {self.colors['bg_card']};
                    border: 4px solid {color};
                    border-radius: 80px;
                }}
            """)

    def _add_risky_item(self, item):
        row = QFrame()
        row.setStyleSheet(f"""
            QFrame {{
                background-color: {self.colors['bg_secondary']};
                border: 1px solid {self.colors['border']};
                border-radius: 8px;
            }}
        """)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(15, 12, 15, 12)
        
        info_layout = QVBoxLayout()
        name_lbl = QLabel(item["service"])
        name_lbl.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        name_lbl.setStyleSheet(f"color: {self.colors['fg']}; border: none; background: transparent;")
        info_layout.addWidget(name_lbl)
        
        user_lbl = QLabel(item["login"])
        user_lbl.setFont(QFont("Segoe UI", 9))
        user_lbl.setStyleSheet(f"color: {self.colors['fg_secondary']}; border: none; background: transparent;")
        info_layout.addWidget(user_lbl)
        layout.addLayout(info_layout, 1)
        
        # Issues tags
        tag_layout = QHBoxLayout()
        tag_layout.setSpacing(5)
        for type_, msg in item["issues"]:
            color = "#e74c3c" if type_ in ("breached", "weak") else "#f39c12"
            tag = QLabel(msg)
            tag.is_tag = True # Mark as tag to protect colors during theme update
            tag.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
            tag.setStyleSheet(f"color: {color}; border: 1px solid {color}; border-radius: 4px; padding: 2px 6px; background: transparent;")
            tag_layout.addWidget(tag)
        layout.addLayout(tag_layout)
        
        # Action button
        edit_btn = QPushButton("Fix →")
        edit_btn.setFixedSize(80, 30)
        edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        edit_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: transparent;
                color: {self.colors['button_bg']};
                border: 1px solid {self.colors['button_bg']};
                border-radius: 4px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {self.colors['button_bg']};
                color: white;
            }}
        """)
        # We need a way to open the edit dialog from here
        edit_btn.clicked.connect(lambda: self._trigger_fix(item))
        layout.addWidget(edit_btn)
        
        self.list_layout.insertWidget(self.list_layout.count() - 1, row)

    def _trigger_fix(self, item):
        if self.controller:
            # We can't directly call edit_selected because we don't have the item in the VaultList
            # But we can open a custom edit dialog or jump to the vault view and search
            from gui.dialogs import AddEditDialog
            dlg = AddEditDialog(self, item["payload"], self.fernet)
            if dlg.exec():
                # Re-save the entry
                from core.database import update_entry_db
                update_entry_db(item["id"], self.fernet, dlg.result)
                # Restart audit to refresh
                self.start_audit()

    def _on_audit_finished(self):
        self.is_auditing = False
        self.audit_btn.setEnabled(True)
        self.audit_btn.setText("🛡️ Start Full Security Audit")
        self.progress_container.hide()
        
        if self.list_layout.count() <= 1:
            # Add a "All Good" message if nothing found
            lbl = QLabel("✨ No security issues found. Great job!")
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setStyleSheet(f"color: {self.colors['fg_secondary']}; margin-top: 40px;")
            self.list_layout.insertWidget(0, lbl)

    def apply_theme(self, theme_name):
        self.colors = get_theme_colors(theme_name)
        self.is_dark = self.colors['bg'] == "#121212"
        
        # 1. Update main background
        self.setStyleSheet(f"background-color: {self.colors['bg']};")
        
        # 2. Update Header
        self.findChild(QLabel).setStyleSheet(f"color: {self.colors['fg']}; background: transparent;")
        self.audit_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {self.colors['button_bg']};
                color: white;
                border-radius: 8px;
            }}
        """)
        
        # 3. Update Score Container
        # Get current score color to preserve it
        score_text = self.score_val.text().replace("%", "")
        try:
            safe_pct = int(score_text)
            if safe_pct >= 90: color = "#2ecc71"
            elif safe_pct >= 70: color = "#f1c40f"
            else: color = "#e74c3c"
        except:
            color = self.colors['button_bg']

        self.score_container.setStyleSheet(f"""
            QFrame {{
                background-color: {self.colors['bg_card']};
                border: 4px solid {color};
                border-radius: 80px;
            }}
        """)
        self.score_val.setStyleSheet(f"color: {color}; border: none; background: transparent;")
        
        # 4. Update Stat Cards
        for card in [self.card_total, self.card_breached, self.card_weak, self.card_reused]:
            card.setStyleSheet(f"""
                QFrame {{
                    background-color: {self.colors['bg_card']};
                    border: 1px solid {self.colors['border']};
                    border-radius: 12px;
                }}
            """)
            # Update title labels inside cards
            for lbl in card.findChildren(QLabel):
                if lbl.objectName() != "value":
                    lbl.setStyleSheet(f"color: {self.colors['fg_secondary']}; border: none; background: transparent;")

        # 5. Update Progress Bar
        self.pbar.setStyleSheet(f"""
            QProgressBar {{
                background-color: {self.colors['bg_secondary']};
                border: none;
                border-radius: 4px;
            }}
            QProgressBar::chunk {{
                background-color: {self.colors['button_bg']};
                border-radius: 4px;
            }}
        """)
        self.progress_lbl.setStyleSheet(f"color: {self.colors['fg_secondary']};")

        # 6. Update List Label
        # Find the label that says "Critical Security Issues"
        for lbl in self.findChildren(QLabel):
            if lbl.text() == "Critical Security Issues":
                lbl.setStyleSheet(f"color: {self.colors['fg']}; margin-top: 10px;")
        
        # 7. Refresh the list items
        # To be safe, we just clear and let the user re-audit or we could iterate
        # Iterating is better for UX
        for i in range(self.list_layout.count()):
            item = self.list_layout.itemAt(i)
            if item and item.widget():
                row = item.widget()
                if isinstance(row, QFrame):
                    row.setStyleSheet(f"""
                        QFrame {{
                            background-color: {self.colors['bg_secondary']};
                            border: 1px solid {self.colors['border']};
                            border-radius: 8px;
                        }}
                    """)
                    for lbl in row.findChildren(QLabel):
                        # Don't touch issue tags which have their own color logic
                        if not hasattr(lbl, "is_tag"): 
                             if lbl.font().bold():
                                 lbl.setStyleSheet(f"color: {self.colors['fg']}; border: none; background: transparent;")
                             else:
                                 lbl.setStyleSheet(f"color: {self.colors['fg_secondary']}; border: none; background: transparent;")
