import os
import threading
from datetime import datetime, timezone
from pathlib import Path

from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QFrame, QGridLayout, QSizePolicy, QGraphicsDropShadowEffect)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QPropertyAnimation, QEasingCurve, QRectF, QPointF
from PyQt6.QtGui import QFont, QColor, QCursor, QPixmap, QPainter, QLinearGradient, QPainterPath

from core.database import fetch_all_entries
from core.crypto import decrypt_entry
from core.utils import password_strength_score, is_password_old
from core.config import BACKUP_DIR, PASSWORD_AGE_LIMIT_DAYS
from core.backup import find_latest_backup
from gui.theme import get_theme, get_theme_colors
from gui.components.buttons import ModernButton


def get_username():
    try:
        # 1. Try to get from database first (manual setting)
        from core.database import get_user_name
        db_name = get_user_name()
        if db_name:
            return db_name
            
        if os.name == "nt":
            import ctypes
            GetUserNameEx = ctypes.windll.secur32.GetUserNameExW
            NameDisplay = 3
            size = ctypes.c_ulong(0)
            GetUserNameEx(NameDisplay, None, ctypes.byref(size))
            if size.value > 0:
                name_ptr = ctypes.create_unicode_buffer(size.value)
                if GetUserNameEx(NameDisplay, name_ptr, ctypes.byref(size)):
                    res = name_ptr.value
                    if res:
                        return res
    except Exception:
        pass
    username = os.getenv("USERNAME") or os.getenv("USER") or "User"
    return username.capitalize() if username else "User"


def get_dashboard_stats(fernet, fake_mode=False):
    rows = fetch_all_entries(fake=fake_mode)
    entries = []
    for _, _, blob in rows:
        try:
            payload = decrypt_entry(fernet, blob)
            entries.append(payload)
        except Exception:
            continue

    total_passwords = len(entries)
    weak_passwords = 0
    favorites = 0
    old_passwords = 0
    password_hashes = {}

    for entry in entries:
        password = entry.get("password", "")
        if password:
            strength = password_strength_score(password)
            if strength < 70:
                weak_passwords += 1
        if entry.get("favorite", False):
            favorites += 1
        if password:
            p_hash = hash(password)
            password_hashes[p_hash] = password_hashes.get(p_hash, 0) + 1
        updated_str = entry.get('updated_at') or entry.get('created_at')
        if is_password_old(updated_str):
            old_passwords += 1

    reused_count = sum(count for count in password_hashes.values() if count > 1)
    # Decoy vault: backup is intentionally disabled — don't call get_last_backup_time()
    last_backup = "N/A" if fake_mode else get_last_backup_time()
    return {
        "total_passwords": total_passwords,
        "weak_passwords": weak_passwords,
        "favorites": favorites,
        "last_backup": last_backup,
        "old_passwords": old_passwords,
        "reused_passwords": reused_count,
    }


def get_last_backup_time():
    try:
        backup_path = find_latest_backup(BACKUP_DIR)
        if backup_path and os.path.exists(backup_path):
            mtime = os.path.getmtime(backup_path)
            now = datetime.now().timestamp()
            diff_seconds = int(now - mtime)
            if diff_seconds < 60:
                return f"{diff_seconds} sec ago"
            elif diff_seconds < 3600:
                minutes = diff_seconds // 60
                return f"{minutes} min ago"
            elif diff_seconds < 86400:
                hours = diff_seconds // 3600
                return f"{hours} hour{'s' if hours > 1 else ''} ago"
            else:
                days = diff_seconds // 86400
                return f"{days} day{'s' if days > 1 else ''} ago"
        return "Never"
    except Exception:
        return "Never"


def calculate_security_health(total, weak):
    if total == 0:
        return 100
    strong = total - weak
    health = int((strong / total) * 100)
    return max(0, min(100, health))


