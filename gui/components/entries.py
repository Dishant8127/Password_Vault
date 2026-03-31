import tkinter as tk
from tkinter import ttk

class PlaceholderEntry(ttk.Entry):
    """
    Entry widget that displays a placeholder when empty.
    """
    def __init__(self, container, placeholder, *args, **kwargs):
        super().__init__(container, *args, **kwargs)
        self.placeholder = placeholder
        self.placeholder_color = "#999999" # Default grey
        self.default_fg_color = self.cget("foreground") or "black" # Try to get default, fallback black (will update on focus)

        self._is_showing_placeholder = False
        
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)
        
        self._show_placeholder()

    def _on_focus_in(self, event):
        if self._is_showing_placeholder:
            self.delete(0, "end")
            self.configure(foreground=self.default_fg_color)
            self._is_showing_placeholder = False
        
    def _on_focus_out(self, event):
        self._show_placeholder()
        
    def _show_placeholder(self):
        if not self.get():
            self._is_showing_placeholder = True
            self.insert(0, self.placeholder)
            pass

class NativePlaceholderEntry(tk.Entry):
    """
    Native tk.Entry version which allows color control for placeholder.
    Preferred for placeholder support.
    """
    def __init__(self, master=None, placeholder="PLACEHOLDER", color='grey', **kwargs):
        # Set default cursor color to foreground if not explicitly provided
        if 'insertbackground' not in kwargs:
            kwargs['insertbackground'] = kwargs.get('fg', 'black')
        super().__init__(master, **kwargs)

        self.placeholder = placeholder
        self.placeholder_color = color
        self.default_fg_color = kwargs.get('fg', 'black')
        self._is_placeholder_active = False

        self.bind("<FocusIn>", self.foc_in)
        self.bind("<FocusOut>", self.foc_out)

        self.put_placeholder()

    def put_placeholder(self):
        current_text = self.get()
        if not current_text:
            self.insert(0, self.placeholder)
            self['fg'] = self.placeholder_color
            self._is_placeholder_active = True

    def foc_in(self, *args):
        if self._is_placeholder_active:
            self.delete('0', 'end')
            self['fg'] = self.default_fg_color
            self._is_placeholder_active = False

    def foc_out(self, *args):
        if not self.get():
            self.put_placeholder()

    def get_valid_text(self):
        """Returns empty string if placeholder is showing, otherwise text"""
        if self._is_placeholder_active:
            return ""
        return self.get()
