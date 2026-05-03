from PyQt6.QtWidgets import QScrollArea, QWidget, QVBoxLayout
from PyQt6.QtCore import Qt

class ScrollableFrame(QScrollArea):
    """
    A scrollable frame using QScrollArea.
    Usage:
        sf = ScrollableFrame(parent)
        layout.addWidget(sf)
        layout_in_sf = QVBoxLayout(sf.scrollable_frame)
        layout_in_sf.addWidget(QLabel("Content"))
    """
    def __init__(self, parent=None, **kwargs):
        super().__init__(parent)
        
        bg_color = kwargs.get("bg", kwargs.get("background", "transparent"))
        
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        
        self.scrollable_frame = QWidget()
        # Ensure scrollable frame respects the background
        self.scrollable_frame.setStyleSheet(f"background-color: {bg_color};")
        
        # We don't automatically add a layout to scrollable_frame, 
        # the user usually sets one depending on their need.
        # But we initialize it as the main widget
        self.setWidget(self.scrollable_frame)
        
        # Transparent background for the area itself
        self.setStyleSheet(f"QScrollArea {{ background-color: {bg_color}; border: none; }}")

    def bind_mouse_scroll(self):
        # PyQt handles mouse scrolling automatically
        pass

    def unbind_mouse_scroll(self):
        # PyQt handles mouse scrolling automatically
        pass
