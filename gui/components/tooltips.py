class ToolTip:
    """
    Simple tooltip wrapper for PyQt6.
    In PyQt6, tooltips are natively supported via setToolTip.
    """
    def __init__(self, widget, text="widget info"):
        self.widget = widget
        self.text = text
        self.widget.setToolTip(text)
