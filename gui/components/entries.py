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
        
        # Check initial state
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
            # We can't easily change ttk styles per widget instance without complex style mapping
            # So we just insert the text. Color changing on ttk.Entry is tricky without themes.
            # We will assume the relevant code handles validation or we handle it here.
            # Actually, changing text color on ttk.Entry instance directly IS NOT POSSIBLE easily.
            # We insert the text.
            self.insert(0, self.placeholder)
            # Since we can't change color easily on single ttk entry without affecting others sharing style,
            # we might just rely on the text being there. 
            # OR we can switch to tk.Entry if visual distinctness is critical.
            # Let's try to just use style map if possible, but that's global.
            # A common workaround is using tk.Entry instead of ttk.Entry for placeholders to control color.
            pass

class NativePlaceholderEntry(tk.Entry):
    """
    Native tk.Entry version which allows color control for placeholder.
    Preferred for placeholder support.
    """
    def __init__(self, master=None, placeholder="PLACEHOLDER", color='grey', **kwargs):
        super().__init__(master, **kwargs)

        self.placeholder = placeholder
        self.placeholder_color = color
        self.default_fg_color = kwargs.get('fg', 'black')
        self._is_placeholder_active = False

        self.bind("<FocusIn>", self.foc_in)
        self.bind("<FocusOut>", self.foc_out)

        self.put_placeholder()

    def put_placeholder(self):
        # Verify if empty logic or just force logic?
        # Usually checking if empty is better to avoid overwriting existing data
        # created by external var set. But init assumes empty.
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
