# gui/components/sidebar.py
import tkinter as tk
from gui.theme import get_theme_colors, get_theme
from PIL import Image, ImageTk
import os
from gui.dpi_scaler import scale, scale_tuple


class SidebarButton(tk.Canvas):
    def __init__(self, parent, text, command, image=None, is_active=False, width=240, height=60,
                 bg_normal=None, bg_hover=None, bg_active=None):

        # Use passed colors, or fall back to theme colors
        colors = get_theme_colors()
        self.bg_normal = bg_normal or colors.get('sidebar_bg', "#13233A")
        self.bg_hover  = bg_hover  or colors.get('sidebar_hover', "#1c314e")
        self.bg_active = bg_active or colors.get('sidebar_active', "#29467d")
        self.fg_normal = "#a0a0a0"
        self.fg_active = "#ffffff"
        self.accent_color = colors.get('button_bg', "#3498db")

        super().__init__(parent, width=width, height=scale(height),
                         bg=self.bg_normal, highlightthickness=0, cursor="hand2")

        self.text = text
        self.command = command
        self.image = image
        self.is_active = is_active
        self.width = width
        self.height = scale(height)
        self.is_hovering = False

        self.render()

        self.bind("<Enter>", self.on_enter)
        self.bind("<Leave>", self.on_leave)
        self.bind("<Button-1>", self.on_click)

    def render(self):
        self.delete("all")

        bg = self.bg_active if self.is_active else (self.bg_hover if self.is_hovering else self.bg_normal)
        fg = self.fg_active if (self.is_active or self.is_hovering) else self.fg_normal

        self.create_rectangle(0, 0, self.width, self.height, fill=bg, outline="", tags="bg")

        if self.is_active:
            self.create_rectangle(0, 0, scale(4), self.height,
                                  fill=self.accent_color, outline="", tags="indicator")

        if self.image:
            cx = self.width / 2
            cy_icon = (self.height / 2) - scale(8)
            self.create_image(cx, cy_icon, image=self.image, anchor="center", tags="icon")

        cy_text = (self.height / 2) + scale(16)
        self.create_text(self.width / 2, cy_text, text=self.text,
                         fill=fg, font=("Segoe UI", 8), anchor="center", tags="text")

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
    def __init__(self, parent, width=90, theme=None):
        # Resolve theme colors at creation time
        self._theme = theme or get_theme()
        colors = get_theme_colors(self._theme)
        sidebar_bg = colors.get('sidebar_bg', "#13233A")

        scaled_w = scale(width)
        super().__init__(parent, width=scaled_w, bg=sidebar_bg)
        self.pack_propagate(False)

        self.theme_colors = colors
        self.sidebar_bg = sidebar_bg
        self.width = scaled_w
        self.buttons = {}
        self.active_id = None

        self.top_frame = tk.Frame(self, bg=sidebar_bg, height=scale(100))
        self.top_frame.pack(fill="x", pady=scale(20), padx=0)

        self.nav_frame = tk.Frame(self, bg=sidebar_bg)
        self.nav_frame.pack(fill="both", expand=True)

        self.bottom_frame = tk.Frame(self, bg=sidebar_bg)
        self.bottom_frame.pack(fill="x", side="bottom", pady=(0, scale(30)))

    def add_logo(self, title="Password_Vault", subtitle="Secure Storage"):
        from gui.dpi_scaler import SCALE_FACTOR
        is_slim = (self.width / SCALE_FACTOR) < 100

        try:
            from core.app_context import get_resource_path
            asset_dir = get_resource_path("assets")

            icon_path = os.path.join(asset_dir, "icon.png")
            if not os.path.exists(icon_path):
                icon_path = os.path.join(asset_dir, "icon.ico")

            self.logo_img = None
            if os.path.exists(icon_path):
                pil_img = Image.open(icon_path).convert("RGBA")
                size = scale_tuple(60, 60) if is_slim else scale_tuple(48, 48)
                pil_img = pil_img.resize(size, Image.Resampling.LANCZOS)
                self.logo_img = ImageTk.PhotoImage(pil_img)
        except Exception as e:
            print(f"Logo Load Error: {e}")
            self.logo_img = None

        sidebar_bg = self.sidebar_bg
        if self.logo_img:
            logo_container = tk.Frame(self.top_frame, bg=sidebar_bg)
            logo_container.pack(anchor="center", padx=0)
            tk.Label(logo_container, image=self.logo_img, bg=sidebar_bg).pack()
        else:
            tk.Label(self.top_frame, text="PV", font=("Segoe UI", 16, "bold"),
                     bg=sidebar_bg, fg=self.theme_colors['fg']).pack(anchor="center")

    def add_nav_btn(self, id, text, command, image=None, bottom=False):
        parent = self.bottom_frame if bottom else self.nav_frame

        def wrapped_command():
            self.set_active(id)
            if command:
                command()

        btn = SidebarButton(
            parent, text, wrapped_command,
            image=image,
            width=self.width,
            is_active=(id == self.active_id),
            bg_normal=self.theme_colors.get('sidebar_bg', "#13233A"),
            bg_hover=self.theme_colors.get('sidebar_hover', "#1c314e"),
            bg_active=self.theme_colors.get('sidebar_active', "#29467d"),
        )
        btn.pack(pady=2, fill="x")
        self.buttons[id] = btn

    def set_active(self, id):
        if self.active_id and self.active_id in self.buttons:
            self.buttons[self.active_id].set_active(False)
        self.active_id = id
        if id in self.buttons:
            self.buttons[id].set_active(True)