# ─────────────────────────────────────────────────────────────────────────────
# Stat Card — Premium glassmorphism with per-card accent gradient top-border
# ─────────────────────────────────────────────────────────────────────────────
class StatCard(QFrame):
    clicked = pyqtSignal(str)

    def __init__(self, parent=None, card_data=None, theme_colors=None):
        super().__init__(parent)
        self.card_data = card_data
        self.theme_colors = theme_colors
        self.current_val = 0
        self.target_val = card_data["value"]
        self.is_dark = theme_colors.get('bg') == "#121212"
        self._count_anim_id = 0  # track animation generation

        self._accent = card_data["color"]
        self._accent2 = card_data.get("color2", self._accent)

        self._apply_style(hovered=False)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

        # Drop shadow
        self._shadow = QGraphicsDropShadowEffect(self)
        self._shadow.setBlurRadius(22)
        self._shadow.setOffset(0, 4)
        self._shadow.setColor(QColor(0, 0, 0, 55 if self.is_dark else 25))
        self.setGraphicsEffect(self._shadow)

        layout = QVBoxLayout(self)
        # Leave enough room for the large metric text at Windows display
        # scaling factors (125% / 150%), where point-sized fonts occupy more
        # vertical pixels than the default 96-DPI layout assumes.
        layout.setContentsMargins(20, 20, 20, 18)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.setSpacing(0)

        # Top accent stripe area
        layout.addSpacing(6)

        # Emoji icon
        self.icon_lbl = QLabel(card_data["icon"])
        self.icon_lbl.setFont(QFont("Segoe UI Emoji", 28))
        self.icon_lbl.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.icon_lbl.setStyleSheet("border: none; background: transparent;")
        layout.addWidget(self.icon_lbl)
        layout.addSpacing(12)

        # Large number
        self.value_lbl = QLabel("0" if self.target_val.isdigit() else self.target_val)
        self.value_lbl.setFont(QFont("Segoe UI", 32, QFont.Weight.Bold))
        self.value_lbl.setStyleSheet(
            f"color: {self._accent}; border: none; background: transparent;"
        )
        self.value_lbl.setAlignment(Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.value_lbl)
        layout.addSpacing(4)

        # Title
        self.title_lbl = QLabel(card_data["title"])
        self.title_lbl.setFont(QFont("Segoe UI", 10))
        self.title_lbl.setStyleSheet(
            f"color: {self.theme_colors['fg_secondary']}; border: none; background: transparent;"
        )
        self.title_lbl.setAlignment(Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.title_lbl)

        # Shadow animations
        self._blur_anim = QPropertyAnimation(self._shadow, b"blurRadius")
        self._blur_anim.setDuration(200)
        self._blur_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._offset_anim = QPropertyAnimation(self._shadow, b"yOffset")
        self._offset_anim.setDuration(200)
        self._offset_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def _apply_style(self, hovered=False):
        is_dark = self.theme_colors.get('bg') == "#121212"
        if is_dark:
            bg = "#1e1e30" if not hovered else "#242440"
            border = f"rgba({self._hex_to_rgb(self._accent)}, 0.35)"
        else:
            bg = "#ffffff" if not hovered else "#f8f8ff"
            border = f"rgba({self._hex_to_rgb(self._accent)}, 0.25)"

        self.setStyleSheet(f"""
            QFrame {{
                background-color: {bg};
                border: 1.5px solid {border};
                border-top: 3px solid {self._accent};
                border-radius: 14px;
            }}
        """)

    def _hex_to_rgb(self, hex_color):
        h = hex_color.lstrip("#")
        if len(h) == 6:
            r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
            return f"{r}, {g}, {b}"
        return "128, 128, 128"

    def set_value(self, val_str):
        self.target_val = val_str
        if self.target_val.isdigit():
            self.current_val = 0
            self._count_anim_id += 1
            self._run_count_up(int(self.target_val), self._count_anim_id, 0, 500)
        else:
            self.value_lbl.setText(self.target_val)
            self._update_subtitle()

    def _run_count_up(self, target, anim_id, elapsed_ms, duration_ms):
        """Ease-out count-up: decelerates as it approaches target."""
        if anim_id != self._count_anim_id:
            return  # cancelled by a newer animation
        if target == 0:
            self.value_lbl.setText("0")
            self._update_subtitle()
            return
        # Ease-out progress: t goes 0→1, output eased
        t = min(1.0, elapsed_ms / duration_ms)
        eased = 1.0 - (1.0 - t) ** 3  # cubic ease-out
        display = int(eased * target)
        self.value_lbl.setText(str(display))
        if t < 1.0:
            interval = 16  # ~60fps
            QTimer.singleShot(interval, lambda: self._run_count_up(
                target, anim_id, elapsed_ms + interval, duration_ms
            ))
        else:
            self.value_lbl.setText(str(target))
            self._update_subtitle()

    def _update_subtitle(self):
        if self.card_data.get("empty_msg") and self.target_val == "0":
            self.title_lbl.setText(self.card_data["empty_msg"])
            self.title_lbl.setStyleSheet("color: #27ae60; font-weight: bold; border: none; background: transparent;")
        else:
            self.title_lbl.setText(self.card_data["title"])
            self.title_lbl.setStyleSheet(
                f"color: {self.theme_colors['fg_secondary']}; border: none; background: transparent;"
            )

    def enterEvent(self, event):
        self._apply_style(hovered=True)
        # Animate shadow lift
        self._blur_anim.stop()
        self._blur_anim.setStartValue(int(self._shadow.blurRadius()))
        self._blur_anim.setEndValue(44)
        self._blur_anim.start()
        self._offset_anim.stop()
        self._offset_anim.setStartValue(int(self._shadow.yOffset()))
        self._offset_anim.setEndValue(12)
        self._offset_anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._apply_style(hovered=False)
        # Animate shadow drop
        self._blur_anim.stop()
        self._blur_anim.setStartValue(int(self._shadow.blurRadius()))
        self._blur_anim.setEndValue(22)
        self._blur_anim.start()
        self._offset_anim.stop()
        self._offset_anim.setStartValue(int(self._shadow.yOffset()))
        self._offset_anim.setEndValue(4)
        self._offset_anim.start()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.card_data["title"])
        super().mousePressEvent(event)


