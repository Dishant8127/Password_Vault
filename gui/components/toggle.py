import tkinter as tk
from PIL import Image, ImageDraw, ImageTk
import math

class ToggleSwitch(tk.Label):
    def __init__(self, parent, width=60, height=30,
                 bg_on="#3ddc84", bg_off="#555555",
                 command=None, initial_state=False, show_icon=True, **kwargs):

        from gui.dpi_scaler import scale

        bg = kwargs.pop('bg', None)
        if bg is None:
            try:
                bg = parent.cget('bg')
            except:
                bg = "#2b2b2b"

        super().__init__(parent, bg=bg, cursor="hand2",
                         borderwidth=0, highlightthickness=0, **kwargs)

        self.w = scale(width)
        self.h = scale(height)
        self.bg_on = bg_on
        self.bg_off = bg_off
        self.command = command
        self.is_on = initial_state
        self.show_icon = show_icon
        self._bg_hex = bg
        self._photo = None

        self._render()
        self.bind("<Button-1>", self.on_click)

    def _hex_to_rgb(self, hex_color):
        hex_color = hex_color.lstrip('#')
        return tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))

    def _render(self):
        SCALE = 4
        sw, sh = self.w * SCALE, self.h * SCALE

        pill_rgb = self._hex_to_rgb(self.bg_on if self.is_on else self.bg_off)

        img = Image.new("RGBA", (sw, sh), (0, 0, 0, 0)) 
        draw = ImageDraw.Draw(img)

        draw.rounded_rectangle(
            [0, 0, sw, sh],
            radius=sh // 2,
            fill=(*pill_rgb, 255)
        )

        pad = int(2.5 * SCALE)
        knob_size = sh - pad * 2

        kx = sw - pad - knob_size if self.is_on else pad
        ky = pad

        draw.ellipse(
            [kx, ky, kx + knob_size, ky + knob_size],
            fill=(255, 255, 255, 255)
        )

        kcx = kx + knob_size // 2
        kcy = ky + knob_size // 2
        icon_r = knob_size * 0.30

        if self.show_icon:
            if self.is_on:
                self._draw_sun(draw, kcx, kcy, icon_r)
            else:
                self._draw_moon(draw, kcx, kcy, icon_r)

        img = img.resize((self.w, self.h), Image.LANCZOS)
        self._photo = ImageTk.PhotoImage(img)
        self.config(image=self._photo)

    def _draw_sun(self, draw, cx, cy, r):
        cr = r * 0.55
        draw.ellipse(
            [cx - cr, cy - cr, cx + cr, cy + cr],
            fill=(245, 166, 35, 255)
        )
        ray_inner = r * 0.70
        ray_outer = r * 1.10
        ray_width = max(2, int(r * 0.18))

        for angle_deg in range(0, 360, 45):
            angle = math.radians(angle_deg)
            x1 = cx + math.cos(angle) * ray_inner
            y1 = cy + math.sin(angle) * ray_inner
            x2 = cx + math.cos(angle) * ray_outer
            y2 = cy + math.sin(angle) * ray_outer
            draw.line([(x1, y1), (x2, y2)],
                      fill=(245, 166, 35, 255),
                      width=ray_width)

    def _draw_moon(self, draw, cx, cy, r):
        draw.ellipse(
            [cx - r, cy - r, cx + r, cy + r],
            fill=(60, 60, 70, 255)
        )
        offset = r * 0.38
        cr = r * 0.82
        draw.ellipse(
            [cx - cr + offset, cy - cr,
             cx + cr + offset, cy + cr],
            fill=(255, 255, 255, 255)
        )

    def on_click(self, event=None):
        self.set_state(not self.is_on, trigger_command=True)

    def set_state(self, state, trigger_command=False):
        self.is_on = state
        self._render()
        if trigger_command and self.command:
            self.command(self.is_on)

    def toggle(self, event=None):
        self.on_click()


if __name__ == "__main__":
    root = tk.Tk()
    root.title("Smooth Toggle")
    root.configure(bg="#2b2b2b")
    root.geometry("120x90")
    root.resizable(False, False)

    frame = tk.Frame(root, bg="#2b2b2b")
    frame.pack(expand=True)

    def on_toggle(state):
        print("Light mode:" if state else "Dark mode:", state)

    toggle = ToggleSwitch(
        frame,
        width=58, height=30,
        bg_on="#3ddc84",
        bg_off="#555555",
        initial_state=True,
        bg="#2b2b2b",
        command=on_toggle
    )
    toggle.pack(padx=4)

    root.mainloop()