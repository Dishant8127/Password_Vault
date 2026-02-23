
import tkinter as tk
from gui.theme import get_theme_colors


class SidebarButton(tk.Canvas):
    """
    Navigation Button for Sidebar.
    - Left-aligned Icon + Text (or Stacked in slim mode)
    - Active state highlight
    """
    def __init__(self, parent, text, command, image=None, is_active=False, width=240, height=60):
        # Colors (Dynamic based on theme later, but defaults for now)
        self.theme_colors = get_theme_colors()
        self.bg_normal = "#13233A" # Dark Navy for valid contrast
        self.bg_hover = "#1c314e" # Slightly lighter navy
        self.bg_active = "#29467d" # Brighter/Lighter active navy per user request
        self.fg_normal = "#a0a0a0" # Dim gray for normal text
        self.fg_active = "#ffffff" # White for active
        self.accent_color = "#3498db" # Active indicator

        super().__init__(parent, width=width, height=height, bg=self.bg_normal, highlightthickness=0, cursor="hand2")
        
        self.text = text
        self.command = command
        self.image = image
        self.is_active = is_active
        self.width = width
        self.height = height
        
        self.is_hovering = False
        
        # Initial Render
        self.render()
        
        # Bindings
        self.bind("<Enter>", self.on_enter)
        self.bind("<Leave>", self.on_leave)
        self.bind("<Button-1>", self.on_click)
        
        # Tooltip REMOVED as per user request
        # if self.width < 100:
        #      ToolTip(self, text, delay=200)

    def render(self):
        self.delete("all")
        
        # Background
        bg = self.bg_active if self.is_active else (self.bg_hover if self.is_hovering else self.bg_normal)
        fg = self.fg_active if (self.is_active or self.is_hovering) else self.fg_normal
        
        # Draw background rect
        self.create_rectangle(0, 0, self.width, self.height, fill=bg, outline="", tags="bg")
        
        # Active Indicator 
        if self.is_active:
             # Slim/Stacked mode: Left bar
             self.create_rectangle(0, 0, 4, self.height, fill=self.accent_color, outline="", tags="indicator")
        
        # Stacked Layout Logic
        if self.image:
            # Icon centered top-ish
            cx = self.width / 2
            cy_icon = (self.height / 2) - 8 
            self.create_image(cx, cy_icon, image=self.image, anchor="center", tags="icon")
            
        # Label centered bottom-ish
        cy_text = (self.height / 2) + 16
        self.create_text(
            self.width / 2, cy_text, 
            text=self.text, 
            fill=fg, 
            font=("Segoe UI", 8), 
            anchor="center", 
            tags="text"
        )
        
    def set_active(self, active):
        self.is_active = active
        self.render()
        
    def on_enter(self, e):
        self.is_hovering = True
        self.render()
        
    def on_leave(self, e):
        self.is_hovering = False
        self.render()
        
    def on_click(self, e):
        if self.command:
            self.command()


class Sidebar(tk.Frame):
    """
    Vertical Sidebar Container
    """
    def __init__(self, parent, width=90, bg="#13233A"):
        self.theme_colors = get_theme_colors()
        bg = bg or "#13233A"
        
        super().__init__(parent, width=width, bg=bg)
        self.pack_propagate(False) # Enforce width
        
        self.width = width
        self.buttons = {}
        self.active_id = None
        
        # Logo / Title Area
        self.top_frame = tk.Frame(self, bg=bg, height=80)
        self.top_frame.pack(fill="x", pady=20, padx=0) # reduced pad
        
        # Navigation container
        self.nav_frame = tk.Frame(self, bg=bg)
        self.nav_frame.pack(fill="both", expand=True)

        # Bottom container (Settings, Logout)
        self.bottom_frame = tk.Frame(self, bg=bg)
        self.bottom_frame.pack(fill="x", side="bottom", pady=20)

    def add_logo(self, title="SafeVault", subtitle="Secure Storage"):
        # Minimal Logo (Center)
        is_slim = self.width < 100
        
        # Just text for now, but centered if slim
        lbl = tk.Label(
            self.top_frame, 
            text="PV" if is_slim else title, 
            font=("Segoe UI", 16, "bold"), 
            bg=self.theme_colors['bg'], 
            fg=self.theme_colors['fg']
        )
        lbl.pack(anchor="center" if is_slim else "w", padx=0 if is_slim else 20)
        
    def add_nav_btn(self, id, text, command, image=None, bottom=False):
        parent = self.bottom_frame if bottom else self.nav_frame
        
        # Wrapper to handle active state
        def wrapped_command():
            self.set_active(id)
            if command: command()
            
        btn = SidebarButton(parent, text, wrapped_command, image=image, width=self.width, is_active=(id == self.active_id))
        btn.pack(pady=2, fill="x")
        
        self.buttons[id] = btn
        
    def set_active(self, id):
        if self.active_id and self.active_id in self.buttons:
            self.buttons[self.active_id].set_active(False)
            
        self.active_id = id
        if id in self.buttons:
            self.buttons[id].set_active(True)
