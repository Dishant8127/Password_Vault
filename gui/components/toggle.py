import tkinter as tk

class ToggleSwitch(tk.Canvas):
    """
    Modern Toggle Switch (iOS style).
    Refined with smoother colors, no borders, and clean rendering.
    """
    def __init__(self, parent, width=50, height=26, bg_on="#3ddc84", bg_off="#555555", command=None, initial_state=False, **kwargs):
        # Handle bg explicitly if passed in kwargs, else inherit from parent
        bg = kwargs.pop('bg', None)
        if bg is None:
            try: 
                # Attempt to get parent's background color for transparency effect
                bg = parent.cget('bg')
            except: 
                bg = "#2b2b2b" # Fallback
            
        # CRITICAL FIXES: highlightthickness=0, bd=0 to remove ugly borders
        super().__init__(parent, width=width, height=height, bg=bg, highlightthickness=0, bd=0, cursor="hand2", **kwargs)
        
        self.width = width
        self.height = height
        self.bg_on = bg_on   # Softer green
        self.bg_off = bg_off # Darker gray
        self.command = command
        self.is_on = initial_state
        
        self.bind("<Button-1>", self.toggle)
        
        self.render()
        
    def render(self):
        self.delete("all")
        
        # Determine colors
        if self.is_on:
            bg_color = self.bg_on
            # Handle position: Right (minus padding and radius)
            # handle_x center. 
        else:
            bg_color = self.bg_off
            
        # 1. Background Construction (The "Perfect Capsule" Method)
        # Padding to avoid edge clipping
        pad = 3
        
        # Dimensions of the pill
        x0 = pad
        y0 = pad
        x1 = self.width - pad
        y1 = self.height - pad
        
        h = y1 - y0
        r = h / 2
        
        # Left Circle
        self.create_oval(x0, y0, x0 + h, y1, fill=bg_color, outline="", tags="bg")
        
        # Right Circle
        self.create_oval(x1 - h, y0, x1, y1, fill=bg_color, outline="", tags="bg")
        
        # Middle Rectangle
        self.create_rectangle(x0 + r, y0, x1 - r, y1, fill=bg_color, outline="", tags="bg")
        
        # 2. Draw Handle (Circle)
        # Handle padding inside the pill
        handle_pad = 4 
        handle_r = r - handle_pad + 1 # Radius of handle
        
        if self.is_on:
            # Right Position
            cx = x1 - r
        else:
            # Left Position
            cx = x0 + r
            
        cy = y0 + r
        
        self.create_oval(
            cx - handle_r, cy - handle_r,
            cx + handle_r, cy + handle_r,
            fill="#f5f5f5", # Off-white per request
            outline="",
            tags="handle"
        )
        
    def toggle(self, event=None):
        self.is_on = not self.is_on
        self.render()
        if self.command:
            self.command(self.is_on)
            
    def set_state(self, state):
        self.is_on = state
        self.render()
