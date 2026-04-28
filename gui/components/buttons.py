import tkinter as tk
from gui.theme import get_theme_colors
from gui.dpi_scaler import scale

class StyledButton(tk.Button):
    def __init__(self, parent, text, command, button_type="primary", width=None, icon=None, theme_colors=None, padx=16, pady=8):
        self.button_type = button_type
        self.theme_colors = theme_colors or get_theme_colors()
        self.original_width = width
        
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
            padx=scale(padx),
            pady=scale(pady),
            width=width
        )
        
        if icon:
            self.config(image=icon, compound="left", padx=12)
            self.image = icon 
            
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)

    def _get_colors(self, btn_type):
        if btn_type == "primary":
            return {
                "bg": "#3498db", 
                "fg": get_contrast_color("#3498db"),
                "hover": "#5dade2" 
            }
        elif btn_type == "secondary":
            is_dark = self.theme_colors.get('bg') == "#121212"
            return {
                "bg": "#333333" if is_dark else "#ecf0f1", 
                "fg": "#e0e0e0" if is_dark else "#2c3e50",
                "hover": "#4d4d4d" if is_dark else "#bdc3c7" 
            }
        elif btn_type == "danger":
             return {
                "bg": "#e74c3c", 
                "fg": get_contrast_color("#e74c3c"),
                "hover": "#ec7063" 
            }
        elif btn_type == "success":
             return {
                "bg": "#2ecc71", 
                "fg": get_contrast_color("#2ecc71"),
                "hover": "#58d68d" 
            }
        elif btn_type == "warning":
             return {
                "bg": "#e67e22", 
                "fg": get_contrast_color("#e67e22"),
                "hover": "#d35400" 
            }
        else: 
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
        
        self._pressed = False
        self._hovered = False
        
        self._draw()
        
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)

    def _draw(self):
        self.delete("all")
        pass

    def _on_enter(self, e): pass
    def _on_leave(self, e): pass
    def _on_press(self, e): pass
    def _on_release(self, e): pass

def get_contrast_color(bg_color, root_win=None):
    """
    Returns 'white' or 'black' based on the luminance of the hex_color.
    Used for ensuring text readability on varying button backgrounds.
    """
    if not bg_color or not isinstance(bg_color, str):
        return "white"
        
    try:
        if not bg_color.startswith("#"):
            if root_win:
                r, g, b = root_win.winfo_rgb(bg_color)
                r, g, b = r // 256, g // 256, b // 256
            else:
                 if bg_color.lower() in ["white", "yellow", "cyan", "lightblue"]: return "black"
                 return "white" 
        else:
            h = bg_color.lstrip("#")
            if len(h) == 3:
                h = "".join([c*2 for c in h])
            r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
            
        luminance = (0.299 * r + 0.587 * g + 0.114 * b)
        return "black" if luminance > 160 else "white"
    except:
        return "white"


