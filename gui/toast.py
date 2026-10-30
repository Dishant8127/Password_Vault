# gui/toast.py  —  Premium Gradient Toast | Bottom-Left | Auto-Stack Badge
import os
from PyQt6.QtWidgets import (QWidget, QLabel, QHBoxLayout, QVBoxLayout,
                              QApplication, QProgressBar)
from PyQt6.QtCore import (Qt, QTimer, QPropertyAnimation, QEasingCurve, QPoint)
from PyQt6.QtGui import (QFont, QPixmap, QPainter, QLinearGradient, QColor,
                          QPainterPath, QBrush, QPen)

ASSET_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")

_MAX_TOASTS   = 4
_TOAST_WIDTH  = 340
_TOAST_HEIGHT = 80
_MARGIN       = 20
_GAP          = 10

# ── Gradient themes ───────────────────────────────────────────────────────────
_THEMES = {
    "success": {
        "grad_start": "#0f7a3e",
        "grad_end":   "#14b866",
        "glow":       "#22c55e",
        "icon":       "✓",
        "badge_bg":   "#16a34a",
        "bar":        "#86efac",
        "text":       "#ffffff",
    },
    "error": {
        "grad_start": "#7f1d1d",
        "grad_end":   "#dc2626",
        "glow":       "#ef4444",
        "icon":       "✕",
        "badge_bg":   "#b91c1c",
        "bar":        "#fca5a5",
        "text":       "#ffffff",
    },
    "warning": {
        "grad_start": "#78350f",
        "grad_end":   "#d97706",
        "glow":       "#f59e0b",
        "icon":       "⚠",
        "badge_bg":   "#b45309",
        "bar":        "#fcd34d",
        "text":       "#ffffff",
    },
    "info": {
        "grad_start": "#1e3a5f",
        "grad_end":   "#2563eb",
        "glow":       "#3b82f6",
        "icon":       "i",
        "badge_bg":   "#1d4ed8",
        "bar":        "#93c5fd",
        "text":       "#ffffff",
    },
}


# ── Gradient background card ──────────────────────────────────────────────────
class _GradientCard(QWidget):
    def __init__(self, grad_start, grad_end, glow, parent=None):
        super().__init__(parent)
        self._c1   = QColor(grad_start)
        self._c2   = QColor(grad_end)
        self._glow = QColor(glow)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.rect().adjusted(3, 3, -3, -3)
        path = QPainterPath()
        path.addRoundedRect(float(r.x()), float(r.y()),
                            float(r.width()), float(r.height()), 14.0, 14.0)
        grad = QLinearGradient(r.left(), r.top(), r.right(), r.bottom())
        grad.setColorAt(0.0, self._c1)
        grad.setColorAt(1.0, self._c2)
        p.fillPath(path, QBrush(grad))
        glow_col = QColor(self._glow)
        glow_col.setAlpha(200)
        p.setPen(QPen(glow_col, 1.5))
        p.drawPath(path)
        p.end()


# ── Stack count badge ─────────────────────────────────────────────────────────
class _Badge(QWidget):
    def __init__(self, count, color, parent=None):
        super().__init__(parent)
        self._n   = count
        self._col = QColor(color)
        self.setFixedSize(22, 22)

    def set_count(self, n):
        self._n = n
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QBrush(self._col))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(0, 0, 22, 22)
        p.setPen(QPen(QColor("#ffffff")))
        p.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, str(self._n))
        p.end()