# ─────────────────────────────────────────────────────────────────────────────
# Avatar Circle — Shows user initials with gradient fill
# ─────────────────────────────────────────────────────────────────────────────
class AvatarLabel(QLabel):
    def __init__(self, initials="U", parent=None):
        super().__init__(parent)
        self.initials = initials[:2].upper()
        self.setFixedSize(52, 52)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0, QColor("#00b4d8"))
        gradient.setColorAt(1, QColor("#7b4fff"))
        path = QPainterPath()
        path.addEllipse(QRectF(2, 2, 48, 48))
        painter.fillPath(path, gradient)
        painter.setPen(QColor("#ffffff"))
        painter.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
        painter.drawText(QRectF(2, 2, 48, 48), Qt.AlignmentFlag.AlignCenter, self.initials)
        painter.end()


# ─────────────────────────────────────────────────────────────────────────────
# Dashboard Screen
# ─────────────────────────────────────────────────────────────────────────────
class DashboardScreen(QWidget):
    statsUpdated = pyqtSignal(dict, int)

    def __init__(self, root_window, fernet, controller=None, fake_mode=False,
                 on_enter_vault=None, on_security_health=None, on_theme_toggle=None):
        super().__init__(root_window)
        self.root_window = root_window
        self.fernet = fernet
        self.controller = controller
        self.fake_mode = fake_mode
        self.on_enter_vault = on_enter_vault
        self.on_security_health = on_security_health
        self.on_theme_toggle = on_theme_toggle

        self.current_theme = get_theme()
        self.theme_colors = get_theme_colors(self.current_theme)
        self.is_dark = self.current_theme == "dark"

        self.asset_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")
        self.stats = {
            "total_passwords": 0, "weak_passwords": 0, "favorites": 0,
            "last_backup": "...", "old_passwords": 0, "reused_passwords": 0,
        }
        self.security_health = 0
        self._is_refreshing = False
        self.stat_cards = {}

        self.statsUpdated.connect(self._update_stat_labels)
        self._create_ui()
        self.trigger_refresh()

    def load_icon(self, name, size=(64, 64)):
        try:
            path = os.path.join(self.asset_dir, name)
            if os.path.exists(path):
                return QPixmap(path).scaled(
                    size[0], size[1],
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation
                )
        except Exception:
            pass
        return QPixmap()

    def trigger_refresh(self):
        if self._is_refreshing:
            return
        self._is_refreshing = True
        threading.Thread(target=self._refresh_stats_async, daemon=True).start()

    def _refresh_stats_async(self):
        try:
            fresh_stats = get_dashboard_stats(self.fernet, self.fake_mode)
            fresh_health = calculate_security_health(
                fresh_stats["total_passwords"], fresh_stats["weak_passwords"]
            )
            self.statsUpdated.emit(fresh_stats, fresh_health)
        except Exception:
            pass
        finally:
            self._is_refreshing = False

    def _update_stat_labels(self, stats, health):
        self.stats = stats
        self.security_health = health

        last_backup_str = self.stats["last_backup"]
        if last_backup_str == "N/A":
            pass  # Decoy vault — no backup, no warning
        elif last_backup_str != "Never":
            if "day" in last_backup_str and int(last_backup_str.split(" ")[0]) >= 7:
                last_backup_str += " ⚠️"
        else:
            last_backup_str += " ⚠️"
        self.stats["last_backup"] = last_backup_str

        for key, display_key in [
            ("total_passwords", "Total Passwords"),
            ("weak_passwords", "Weak Passwords"),
            ("favorites", "Favorites"),
            ("last_backup", "Last Backup"),
        ]:
            if display_key in self.stat_cards:
                self.stat_cards[display_key].set_value(str(self.stats.get(key, "0")))

        # Apply dynamic color to "Last Backup" card value
        if "Last Backup" in self.stat_cards:
            backup_str = self.stats["last_backup"]
            backup_color = self._backup_color(backup_str)
            card = self.stat_cards["Last Backup"]
            card.value_lbl.setStyleSheet(
                f"color: {backup_color}; border: none; background: transparent;"
            )

        # Apply muted color to "Favorites" card when count is 0
        if "Favorites" in self.stat_cards:
            fav_count = self.stats.get("favorites", 0)
            fav_card = self.stat_cards["Favorites"]
            if fav_count == 0:
                fav_card.value_lbl.setStyleSheet(
                    "color: #6b7280; border: none; background: transparent;"
                )
            else:
                fav_card.value_lbl.setStyleSheet(
                    f"color: {fav_card._accent}; border: none; background: transparent;"
                )

        self.update_recommendation_card(self.stats.get("old_passwords", 0))

    def _backup_color(self, backup_str: str) -> str:
        """Return color based on Last Backup age: green (≤1d), orange (2-7d), red (>7d/Never)."""
        s = backup_str.lower()
        if "n/a" in s:
            return "#6b7280"   # grey — backup disabled in decoy mode
        if "never" in s:
            return "#ef4444"   # red
        if "sec" in s or "min" in s or "hour" in s:
            return "#22c55e"   # green — recent
        if "day" in s:
            try:
                days = int(s.split("day")[0].strip().split()[-1])
                if days <= 1:
                    return "#22c55e"   # green
                elif days <= 7:
                    return "#f59e0b"   # orange
                else:
                    return "#ef4444"   # red
            except Exception:
                return "#f59e0b"
        return "#22c55e"  # default green for unknown formats

    def _create_ui(self):
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(40, 36, 40, 36)
        self.main_layout.setSpacing(0)

        # ── Header ────────────────────────────────────────────────
        header_layout = QHBoxLayout()
        header_layout.setSpacing(0)

        greeting_layout = QVBoxLayout()
        greeting_layout.setSpacing(4)

        username = get_username()
        hour = datetime.now().hour
        if hour < 12:
            greeting_text = f"Good Morning, {username} ☀️"
        elif hour < 17:
            greeting_text = f"Good Afternoon, {username} 🌤️"
        else:
            greeting_text = f"Good Evening, {username} 🌙"

        greeting_lbl = QLabel(greeting_text)
        greeting_lbl.setFont(QFont("Segoe UI", 26, QFont.Weight.Bold))
        greeting_lbl.setStyleSheet(
            f"color: {self.theme_colors['fg']}; background: transparent;"
        )
        greeting_layout.addWidget(greeting_lbl)

        sub_fg = "#a78bfa" if self.is_dark else "#6366f1"
        sub_lbl = QLabel("Your vault is secured and encrypted.")
        sub_lbl.setFont(QFont("Segoe UI", 11))
        sub_lbl.setStyleSheet(f"color: {sub_fg}; background: transparent;")
        greeting_layout.addWidget(sub_lbl)

        header_layout.addLayout(greeting_layout)
        header_layout.addStretch()

        # Avatar
        initials = "".join([p[0] for p in username.split()[:2]]) if username else "U"
        avatar = AvatarLabel(initials)
        header_layout.addWidget(avatar, alignment=Qt.AlignmentFlag.AlignVCenter)

        self.main_layout.addLayout(header_layout)
        self.main_layout.addSpacing(28)

        # ── Thin accent divider ───────────────────────────────────
        divider = QFrame()
        divider.setFixedHeight(2)
        divider.setStyleSheet("""
            QFrame {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #00b4d8, stop:0.5 #7b4fff, stop:1 transparent);
                border: none;
            }
        """)
        self.main_layout.addWidget(divider)
        self.main_layout.addSpacing(28)

        # ── Stat Cards ────────────────────────────────────────────
        cards_layout = QGridLayout()
        cards_layout.setSpacing(18)

        cards = [
            {
                "icon": "🔐",
                "title": "Total Passwords",
                "value": "0",
                "color": "#3b82f6",
                "color2": "#60a5fa",
            },
            {
                "icon": "⚠️",
                "title": "Weak Passwords",
                "value": "0",
                "color": "#ef4444",
                "color2": "#f87171",
                "empty_msg": "No weak passwords 🎉",
            },
            {
                "icon": "⭐",
                "title": "Favorites",
                "value": "0",
                "color": "#f59e0b",
                "color2": "#fbbf24",
                "empty_msg": "Add some favorites ⭐",
            },
            {
                "icon": "☁️",
                "title": "Last Backup",
                "value": "...",
                "color": "#8b5cf6",
                "color2": "#a78bfa",
            },
        ]

        for i, data in enumerate(cards):
            card = StatCard(self, data, self.theme_colors)
            card.setMinimumHeight(190)
            card.clicked.connect(self._handle_card_click)
            cards_layout.addWidget(card, i // 2, i % 2)
            self.stat_cards[data["title"]] = card

        self.main_layout.addLayout(cards_layout)
        self.main_layout.addSpacing(22)

        # ── Recommendation / Security Banner ──────────────────────
        self.rec_frame = QFrame()
        self._rec_style_secure()

        rec_layout = QHBoxLayout(self.rec_frame)
        rec_layout.setContentsMargins(20, 20, 20, 20)
        rec_layout.setSpacing(0)

        # Colored left stripe is done via border-left in stylesheet
        rec_layout.addSpacing(16)

        self.rec_icon = QLabel("✅")
        self.rec_icon.setFont(QFont("Segoe UI Emoji", 22))
        self.rec_icon.setStyleSheet("border: none; background: transparent; color: #22c55e;")
        rec_layout.addWidget(self.rec_icon)
        rec_layout.addSpacing(18)

        rec_text_layout = QVBoxLayout()
        rec_text_layout.setSpacing(3)

        self.rec_title = QLabel("All Clear!")
        self.rec_title.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        self.rec_title.setStyleSheet(
            f"color: {self.theme_colors['fg']}; border: none; background: transparent;"
        )
        rec_text_layout.addWidget(self.rec_title)

        self.rec_desc = QLabel("All your passwords are fresh and up to date.")
        self.rec_desc.setFont(QFont("Segoe UI", 10))
        self.rec_desc.setStyleSheet(
            f"color: {self.theme_colors['fg_secondary']}; border: none; background: transparent;"
        )
        rec_text_layout.addWidget(self.rec_desc)

        rec_layout.addLayout(rec_text_layout)
        rec_layout.addStretch()

        self.rec_btn = ModernButton(
            self, text="Review Now →",
            command=self._show_old_passwords,
            bg_color="#e67e22", hover_color="#d35400", fg_color="#ffffff",
            width=130, height=36
        )
        self.rec_btn.hide()
        rec_layout.addWidget(self.rec_btn)

        self.main_layout.addWidget(self.rec_frame)
        self.main_layout.addStretch()

    def _rec_style_secure(self):
        bg = "rgba(20,80,40,0.35)" if self.is_dark else "rgba(240,255,244,1)"
        self.rec_frame.setStyleSheet(f"""
            QFrame {{
                background-color: {bg};
                border: 1px solid rgba(34,197,94,0.35);
                border-left: 4px solid #22c55e;
                border-radius: 12px;
            }}
        """)

    def _rec_style_warning(self):
        bg = "rgba(80,40,10,0.35)" if self.is_dark else "rgba(255,251,235,1)"
        self.rec_frame.setStyleSheet(f"""
            QFrame {{
                background-color: {bg};
                border: 1px solid rgba(234,179,8,0.35);
                border-left: 4px solid #f59e0b;
                border-radius: 12px;
            }}
        """)

    def update_recommendation_card(self, old_count):
        is_secure = (old_count == 0)

        if is_secure:
            self._rec_style_secure()
            self.rec_icon.setText("✅")
            self.rec_icon.setStyleSheet("border: none; background: transparent; color: #22c55e;")
            self.rec_title.setText("All Clear!")
            self.rec_desc.setText("All your passwords are fresh and up to date.")
            self.rec_btn.hide()
        else:
            self._rec_style_warning()
            self.rec_icon.setText("⚠️")
            self.rec_icon.setStyleSheet("border: none; background: transparent; color: #f59e0b;")
            self.rec_title.setText("Security Recommendation")
            self.rec_desc.setText(
                f"You have {old_count} password{'s' if old_count > 1 else ''} "
                f"unchanged for over {PASSWORD_AGE_LIMIT_DAYS} days."
            )
            self.rec_btn.show()

    def _show_old_passwords(self):
        if self.controller:
            self.controller.show_old_passwords_view()

    def _handle_card_click(self, title):
        if title == "Total Passwords":
            if self.controller:
                self.controller.show_vault_view()
                if "vault" in self.controller.views:
                    self.controller.views["vault"]._set_active_filter("all")
        elif title == "Weak Passwords":
            if self.controller:
                self.controller.show_vault_view()
                if "vault" in self.controller.views:
                    self.controller.views["vault"]._set_active_filter("weak")
        elif title == "Favorites":
            if self.controller:
                self.controller.show_vault_view()
                if "vault" in self.controller.views:
                    self.controller.views["vault"]._set_active_filter("favorites")
        elif title == "Last Backup":
            if self.controller:
                self.controller.show_settings()
        elif "breached" in title.lower() or "security" in title.lower():
            if self.controller:
                self.controller.show_security_dashboard()
