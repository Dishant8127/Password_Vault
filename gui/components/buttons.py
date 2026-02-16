import tkinter as tk
from gui.theme import get_theme_colors

class StyledButton(tk.Button):
    def __init__(self, parent, text, command, button_type="primary", width=None, icon=None, theme_colors=None, padx=16, pady=8):
        self.button_type = button_type
        self.theme_colors = theme_colors or get_theme_colors()
        self.original_width = width
        
        # Define Colors based on type
        self.colors = self._get_colors(button_type)
        
        super().__init__(
            parent,
            text=text,
            command=command,
            font=("Segoe UI", 10, "bold"),
            bg=self.colors['bg'],
            fg=self.colors['fg'],
            activebackground=self.colors['hover'],
            activeforeground=self.colors['fg'],
            relief="flat",
            bd=0,
            cursor="hand2",
            padx=padx,
            pady=pady,
            width=width
        )
        
        # Icon support (if passed as image)
        if icon:
            self.config(image=icon, compound="left", padx=12)
            self.image = icon # Keep reference
            
        # Bind Hover Effects
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)

    def _get_colors(self, btn_type):
        if btn_type == "primary":
            return {
                "bg": "#3498db", # Blue
                "fg": "#ffffff",
                "hover": "#5dade2" # Lighter Blue (Glow)
            }
        elif btn_type == "secondary":
            # White/Light Gray
            return {
                "bg": "#ecf0f1", 
                "fg": "#2c3e50",
                "hover": "#ffffff" # White (Glow)
            }
        elif btn_type == "danger":
             return {
                "bg": "#e74c3c", # Red
                "fg": "#ffffff",
                "hover": "#ec7063" # Lighter Red (Glow)
            }
        elif btn_type == "success":
             return {
                "bg": "#2ecc71", # Green
                "fg": "#ffffff",
                "hover": "#58d68d" # Lighter Green (Glow)
            }
        else: # Neutral/Default
            return {
                "bg": self.theme_colors['button_bg'],
                "fg": self.theme_colors['button_fg'],
                "hover": self.theme_colors['button_hover']
            }

    def _on_enter(self, event):
        self.config(bg=self.colors['hover'])

    def _on_leave(self, event):
        self.config(bg=self.colors['bg'])

class GradientButton(tk.Canvas):
    def __init__(self, parent, text, command, width=200, height=50, color_start="#00E5FF", color_end="#2979FF", text_color="#FFFFFF"):
        super().__init__(parent, width=width, height=height, bg=parent["bg"], highlightthickness=0, cursor="hand2")
        self.command = command
        self.text = text
        self.width = width
        self.height = height
        self.color_start = color_start
        self.color_end = color_end
        self.text_color = text_color
        
        # State
        self._pressed = False
        self._hovered = False
        
        # Initial Draw
        self._draw()
        
        # Bindings
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)

    def _draw(self):
        self.delete("all")
        # Draw gradient manually or simplified
        # For performance, we'll use a solid pill shape with gradient approximation or just solid colors if complex
        # But actually, let's keep it simple for now or implement if needed. 
        # Since we are moving ModernButton, let's just accept ModernButton is better for the user request.
        pass

    def _on_enter(self, e): pass
    def _on_leave(self, e): pass
    def _on_press(self, e): pass
    def _on_release(self, e): pass