# ── Main toast widget ─────────────────────────────────────────────────────────
class _ToastWidget(QWidget):
    _active_toasts = []
    _image_cache   = {}

    def __init__(self, parent, message, toast_type, duration, icon_override, image):
        super().__init__(None)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.Tool |
            Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)

        self.message       = message
        self.toast_type    = toast_type if toast_type in _THEMES else "info"
        self.duration      = duration
        self.icon_override = icon_override
        self.image_file    = image
        self._closing      = False

        # Auto-detect image from keywords
        if not self.image_file and not self.icon_override:
            ml = message.lower()
            if "backup" in ml or "onedrive" in ml:
                self.image_file = "icon_backup.png"
            elif "copy" in ml or "clipboard" in ml:
                self.image_file = "icon_clipboard.png"
            elif "lock" in ml:
                self.image_file = "icon_lock.png"

        # Keep a predictable width, but let the built layout determine height.
        # On Windows with display scaling, the old fixed height could be below
        # the platform-scaled minimum size of the wrapped message and controls.
        self.setFixedWidth(_TOAST_WIDTH)
        self._build_ui()
        self.adjustSize()

        # Enforce max limit
        while len(_ToastWidget._active_toasts) >= _MAX_TOASTS:
            _ToastWidget._active_toasts[0]._force_close()

        _ToastWidget._active_toasts.append(self)
        self._reposition_all()
        self._update_all_badges()
        self.show()
        self._slide_in()

        # Progress countdown
        self._elapsed   = 0
        self._bar_timer = QTimer(self)
        self._bar_timer.setInterval(30)
        self._bar_timer.timeout.connect(self._tick_bar)
        self._bar_timer.start()

        QTimer.singleShot(self.duration, self._slide_out)

    # ── Build UI ──────────────────────────────────────────────────────────────
    def _build_ui(self):
        th = _THEMES[self.toast_type]

        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)
        outer.setSpacing(0)

        self._card = _GradientCard(th["grad_start"], th["grad_end"], th["glow"])
        outer.addWidget(self._card)

        card_v = QVBoxLayout(self._card)
        card_v.setContentsMargins(14, 10, 12, 8)
        card_v.setSpacing(5)

        # Top row
        row = QHBoxLayout()
        row.setSpacing(10)

        # Icon
        icon_lbl = QLabel()
        icon_lbl.setFixedSize(32, 32)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        pixmap_set = False
        if self.image_file:
            full = os.path.join(ASSET_DIR, self.image_file)
            if os.path.exists(full):
                cache = _ToastWidget._image_cache
                if self.image_file not in cache:
                    cache[self.image_file] = QPixmap(full).scaled(
                        28, 28,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation
                    )
                icon_lbl.setPixmap(cache[self.image_file])
                pixmap_set = True

        if not pixmap_set:
            sym = self.icon_override if self.icon_override else th["icon"]
            icon_lbl.setText(sym)
            icon_lbl.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
            icon_lbl.setStyleSheet("""
                color: #ffffff;
                background: rgba(255,255,255,0.18);
                border-radius: 16px;
                border: 1px solid rgba(255,255,255,0.30);
            """)
        row.addWidget(icon_lbl)

        # Message label
        self._msg_lbl = QLabel(self.message)
        self._msg_lbl.setFont(QFont("Segoe UI", 10, QFont.Weight.Medium))
        self._msg_lbl.setStyleSheet(f"color: {th['text']}; background: transparent;")
        self._msg_lbl.setWordWrap(True)
        row.addWidget(self._msg_lbl, 1)

        # Stack badge
        self._badge = _Badge(len(_ToastWidget._active_toasts), th["badge_bg"])
        self._badge.setVisible(len(_ToastWidget._active_toasts) > 1)
        row.addWidget(self._badge, 0, Qt.AlignmentFlag.AlignTop)

        card_v.addLayout(row)

        # Progress bar
        self._progress = QProgressBar()
        self._progress.setRange(0, 1000)
        self._progress.setValue(1000)
        self._progress.setTextVisible(False)
        self._progress.setFixedHeight(3)
        self._progress.setStyleSheet(f"""
            QProgressBar {{
                background: rgba(255,255,255,0.20);
                border: none;
                border-radius: 1px;
            }}
            QProgressBar::chunk {{
                background: {th['bar']};
                border-radius: 1px;
            }}
        """)
        card_v.addWidget(self._progress)

    # ── Progress tick ─────────────────────────────────────────────────────────
    def _tick_bar(self):
        self._elapsed += 30
        val = max(0, 1000 - int(self._elapsed / self.duration * 1000))
        try:
            self._progress.setValue(val)
        except RuntimeError:
            pass

    # ── Badge sync ────────────────────────────────────────────────────────────
    @classmethod
    def _update_all_badges(cls):
        n = len(cls._active_toasts)
        for t in list(cls._active_toasts):
            try:
                t._badge.set_count(n)
                t._badge.setVisible(n > 1)
            except RuntimeError:
                pass

    # ── Bottom-left positioning ───────────────────────────────────────────────
    @classmethod
    def _reposition_all(cls):
        try:
            screen = QApplication.primaryScreen().geometry()
        except Exception:
            return
        next_bottom = screen.bottom() - _MARGIN + 1
        for t in list(cls._active_toasts):
            try:
                y = next_bottom - t.height()
                t.move(_MARGIN, y)
                next_bottom = y - _GAP
            except Exception:
                pass

    # ── Slide in from left ────────────────────────────────────────────────────
    def _slide_in(self):
        try:
            screen = QApplication.primaryScreen().geometry()
        except Exception:
            return
        idx   = (self._active_toasts.index(self)
                 if self in self._active_toasts else 0)
        preceding_height = sum(
            toast.height() + _GAP
            for toast in self._active_toasts[:idx]
        )
        end_y = screen.bottom() - _MARGIN + 1 - self.height() - preceding_height

        self.move(-(self.width() + 20), end_y)
        self.setWindowOpacity(0.0)

        self._op_in = QPropertyAnimation(self, b"windowOpacity")
        self._op_in.setDuration(220)
        self._op_in.setStartValue(0.0)
        self._op_in.setEndValue(1.0)
        self._op_in.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._op_in.start()

        self._pos_in = QPropertyAnimation(self, b"pos")
        self._pos_in.setDuration(340)
        self._pos_in.setStartValue(QPoint(-(self.width() + 20), end_y))
        self._pos_in.setEndValue(QPoint(_MARGIN, end_y))
        self._pos_in.setEasingCurve(QEasingCurve.Type.OutBack)   # bouncy finish
        self._pos_in.start()

    # ── Slide out to left ─────────────────────────────────────────────────────
    def _slide_out(self):
        if self._closing:
            return
        self._closing = True
        self._bar_timer.stop()

        self._op_out = QPropertyAnimation(self, b"windowOpacity")
        self._op_out.setDuration(220)
        self._op_out.setStartValue(1.0)
        self._op_out.setEndValue(0.0)
        self._op_out.setEasingCurve(QEasingCurve.Type.InCubic)
        self._op_out.start()

        self._pos_out = QPropertyAnimation(self, b"pos")
        self._pos_out.setDuration(280)
        self._pos_out.setStartValue(self.pos())
        self._pos_out.setEndValue(QPoint(-(self.width() + 20), self.y()))
        self._pos_out.setEasingCurve(QEasingCurve.Type.InCubic)
        self._pos_out.finished.connect(self._remove)
        self._pos_out.start()

    def _force_close(self):
        self._bar_timer.stop()
        if self in _ToastWidget._active_toasts:
            _ToastWidget._active_toasts.remove(self)
        try:
            self.hide()
            self.deleteLater()
        except Exception:
            pass

    def _remove(self):
        if self in _ToastWidget._active_toasts:
            _ToastWidget._active_toasts.remove(self)
        _ToastWidget._reposition_all()
        _ToastWidget._update_all_badges()
        try:
            self.deleteLater()
        except Exception:
            pass