class ModernButton(tk.Canvas):
    """
    Modern Pill-Shaped Button with animations.
    Uses PIL for perfect anti-aliased rounded corners.
    """
    def __init__(self, parent, text, command=None, image=None, bg_color="#3498db", hover_color="#2980b9", fg_color="auto", width=220, height=50, font_size=11, parent_bg=None, shape="rounded", radius=8):
        if parent_bg is None:
            try:
                from gui.theme import get_theme_colors, get_theme
                theme = get_theme()
                colors = get_theme_colors(theme)
                parent_bg = colors.get('bg_secondary', "#1e1e1e")
            except:
                parent_bg = "#1e1e1e" 

        self.width = scale(width)
        self.height = scale(height)
        self.canvas_w = self.width
        self.canvas_h = self.height

        super().__init__(parent, width=self.canvas_w, height=self.canvas_h, bg=parent_bg, 
                         highlightthickness=0, borderwidth=0, bd=0, cursor="hand2")
        self.command = command
        self.bg_color = bg_color
        self.hover_color = hover_color
        self.shape = shape
        self.radius = radius
        
        if fg_color == "auto":
             self.fg_color = get_contrast_color(bg_color, parent.winfo_toplevel())
        else:
             self.fg_color = fg_color
        
        self.text = text
        self.image = image
        self.font = ("Segoe UI", font_size, "bold")
        
        self.is_hovering = False
        self.is_disabled = False
        
        self._generate_images()
        self.render()
        
        self.bind("<Enter>", self.on_enter)
        self.bind("<Leave>", self.on_leave)
        self.bind("<Button-1>", self.on_click)
        
        self.tag_bind("action", "<Enter>", self.on_enter)
        self.tag_bind("action", "<Leave>", self.on_leave)

    def _generate_images(self):
        self._normal_bg = self._create_pil_bg(self.bg_color)
        self._hover_bg = self._create_pil_bg(self.hover_color)
        
        try:
             self._pressed_bg = self._create_pil_bg(self._get_darker_color(self.bg_color, 0.7))
        except:
             self._pressed_bg = self._create_pil_bg("#1a1a1a")
        
        from PIL import Image, ImageEnhance
        w, h = self.width, self.height
        
        self._disabled_bg = self._create_pil_bg("#2b2b2b" if self.bg_color != "#2b2b2b" else "#1a1a1a")

    def _create_pil_bg(self, hex_color):
        from PIL import Image, ImageDraw, ImageTk
        
        w, h = self.width, self.height
        
        SCALE = 4  
        sw, sh = w * SCALE, h * SCALE
        
        def to_rgb(c_str):
            try:
                r, g, b = self.winfo_rgb(c_str)
                return (r // 256, g // 256, b // 256)
            except:
                if c_str.startswith("#"):
                    c_str = c_str.lstrip("#")
                    return tuple(int(c_str[i:i+2], 16) for i in (0, 2, 4))
                return (30, 30, 30)

        btn_rgb = to_rgb(hex_color)
        
        img = Image.new("RGBA", (sw, sh), (0, 0, 0, 0)) 
        draw = ImageDraw.Draw(img)
        
        inset = 4
        if self.shape in ["rect", "square"]:
            draw.rectangle([inset, inset, sw-inset-1, sh-inset-1], fill=(*btn_rgb, 255))
        elif self.shape == "pill":
            draw.rounded_rectangle([inset, inset, sw-inset-1, sh-inset-1], radius=(sh-inset*2)//2, fill=(*btn_rgb, 255))
        else:
            # Rounded with specific radius (scaled)
            scaled_radius = self.radius * SCALE
            draw.rounded_rectangle([inset, inset, sw-inset-1, sh-inset-1], radius=scaled_radius, fill=(*btn_rgb, 255))
            
        img = img.resize((w, h), Image.LANCZOS)
        return ImageTk.PhotoImage(img)

    def _get_darker_color(self, hex_color, factor=0.8):
        """Helper to darken a hex color by a factor (0-1)"""
        if not hex_color.startswith("#"):
             try:
                 rgb = self.winfo_rgb(hex_color)
                 r, g, b = rgb[0]//256, rgb[1]//256, rgb[2]//256
             except:
                 return "#1a1a1a"
        else:
             hex_color = hex_color.lstrip("#")
             if len(hex_color) == 3:
                 hex_color = "".join([c*2 for c in hex_color])
             r, g, b = tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))
        
        r = int(r * factor)
        g = int(g * factor)
        b = int(b * factor)
        
        return f"#{max(0, r):02x}{max(0, g):02x}{max(0, b):02x}"

    def render(self):
        self.delete("all")
        w, h = self.canvas_w, self.canvas_h
        
        bg_image = self._disabled_bg if self.is_disabled else self._normal_bg
        self.bg_id = self.create_image(0, 0, image=bg_image, anchor="nw", tags="action")
        
        cx, cy = self.canvas_w/2, self.canvas_h/2
        
        text_color = "#888888" if self.is_disabled else self.fg_color
        
        if self.image:
             try:
                 icon_w = self.image.width()
             except:
                 icon_w = 24
                 
             try:
                 from tkinter import font
                 f = font.Font(font=self.font)
                 text_w = f.measure(self.text)
             except:
                 text_w = len(self.text) * 8
                 
             gap = 12
             total_w = icon_w + gap + text_w
             
             start_x = (w - total_w) / 2
             icon_x = start_x + (icon_w / 2)
             text_x = start_x + icon_w + gap
             
             self.icon_id = self.create_image(icon_x, cy, image=self.image, anchor="center", tags="action")
             self.text_id = self.create_text(text_x, cy, text=self.text, fill=text_color, font=self.font, anchor="w", tags="action")
        else:
             self.text_id = self.create_text(cx, cy, text=self.text, fill=text_color, font=self.font, tags="action")

    def on_enter(self, e=None):
        if self.is_disabled: return
        self.is_hovering = True
        self.itemconfig(self.bg_id, image=self._hover_bg)

    def on_leave(self, e=None):
        if self.is_disabled: return
        self.is_hovering = False
        self.itemconfig(self.bg_id, image=self._normal_bg)
            
    def on_click(self, e=None):
        if self.is_disabled: return
        
        self.itemconfig(self.bg_id, image=self._pressed_bg)
        if hasattr(self, 'text_id'):
            self.itemconfig(self.text_id, fill=self.bg_color)
            
        def restore():
            if self.is_hovering:
                self.itemconfig(self.bg_id, image=self._hover_bg)
            else:
                self.itemconfig(self.bg_id, image=self._normal_bg)
            if hasattr(self, 'text_id'):
                self.itemconfig(self.text_id, fill=self.fg_color)
            
            if self.command:
                self.command()

        self.after(100, restore)

    def set_state(self, state):
        """Change button state: 'normal' or 'disabled'"""
        self.is_disabled = (state == "disabled")
        self.config(cursor="arrow" if self.is_disabled else "hand2")
        self.render()

    def set_colors(self, bg_color, hover_color=None):
        """Update button colors dynamically"""
        self.bg_color = bg_color
        if hover_color:
            self.hover_color = hover_color
        self._generate_images()
        self.render()
        
    def config_fg(self, color):
        """Update text/icon color dynamically"""
        self.fg_color = color
        self.render()
        
    def config_text(self, text):
        """Update button text dynamically"""
        self.text = text
        self.render()
        
    def _draw(self):
        self.delete("all")
        
        c_start = self.color_start
        c_end = self.color_end
        
        steps = 40
        w = self.width
        h = self.height
        
        pad = 0
        if self._pressed:
            pad = 2
            w -= 4
            h -= 4
            
        r1, g1, b1 = self.winfo_rgb(c_start)
        r2, g2, b2 = self.winfo_rgb(c_end)
        
        r1, g1, b1 = r1//256, g1//256, b1//256
        r2, g2, b2 = r2//256, g2//256, b2//256
        
        bright_boost = 30 if self._hovered else 0

        for i in range(steps):
             r = int(r1 + (r2 - r1) * i / steps)
             g = int(g1 + (g2 - g1) * i / steps)
             b = int(b1 + (b2 - b1) * i / steps)
             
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
        
        if bg_color is None:
             try: bg_color = parent.cget("bg")
             except: bg_color = "#2b2b2b"
        if fg_color is None:
             try: fg_color = parent.cget("fg")
             except: fg_color = "#ffffff"
             
        self.bg_default = bg_color
        self.fg_default = fg_color
        
        super().__init__(parent, bg=self.bg_default, cursor="hand2")
        
        self.icon_label = tk.Label(
            self, 
            text="☐", 
            font=("Segoe UI", 12), 
            bg=self.bg_default, 
            fg=self.fg_default,
            width=2, 
            anchor="center",
            cursor="hand2"
        )
        self.icon_label.pack(side="left")
        
        self.text_label = tk.Label(
            self, 
            text=text, 
            font=font, 
            bg=self.bg_default, 
            fg=self.fg_default,
            cursor="hand2"
        )
        self.text_label.pack(side="left")
        
        for widget in [self, self.icon_label, self.text_label]:
            widget.bind("<Button-1>", self.toggle)
        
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
