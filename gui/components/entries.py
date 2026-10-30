from PyQt6.QtWidgets import QLineEdit, QPushButton
from PyQt6.QtGui import QColor, QPalette


def toggle_password_visibility(entry: QLineEdit, button: QPushButton,
                               currently_visible: bool) -> bool:
    """Toggle a password field and its standard eye/hidden-eye indicator."""
    visible = not currently_visible
    entry.setEchoMode(
        QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
    )
    button.setText("\U0001F648" if visible else "\U0001F441")
    return visible

class PlaceholderEntry(QLineEdit):
    """
    Entry widget that displays a placeholder when empty.
    In PyQt6, this is supported natively via setPlaceholderText.
    """
    def __init__(self, parent=None, placeholder="", *args, **kwargs):
        super().__init__(parent)
        self.setPlaceholderText(placeholder)
        
        # In PyQt6, styling is done via QSS
        # The caller should set styles, or we can apply defaults here.

class NativePlaceholderEntry(QLineEdit):
    """
    Native tk.Entry version which allows color control for placeholder.
    In PyQt6, QLineEdit handles this natively. We keep the class name for compatibility.
    """
    def __init__(self, parent=None, placeholder="PLACEHOLDER", color='grey', textvariable=None, **kwargs):
        super().__init__(parent)
        self.setPlaceholderText(placeholder)
        self._textvariable = textvariable
        
        # Emulate tkinter's textvariable behavior if passed
        if textvariable is not None:
            try:
                self.setText(textvariable.get())
                self.textChanged.connect(lambda t: textvariable.set(t))
                textvariable.trace_add("write", lambda *args: self.setText(textvariable.get()) if self.text() != textvariable.get() else None)
            except AttributeError:
                pass
                
        # Qt stylesheets do not support QLineEdit::placeholder. Set the
        # placeholder color through the palette instead, which Qt supports.
        palette = self.palette()
        palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(color))
        self.setPalette(palette)
        
        # Apply standard styles
        bg = kwargs.get('bg', '#ffffff')
        fg = kwargs.get('fg', '#000000')
        insert_bg = kwargs.get('insertbackground', fg)
        border = kwargs.get('highlightbackground', '#cccccc')
        
        self.setStyleSheet(f"""
            QLineEdit {{
                background-color: {bg};
                color: {fg};
                border: 1px solid {border};
                padding: 4px;
            }}
        """)
        
    def get_valid_text(self):
        """Returns empty string if placeholder is showing, otherwise text"""
        return self.text()
