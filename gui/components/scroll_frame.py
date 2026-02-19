import tkinter as tk
from tkinter import ttk

class ScrollableFrame(tk.Frame):
    """
    A scrollable frame using Canvas and Scrollbar.
    Usage:
        sf = ScrollableFrame(parent, bg="white")
        sf.pack(fill="both", expand=True)
        tk.Label(sf.scrollable_frame, text="Content").pack()
    """
    def __init__(self, container, *args, **kwargs):
        # Extract bg color if provided to match canvas
        bg_color = kwargs.get("bg", kwargs.get("background", "SystemButtonFace"))
        
        super().__init__(container, *args, **kwargs)
        
        self.canvas = tk.Canvas(self, borderwidth=0, highlightthickness=0, bg=bg_color)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        
        # The frame that will contain the widgets
        self.scrollable_frame = tk.Frame(self.canvas, bg=bg_color)

        self.scrollable_frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(
                scrollregion=self.canvas.bbox("all")
            )
        )

        self.canvas_window = self.canvas.create_window(
            (0, 0),
            window=self.scrollable_frame,
            anchor="nw"
        )
        
        # Configure scrollbar
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")
        
        # Adjust window width to canvas width
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        
        # Mousewheel scrolling
        self.bind_mouse_scroll()

    def _on_canvas_configure(self, event):
        # Expand the inner frame to fill the canvas width
        self.canvas.itemconfig(self.canvas_window, width=event.width)

    def bind_mouse_scroll(self):
        # Bind to canvas and all children
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)
        # Linux support
        self.canvas.bind_all("<Button-4>", self._on_mousewheel)
        self.canvas.bind_all("<Button-5>", self._on_mousewheel)

    def unbind_mouse_scroll(self):
        self.canvas.unbind_all("<MouseWheel>")
        self.canvas.unbind_all("<Button-4>")
        self.canvas.unbind_all("<Button-5>")

    def _on_mousewheel(self, event):
        try:
            # Only scroll if scrollbar is active (content > view)
            if self.canvas.yview() == (0.0, 1.0):
                return
            
            # Check if canvas still exists
            if not self.canvas.winfo_exists():
                return
                
            if event.num == 5 or event.delta < 0:
                self.canvas.yview_scroll(1, "units")
            elif event.num == 4 or event.delta > 0:
                self.canvas.yview_scroll(-1, "units")
        except tk.TclError:
            # Widget destroyed during event processing
            pass