class ModernButton(tk.Canvas):
    """
    Modern Pill-Shaped Button with animations.
    Uses Canvas to draw smooth rounded corners.
    """
    def __init__(self, parent, text, command=None, image=None, bg_color="#3498db", hover_color="#2980b9", fg_color="white", width=220, height=50, font_size=11, parent_bg=None, shape="pill"):
        # Determine parent background color safely
        if parent_bg is None:
            try:
                parent_bg = parent['bg']
            except tk.TclError:
                parent_bg = parent.cget('background') if hasattr(parent, 'cget') and 'background' in parent.keys() else "#2b2b2b"

        super().__init__(parent, width=width, height=height, bg=parent_bg, highlightthickness=0)
        self.command = command
        self.bg_color = bg_color
        self.hover_color = hover_color
        self.fg_color = fg_color
        self.shape = shape
        
        self.text = text
        self.image = image
        self.font = ("Segoe UI", font_size, "bold")
        
        # State
        self.is_hovering = False
        
        # Init Draw
        self.render()
        
        # Bindings
        self.bind("<Enter>", self.on_enter)
        self.bind("<Leave>", self.on_leave)
        self.bind("<Button-1>", self.on_click)

    def render(self):
        self.delete("all")
        w = int(self['width'])
        h = int(self['height'])
        
        # 1. Background
        if self.shape == "rect" or self.shape == "square":
            # Rectangular (Sharp corners) using butt cap
            # Line in center, width=height
            self.bg_id = self.create_line(
                0, h/2,
                w, h/2,
                width=h,
                fill=self.bg_color,
                capstyle="butt",
                tags="action"
            )
        else:
            # Pill Shape (Default)
            radius = h / 2
            self.bg_id = self.create_line(
                radius, h/2,
                w - radius, h/2,
                width=h,
                fill=self.bg_color,
                capstyle="round",
                tags="action"
            )
        
        # 2. Content
        cx, cy = w/2, h/2
        
        if self.image:
             # Measure content
             try:
                 from tkinter import font
                 icon_w = self.image.width()
             except:
                 icon_w = 24
                 
             f = font.Font(font=self.font)
             text_w = f.measure(self.text)
             
             gap = 12
             total_w = icon_w + gap + text_w
             
             start_x = (w - total_w) / 2
             icon_x = start_x + (icon_w / 2)
             text_x = start_x + icon_w + gap
             
             self.icon_id = self.create_image(icon_x, cy, image=self.image, anchor="center", tags="action")
             self.text_id = self.create_text(text_x, cy, text=self.text, fill=self.fg_color, font=self.font, anchor="w", tags="action")
        else:
             self.text_id = self.create_text(cx, cy, text=self.text, fill=self.fg_color, font=self.font, tags="action")

    def on_enter(self, e):
        self.is_hovering = True
        self.itemconfig(self.bg_id, fill=self.hover_color)

    def on_leave(self, e):
        self.is_hovering = False
        self.itemconfig(self.bg_id, fill=self.bg_color)
            
    def on_click(self, e):
        # Ripple Effect
        self.itemconfig(self.bg_id, fill="white")
        if hasattr(self, 'text_id'):
            self.itemconfig(self.text_id, fill=self.bg_color)
            
        def restore():
            if self.is_hovering:
                self.itemconfig(self.bg_id, fill=self.hover_color)
            else:
                self.itemconfig(self.bg_id, fill=self.bg_color)
            if hasattr(self, 'text_id'):
                self.itemconfig(self.text_id, fill=self.fg_color)
            
            if self.command:
                self.command()

        self.after(100, restore)
        
    def _draw(self):
        self.delete("all")
        
        # Determine current colors based on state
        c_start = self.color_start
        c_end = self.color_end
        
        # Draw Gradient (Horizontal)
        # We'll simulate a gradient with thin vertical lines
        steps = 40
        w = self.width
        h = self.height
        
        # Shrink if pressed
        pad = 0
        if self._pressed:
            pad = 2
            w -= 4
            h -= 4
            
        r1, g1, b1 = self.winfo_rgb(c_start)
        r2, g2, b2 = self.winfo_rgb(c_end)
        
        # Normalize
        r1, g1, b1 = r1//256, g1//256, b1//256
        r2, g2, b2 = r2//256, g2//256, b2//256
        
        # Brighten on hover logic
        bright_boost = 30 if self._hovered else 0

        for i in range(steps):
             r = int(r1 + (r2 - r1) * i / steps)
             g = int(g1 + (g2 - g1) * i / steps)
             b = int(b1 + (b2 - b1) * i / steps)
             
             # Apply boost
             r = min(255, r + bright_boost)
             g = min(255, g + bright_boost)
             b = min(255, b + bright_boost)
             
             color = f"#{r:02x}{g:02x}{b:02x}"
             
             x0 = pad + (i * w / steps)
             x1 = pad + ((i + 1) * w / steps)
             
             self.create_rectangle(
                 x0, pad, x1, h + pad,
                 fill=color, outline="", tags="bg"
             )
             
        # Text
        font_spec = ("Segoe UI", 11, "bold")
        self.create_text(
            self.width/2, self.height/2,
            text=self.text,
            fill=self.text_color,
            font=font_spec,
            tags="text"
        )
        
    def _on_enter(self, e):
        self._hovered = True
        self._draw()
        
    def _on_leave(self, e):
        self._hovered = False
        self._pressed = False
        self._draw()
        
    def _on_press(self, e):
        self._pressed = True
        self._draw()
        
    def _on_release(self, e):
        if self._pressed:
            self._pressed = False
            self._draw()
            if self.command:
                self.command()


class ModernCheckbutton(tk.Frame):
    """
    Custom Checkbutton using Unicode symbols for better control over appearance.
    Uses a Frame with two labels (Icon + Text) to prevent size jitter.
    """
    def __init__(self, parent, text, variable, bg_color=None, fg_color=None, select_color="#00E5FF", font=("Segoe UI", 10), command=None):
        import tkinter as tk
        
        self.variable = variable
        self.select_color = select_color
        self.command = command
        
        # Determine colors
        if bg_color is None:
             try: bg_color = parent.cget("bg")
             except: bg_color = "#2b2b2b"
        if fg_color is None:
             try: fg_color = parent.cget("fg")
             except: fg_color = "#ffffff"
             
        self.bg_default = bg_color
        self.fg_default = fg_color
        
        super().__init__(parent, bg=self.bg_default, cursor="hand2")
        
        # Icon Label (Fixed width to prevent jitter)
        self.icon_label = tk.Label(
            self, 
            text="☐", 
            font=("Segoe UI", 12), # Slightly larger for icon
            bg=self.bg_default, 
            fg=self.fg_default,
            width=2, # Fixed width!
            anchor="center",
            cursor="hand2"
        )
        self.icon_label.pack(side="left")
        
        # Text Label
        self.text_label = tk.Label(
            self, 
            text=text, 
            font=font, 
            bg=self.bg_default, 
            fg=self.fg_default,
            cursor="hand2"
        )
        self.text_label.pack(side="left")
        
        # Bind events to all elements
        for widget in [self, self.icon_label, self.text_label]:
            widget.bind("<Button-1>", self.toggle)
        
        # Trace variable
        try:
            self.variable.trace_add("write", self._update)
        except AttributeError:
            self.variable.trace("w", self._update)
            
        self._update()

    def toggle(self, event=None):
        new_val = not self.variable.get()
        self.variable.set(new_val)
        if self.command:
            self.command()

    def _update(self, *args):
        is_checked = self.variable.get()
        icon = "☑" if is_checked else "☐"
        
        self.icon_label.config(text=icon)
        
        if is_checked:
             self.icon_label.config(fg=self.select_color)
             self.text_label.config(fg=self.select_color)
        else:
             self.icon_label.config(fg=self.fg_default)
             self.text_label.config(fg=self.fg_default)
