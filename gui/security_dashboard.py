import time
import threading
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                             QPushButton, QFrame, QScrollArea, QProgressBar, QGridLayout,
                             QGraphicsDropShadowEffect)
from PyQt6.QtCore import (Qt, pyqtSignal, QTimer, QSize, QVariantAnimation, QRectF,
                          QPropertyAnimation, QEasingCurve)
from PyQt6.QtGui import QFont, QIcon, QColor, QPainter, QPen

class HealthScoreRing(QWidget):
    def __init__(self, parent=None, colors=None):
        super().__init__(parent)
        self.colors = colors
        self.setFixedSize(160, 160)
        self._score = 0
        self._animated_score = 0
        
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(1500)
        self.anim.valueChanged.connect(self._on_anim_step)
        
    def set_colors(self, colors):
        self.colors = colors
        self.update()
        
    def set_score(self, score):
        self._score = score
        self.anim.setStartValue(self._animated_score)
        self.anim.setEndValue(score)
        self.anim.start()
        
    def _on_anim_step(self, val):
        self._animated_score = val
        self.update()
        
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        rect = QRectF(15, 15, self.width()-30, self.height()-30)
        
        bg_color = QColor(self.colors.get('bg_secondary', '#333333'))
        pen_bg = QPen(bg_color, 12, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(pen_bg)
        painter.drawArc(rect, 0, 360 * 16)
        
        if self._animated_score >= 80:   color = QColor("#22c55e")   # green at 80%+
        elif self._animated_score >= 60: color = QColor("#f39c12")   # orange 60-79%
        else:                            color = QColor("#e74c3c")   # red below 60%
        
        pen_fg = QPen(color, 12, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(pen_fg)
        
        span_angle = int((self._animated_score / 100.0) * -360 * 16)
        painter.drawArc(rect, 90 * 16, span_angle)
        
        painter.setPen(color)
        font = QFont("Segoe UI", 28, QFont.Weight.Bold)
        painter.setFont(font)
        text_rect = QRectF(rect.x(), rect.y() - 5, rect.width(), rect.height())
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, f"{int(self._animated_score)}%")
        
        painter.setPen(QColor(self.colors.get('fg_secondary', '#888888')))
        sub_font = QFont("Segoe UI", 9)
        painter.setFont(sub_font)
        sub_rect = QRectF(10, self.height()//2 + 20, self.width()-20, 20)
        painter.drawText(sub_rect, Qt.AlignmentFlag.AlignCenter, "Health")

from gui.theme import get_theme_colors
from gui.components.buttons import ModernButton


class SecurityStatCard(QFrame):
    """Security metric card with a restrained hover lift."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self._shadow = QGraphicsDropShadowEffect(self)
        self._shadow.setBlurRadius(12)
        self._shadow.setOffset(0, 2)
        self._shadow.setColor(QColor(0, 0, 0, 38))
        self.setGraphicsEffect(self._shadow)

        self._blur_anim = QPropertyAnimation(self._shadow, b"blurRadius", self)
        self._blur_anim.setDuration(180)
        self._blur_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._offset_anim = QPropertyAnimation(self._shadow, b"yOffset", self)
        self._offset_anim.setDuration(180)
        self._offset_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def _animate_lift(self, hovered):
        self._blur_anim.stop()
        self._blur_anim.setStartValue(self._shadow.blurRadius())
        self._blur_anim.setEndValue(24 if hovered else 12)
        self._blur_anim.start()
        self._offset_anim.stop()
        self._offset_anim.setStartValue(self._shadow.yOffset())
        self._offset_anim.setEndValue(7 if hovered else 2)
        self._offset_anim.start()

    def enterEvent(self, event):
        self._animate_lift(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._animate_lift(False)
        super().leaveEvent(event)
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
            width=240, height=45
        )
        self.audit_btn.setStyleSheet(f"""
            QPushButton {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #087f8c, stop:1 #5b21b6);
                color: white;
                border-radius: 8px;
                font-weight: bold;
                font-size: 14px;
            }}
            QPushButton:hover {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #066d78, stop:1 #4c1d95);
            }}
            QPushButton:focus {{ border: 2px solid {self.colors['fg']}; }}
        """)
        header_layout.addWidget(self.audit_btn)
        self.main_layout.addLayout(header_layout)

        # ── Dashboard Top Section (Ring + Cards) ────────────────
        top_section = QHBoxLayout()
        top_section.setSpacing(30)
        
        self.health_ring = HealthScoreRing(self, self.colors)
        top_section.addWidget(self.health_ring)
        
        cards_layout = QGridLayout()
        cards_layout.setSpacing(15)
        
        self.card_total = self._create_stat_card("Total Items", "0", "🔑", "#00E5FF")
        self.card_breached = self._create_stat_card("Breached", "0", "🔓", "#2ecc71")
        self.card_weak = self._create_stat_card("Weak", "0", "💪", "#2ecc71")
        self.card_reused = self._create_stat_card("Reused", "0", "🔄", "#2ecc71")
        
        cards_layout.addWidget(self.card_total, 0, 0)
        self.total_accent = "#00E5FF" if self.is_dark else "#087f8c"
        self.card_total.findChild(QLabel, "value").setStyleSheet(
            f"color: {self.total_accent}; border: none; background: transparent;"
        )
        cards_layout.addWidget(self.card_breached, 0, 1)
        cards_layout.addWidget(self.card_weak, 1, 0)
        cards_layout.addWidget(self.card_reused, 1, 1)
        
        top_section.addLayout(cards_layout)
        top_section.setStretchFactor(cards_layout, 1)
        
        self.main_layout.addLayout(top_section)

        self.priority_lbl = QLabel("Run an audit to see which passwords need attention first.")
        self.priority_lbl.setWordWrap(True)
        self.priority_lbl.setAccessibleName("Security audit priority")
        self.priority_lbl.setStyleSheet(
            f"color: {self.colors['fg_secondary']}; background: transparent; padding: 2px 0;"
        )
        self.main_layout.addWidget(self.priority_lbl)

        # ── Progress Bar ────────────────────────────────────────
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
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00E5FF, stop:1 #7000FF);
                border-radius: 4px;
            }}
        """)
        self.progress_layout.addWidget(self.pbar)
        self.progress_container.hide()
        self.main_layout.addWidget(self.progress_container)

        # ── Risky Items Header ──────────────────────────────────
        header_widget = QWidget()
        header_vbox = QVBoxLayout(header_widget)
        header_vbox.setContentsMargins(0, 10, 0, 0)
        header_vbox.setSpacing(4)
        
        list_lbl = QLabel("Critical Security Issues")
        list_lbl.setObjectName("section_header")
        list_lbl.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        list_lbl.setStyleSheet(f"color: {self.colors['fg']};")
        header_vbox.addWidget(list_lbl)
        
        underline = QFrame()
        underline.setFixedHeight(3)
        underline.setStyleSheet("background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00E5FF, stop:1 #7000FF); border-radius: 1px;")
        header_vbox.addWidget(underline)
        
        self.main_layout.addWidget(header_widget)
        
        # ── Risky Items List ────────────────────────────────────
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

    def _create_stat_card(self, title, value, icon, accent_color):
        card = SecurityStatCard()
        card.setMinimumHeight(100)
        card.setStyleSheet(f"""
            QFrame {{
                background-color: {self.colors['bg_card']};
                border: 1px solid {self.colors['border']};
                border-radius: 12px;
            }}
        """)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 15, 20, 15)
        layout.setSpacing(5)
        
        top_layout = QHBoxLayout()
        icon_lbl = QLabel(icon)
        icon_lbl.setFont(QFont("Segoe UI", 16))
        icon_lbl.setStyleSheet("border: none; background: transparent;")
        top_layout.addWidget(icon_lbl)
        top_layout.addStretch()
        
        val_lbl = QLabel(value)
        val_lbl.setObjectName("value")
        val_lbl.setFont(QFont("Segoe UI", 24, QFont.Weight.Bold))
        val_lbl.setStyleSheet(f"color: {accent_color}; border: none; background: transparent;")
        top_layout.addWidget(val_lbl)
        
        layout.addLayout(top_layout)
        
        tit_lbl = QLabel(title)
        tit_lbl.setFont(QFont("Segoe UI", 11))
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
            fake_mode = self.controller.fake_mode if self.controller else False
            rows = fetch_all_entries(fake=fake_mode)
            total = len(rows)
            self.audit_progress.emit(0, total)
            
            stats = {"total": total, "breached": 0, "weak": 0, "reused": 0}
            passwords_seen = {} # pwd -> list of service names
            
            try:
                from core.decoy import safe_decrypt_fake
            except ImportError:
                safe_decrypt_fake = None

            for i, (id_, service, blob) in enumerate(rows):
                try:
                    payload = safe_decrypt_fake(self.fernet, blob) if fake_mode and safe_decrypt_fake else decrypt_entry(self.fernet, blob)
                    service = payload.get("service", "Unknown Service")
                    pwd = payload.get("password", "")
                    
                    issues = []
                    
                    # 1. Check Strength
                    score = password_strength_score(pwd)
                    if score < 70:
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
        good_color = "#86efac" if self.is_dark else "#15803d"
        risk_color = "#f87171" if self.is_dark else "#b42318"
        warning_color = "#fbbf24" if self.is_dark else "#9a6700"
        self.total_accent = "#00E5FF" if self.is_dark else "#087f8c"

        def update_card(card, value, is_good):
            color = good_color if is_good else risk_color
            if value > 0 and card == self.card_weak:
                color = warning_color
            
            lbl = card.findChild(QLabel, "value")
            lbl.setText(str(value))
            lbl.setStyleSheet(f"color: {color}; border: none; background: transparent;")
            
            # Dynamic card border
            border_color = color if not is_good else self.colors['border']
            card.setStyleSheet(f"""
                QFrame {{
                    background-color: {self.colors['bg_card']};
                    border: 1.5px solid {border_color};
                    border-radius: 12px;
                }}
            """)

        # Total is always cyan
        self.card_total.findChild(QLabel, "value").setText(str(stats["total"]))
        self.card_total.findChild(QLabel, "value").setStyleSheet(
            f"color: {self.total_accent}; border: none; background: transparent;"
        )
        
        update_card(self.card_breached, stats["breached"], is_good=(stats["breached"]==0))
        update_card(self.card_weak, stats["weak"], is_good=(stats["weak"]==0))
        update_card(self.card_reused, stats["reused"], is_good=(stats["reused"]==0))
        
        # Calculate Health Score
        if stats["total"] > 0:
            risky = stats["breached"] + stats["weak"] + stats["reused"]
            safe_pct = max(0, int(((stats["total"] - risky) / stats["total"]) * 100))
        else:
            safe_pct = 100
            
        self.health_ring.set_score(safe_pct)

        if stats["breached"]:
            message = f"Start here: change {stats['breached']} breached password(s) first."
            priority_color = risk_color
        elif stats["weak"]:
            message = f"Next: strengthen {stats['weak']} weak password(s)."
            priority_color = warning_color
        elif stats["reused"]:
            message = f"Next: replace reused passwords for {stats['reused']} account(s)."
            priority_color = warning_color
        else:
            message = "No risky passwords found. Your vault looks good."
            priority_color = good_color
        self.priority_lbl.setText(message)
        self.priority_lbl.setStyleSheet(
            f"color: {priority_color}; background: transparent; padding: 2px 0; font-weight: 600;"
        )

    def _add_risky_item(self, item):
        row = QFrame()
        issue_priority = {"breached": 0, "weak": 1, "reused": 2}
        row.setProperty(
            "risk_priority",
            min((issue_priority.get(issue_type, 3) for issue_type, _ in item["issues"]), default=3),
        )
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
            color = "#b42318" if type_ == "breached" else "#9a6700"
            tag = QLabel(msg)
            tag.is_tag = True # Mark as tag to protect colors during theme update
            tag.setProperty("risk_type", type_)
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
                color: {'#087f8c' if not self.is_dark else '#00b8cc'};
                border: 1px solid {'#087f8c' if not self.is_dark else '#00b8cc'};
                border-radius: 4px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: #087f8c;
                color: white;
            }}
        """)
        # We need a way to open the edit dialog from here
        edit_btn.clicked.connect(lambda: self._trigger_fix(item))
        layout.addWidget(edit_btn)
        
        insert_at = self.list_layout.count() - 1
        for index in range(insert_at):
            existing = self.list_layout.itemAt(index).widget()
            if existing is not None:
                existing_priority = existing.property("risk_priority")
                if existing_priority is not None and existing_priority > row.property("risk_priority"):
                    insert_at = index
                    break
        self.list_layout.insertWidget(insert_at, row)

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
        
        issues_count = self.list_layout.count() - 1 # excluding stretch/spacer
        
        if issues_count == 0:
            # Add a Celebration State
            celebration_container = QWidget()
            celebration_layout = QVBoxLayout(celebration_container)
            celebration_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            
            shield_lbl = QLabel("🛡️")
            shield_lbl.setFont(QFont("Segoe UI", 48))
            shield_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            shield_lbl.setStyleSheet("background: transparent; border: none;")
            celebration_layout.addWidget(shield_lbl)
            
            text_lbl = QLabel("Your vault is secure!")
            text_lbl.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
            text_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            text_lbl.setStyleSheet(f"color: #2ecc71; background: transparent; border: none;")
            celebration_layout.addWidget(text_lbl)
            
            sub_lbl = QLabel("No critical security issues found.")
            sub_lbl.setFont(QFont("Segoe UI", 10))
            sub_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            sub_lbl.setStyleSheet(f"color: {self.colors['fg_secondary']}; background: transparent; border: none; margin-bottom: 20px;")
            celebration_layout.addWidget(sub_lbl)
            
            self.list_layout.insertWidget(0, celebration_container)
        else:
            # Add a summary alert card at the top of the issues list to fill the gap nicely
            alert_color = "#ff7b72" if self.is_dark else "#b42318"
            summary_card = QFrame()
            summary_card.setProperty("security_summary_alert", True)
            summary_card.setStyleSheet(f"""
                QFrame {{
                    background-color: rgba(180, 35, 24, 0.12);
                    border: 1px solid {alert_color};
                    border-radius: 8px;
                }}
            """)
            summary_layout = QHBoxLayout(summary_card)
            summary_layout.setContentsMargins(15, 12, 15, 12)
            
            icon_lbl = QLabel("⚠️")
            icon_lbl.setFont(QFont("Segoe UI", 12))
            icon_lbl.setStyleSheet("border: none; background: transparent;")
            summary_layout.addWidget(icon_lbl)
            
            text_lbl = QLabel(f"Audit Complete: Found {issues_count} critical security issue{'s' if issues_count > 1 else ''} that require attention.")
            text_lbl.is_tag = True
            text_lbl.setProperty("risk_type", "breached")
            text_lbl.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
            text_lbl.setStyleSheet(f"color: {alert_color}; border: none; background: transparent;")
            summary_layout.addWidget(text_lbl)
            summary_layout.addStretch()
            
            self.list_layout.insertWidget(0, summary_card)

    def apply_theme(self, theme_name):
        self.colors = get_theme_colors(theme_name)
        self.is_dark = self.colors['bg'] == "#121212"
        
        # 1. Update main background
        self.setStyleSheet(f"background-color: {self.colors['bg']};")
        
        # 2. Update Header
        self.findChild(QLabel).setStyleSheet(f"color: {self.colors['fg']}; background: transparent;")
        
        # 3. Update Health Ring
        if hasattr(self, 'health_ring'):
            self.health_ring.set_colors(self.colors)
            
        # 4. Update Stat Cards
        for card in [self.card_total, self.card_breached, self.card_weak, self.card_reused]:
            val_lbl = card.findChild(QLabel, "value")
            if val_lbl:
                try:
                    val = int(val_lbl.text())
                except Exception:
                    val = 0
                
                if card == self.card_total:
                    border_color = self.colors['border']
                elif card == self.card_weak:
                    border_color = "#f39c12" if val > 0 else self.colors['border']
                else: # breached/reused
                    border_color = "#e74c3c" if val > 0 else self.colors['border']
            else:
                border_color = self.colors['border']
                
            card.setStyleSheet(f"""
                QFrame {{
                    background-color: {self.colors['bg_card']};
                    border: 1.5px solid {border_color};
                    border-radius: 12px;
                }}
            """)
            for lbl in card.findChildren(QLabel):
                # Don't touch value or icon labels (icons are length 1/2)
                if lbl.objectName() != "value" and len(lbl.text()) > 3:
                    lbl.setStyleSheet(f"color: {self.colors['fg_secondary']}; border: none; background: transparent;")

        # 5. Update Progress Bar
        self.pbar.setStyleSheet(f"""
            QProgressBar {{
                background-color: {self.colors['bg_secondary']};
                border: none;
                border-radius: 4px;
            }}
            QProgressBar::chunk {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00E5FF, stop:1 #7000FF);
                border-radius: 4px;
            }}
        """)
        self.progress_lbl.setStyleSheet(f"color: {self.colors['fg_secondary']};")

        # 6. Update List Label
        for lbl in self.findChildren(QLabel):
            if lbl.objectName() == "section_header":
                lbl.setStyleSheet(f"color: {self.colors['fg']};")
        
        # 7. Refresh the list items
        for i in range(self.list_layout.count()):
            item = self.list_layout.itemAt(i)
            if item and item.widget():
                row = item.widget()
                if isinstance(row, QFrame):
                    if row.property("security_summary_alert"):
                        alert_color = "#ff7b72" if self.is_dark else "#b42318"
                        row.setStyleSheet(f"""
                            QFrame {{ background-color: rgba(180, 35, 24, 0.12);
                                border: 1px solid {alert_color}; border-radius: 8px; }}
                        """)
                    else:
                        row.setStyleSheet(f"""
                            QFrame {{
                                background-color: {self.colors['bg_secondary']};
                                border: 1px solid {self.colors['border']};
                                border-radius: 8px;
                            }}
                        """)
                    for lbl in row.findChildren(QLabel):
                        if getattr(lbl, "is_tag", False):
                            tag_color = (
                                "#ff7b72" if self.is_dark and lbl.property("risk_type") == "breached"
                                else "#f2c14e" if self.is_dark
                                else "#b42318" if lbl.property("risk_type") == "breached"
                                else "#9a6700"
                            )
                            lbl.setStyleSheet(
                                f"color: {tag_color}; border: 1px solid {tag_color}; "
                                "border-radius: 4px; padding: 2px 6px; background: transparent;"
                            )
                        else:
                             if lbl.font().bold():
                                 lbl.setStyleSheet(f"color: {self.colors['fg']}; border: none; background: transparent;")
                             else:
                                 lbl.setStyleSheet(f"color: {self.colors['fg_secondary']}; border: none; background: transparent;")

        try:
            self._update_summary({
                "total": int(self.card_total.findChild(QLabel, "value").text()),
                "breached": int(self.card_breached.findChild(QLabel, "value").text()),
                "weak": int(self.card_weak.findChild(QLabel, "value").text()),
                "reused": int(self.card_reused.findChild(QLabel, "value").text()),
            })
        except (AttributeError, TypeError, ValueError):
            pass
