import tkinter as tk

class ToolTip:
    """
    It creates a tooltip for a given widget as the mouse goes on it.
    """
    def __init__(self, widget, text="widget info"):
        self.widget = widget
        self.text = text
        self.tooltip_window = None
        self.id = None
        self.x = self.y = 0
        self._id1 = self.widget.bind("<Enter>", self.enter)
        self._id2 = self.widget.bind("<Leave>", self.leave)
        self._id3 = self.widget.bind("<ButtonPress>", self.leave)

    def enter(self, event=None):
        self.schedule()

    def leave(self, event=None):
        self.unschedule()
        self.hidetip()

    def schedule(self):
        self.unschedule()
        self.id = self.widget.after(500, self.showtip)

    def unschedule(self):
        id = self.id
        self.id = None
        if id:
            self.widget.after_cancel(id)

    def showtip(self, event=None):
        x = y = 0
        x, y, cx, cy = self.widget.bbox("insert")
        x += self.widget.winfo_rootx() + 25
        y += self.widget.winfo_rooty() + 25
        
        # creates a toplevel window
        self.tooltip_window = tw = tk.Toplevel(self.widget)
        # Leaves only the label and removes the app window
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{x}+{y}")
        
        from gui.theme import get_theme_colors
        try:
             colors = get_theme_colors()
             bg = colors.get('bg_secondary', '#333333')
             fg = colors.get('fg', '#ffffff')
             border = colors.get('border', '#555555')
        except:
             bg = "#ffffe0"
             fg = "#000000"
             border = "#000000"

        label = tk.Label(
            tw, 
            text=self.text, 
            justify='left',
            background=bg, 
            foreground=fg,
            relief='solid', 
            borderwidth=1,
            font=("Segoe UI", 9),
            padx=4,
            pady=2
        )
        label.pack(ipadx=1)
        
    def hidetip(self):
        tw = self.tooltip_window
        self.tooltip_window = None
        if tw:
            tw.destroy()