# ── Emoji/symbol stripper ─────────────────────────────────────────────────────
def _strip_leading_emojis(text: str) -> str:
    """Remove leading emoji / Unicode symbol characters and trim whitespace."""
    import unicodedata
    # Ranges that cover most emoji & symbols
    _EMOJI_RANGES = (
        (0x2000, 0x27FF),   # General Punctuation, Dingbats, etc.
        (0x2B00, 0x2BFF),   # Misc Symbols and Arrows
        (0x1F300, 0x1FAFF), # Misc Symbols and Pictographs, Emoticons, etc.
        (0x200D, 0x200D),   # Zero-width joiner (part of emoji sequences)
        (0xFE0F, 0xFE0F),   # Variation selector-16 (emoji style)
    )
    i = 0
    chars = list(text)
    while i < len(chars):
        cp = ord(chars[i])
        is_emoji = any(lo <= cp <= hi for lo, hi in _EMOJI_RANGES)
        # Also strip lone ASCII symbols used as prefixes: !, ✓, ✗, ⚠ etc.
        cat = unicodedata.category(chars[i])
        is_symbol = cat in ('So', 'Sm', 'Po') and cp > 127
        if is_emoji or is_symbol:
            i += 1
        else:
            break
    return text[i:].lstrip()


# ── Public API ────────────────────────────────────────────────────────────────
def show_toast(parent, message, toast_type="info", duration=3000, icon=None, image=None):
    """Drop-in replacement — exact same signature as before."""
    try:
        clean_msg = _strip_leading_emojis(str(message))
        _ToastWidget(parent, clean_msg, toast_type, duration, icon, image)
    except Exception as e:
        print(f"[Toast error] {e}")


def copy_with_feedback(parent, text, item_label="Password", timeout=None):
    """Copy text securely and show the app's standard clipboard notification."""
    from core.config import CLIPBOARD_CLEAR_SEC
    from core.utils import copy_and_clear

    timeout = CLIPBOARD_CLEAR_SEC if timeout is None else int(timeout)
    if not text or not copy_and_clear(text, timeout=timeout):
        show_toast(parent, f"{item_label} could not be copied.", "warning", duration=3000)
        return False

    label = f"{item_label} copied. Clipboard will clear in {timeout}s."
    show_toast(
        parent,
        label,
        "success",
        duration=3000,
    )
    return True
