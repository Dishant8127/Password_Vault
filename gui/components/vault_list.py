import tkinter as tk
from tkinter import ttk, font
from PIL import Image, ImageDraw, ImageFont, ImageTk
from gui.theme import get_theme_colors
from gui.dpi_scaler import scale

class ServiceAvatar(tk.Label):
    def __init__(self, parent, service_name, size=40, bg_color=None):
        super().__init__(parent, bg=bg_color, bd=0, padx=0, pady=0, highlightthickness=0)
        self.service_name = service_name
        self.size = scale(size)
        self.bg_color = bg_color 
        self.render()

    def render(self):
        color = self._get_color(self.service_name)
        letter = self.service_name[0].upper() if self.service_name else "?"

        img = self._create_avatar(letter, color)
        self.tk_img = ImageTk.PhotoImage(img)
        self.config(image=self.tk_img)

    def _create_avatar(self, letter, color):
        scale = 4
        big = self.size * scale

        bg = self.bg_color if self.bg_color else "#1e1e1e"

        img = Image.new("RGBA", (big, big), bg)

        draw = ImageDraw.Draw(img)

        draw.ellipse((0, 0, big-1, big-1), fill=color)

        try:
            font = ImageFont.truetype("seguiemj.ttf", int(big * 0.52))
        except:
            font = ImageFont.load_default()

        bbox = draw.textbbox((0, 0), letter, font=font)
        w = bbox[2] - bbox[0]
        h = bbox[3] - bbox[1]

        draw.text(
            ((big - w) / 2, (big - h) / 2),
            letter,
            fill="white",
            font=font
        )

        img = img.resize((self.size, self.size), Image.LANCZOS)

        return img

    def _get_color(self, text):
        colors = [
            "#e74c3c","#e67e22","#f1c40f","#2ecc71","#1abc9c",
            "#3498db","#9b59b6","#34495e","#d35400","#c0392b",
            "#27ae60","#2980b9","#8e44ad","#2c3e50"
        ]
        hash_val = sum(ord(c) for c in text) if text else 0
        return colors[hash_val % len(colors)]

    def config_bg(self, color):
        self.bg_color = color
        self.config(bg=color)
        self.render()


class VaultRow(tk.Frame):
    def __init__(self, parent, entry_data, theme_colors, on_click, on_double_click, on_right_click):
        super().__init__(parent, bg=theme_colors['bg_card'], cursor="hand2", padx=scale(5), pady=scale(6))
        
        self.entry_data = entry_data
        self.theme_colors = theme_colors
        self.on_click = on_click
        self.on_double_click = on_double_click
        self.on_right_click = on_right_click
        
        self.selected = False
        self.hovered = False
        
        self.default_bg = theme_colors['bg_card']
        self.hover_bg = "#2a2a2a" if theme_colors.get('bg') == "#121212" else "#e2e8f0"
        self.config(highlightthickness=2, highlightbackground=theme_colors['bg_card'], bd=0)
        
        self._build_ui(entry_data)
        self._bind_events()

    def _build_ui(self, data):
        fav_text = "⭐" if data.get('favorite') else ""
        self.fav_lbl = tk.Label(
            self, 
            text=fav_text, 
            bg=self.default_bg, 
            fg="#f1c40f", 
            font=("Segoe UI Emoji", 12), 
            width=3, 
            anchor="center",
            cursor="hand2"
        )
        self.fav_lbl.pack(side="left", padx=(0, scale(5)))
        
        self.avatar = ServiceAvatar(self, data.get('service', 'Unknown'), size=40, bg_color=self.default_bg)
        self.avatar.pack(side="left", padx=(0, scale(15)))
        
        text_stack = tk.Frame(self, bg=self.default_bg, cursor="hand2")
        text_stack.pack(side="left", fill="both", expand=True)
        self.text_stack = text_stack
        
        service_font = font.Font(family="Segoe UI", size=11, weight="bold")
        self.service_lbl = tk.Label(text_stack, text=data.get('service', 'Unknown'), font=service_font, bg=self.default_bg, fg=self.theme_colors['fg'], cursor="hand2", anchor="w")
        self.service_lbl.pack(side="top", fill="x")
        
        self.login_lbl = tk.Label(text_stack, text=data.get('login', ''), font=("Segoe UI", 9), bg=self.default_bg, fg=self.theme_colors['fg_secondary'], cursor="hand2", anchor="w")
        self.login_lbl.pack(side="top", fill="x")
        
        self.is_revealed = False
        self.password_raw = data.get('password', '')
        
        self.eye_btn = tk.Label(
            self,
            text="👁",
            font=("Segoe UI Emoji", 14),
            bg=self.default_bg,
            fg=self.theme_colors['fg_secondary'],
            cursor="hand2",
            padx=4,
            width=2
        )
        self.eye_btn.pack(side="right", padx=(scale(10), 0))
        
        def toggle_reveal(e):
             self.is_revealed = not self.is_revealed
             if self.is_revealed:
                 self.eye_btn.config(text="🔒", fg=self.theme_colors['fg'])
                 self.login_lbl.config(text=self.password_raw, fg=self.theme_colors['fg'])
             else:
                 self.eye_btn.config(text="👁", fg=self.theme_colors['fg_secondary'])
                 self.login_lbl.config(text=data.get('login', ''), fg=self.theme_colors['fg_secondary'])
             return "break"
             
        self.eye_btn.bind("<Button-1>", toggle_reveal)
        self.eye_btn.bind("<Enter>", lambda e: self.eye_btn.config(bg=self.theme_colors['button_hover'], fg="#ffffff") if not self.is_revealed else None)
        self.eye_btn.bind("<Leave>", lambda e: self.eye_btn.config(bg=self.hover_bg if self.hovered else self.default_bg, fg=self.theme_colors['fg_secondary']) if not self.is_revealed else None)

        strength_text = data.get('strength_text', 'UNKNOWN')
        strength_color = data.get('strength_color', '#95a5a6')
        
        self.badge_lbl = tk.Label(
            self,
            text=strength_text,
            bg=strength_color,
            fg="#ffffff", 
            font=("Segoe UI", 8, "bold"),
            padx=scale(8), 
            pady=scale(2), 
            cursor="hand2"
        )
        self.badge_lbl.pack(side="right", padx=(scale(15), 0))
        self.badge_bg = strength_color
        
        self.time_lbl = tk.Label(self, text=data.get('updated', ''), font=("Segoe UI", 8), bg=self.default_bg, fg=self.theme_colors['fg_secondary'], cursor="hand2")
        self.time_lbl.pack(side="right", padx=(scale(15), 0))
        
        raw_updated = data.get("raw_updated")
        if raw_updated:
            from gui.components.tooltips import ToolTip
            try:
                from core.utils import format_dt_display # Try to see if there's a display format 
                exact_str = raw_updated.replace("T", " ").split(".")[0]
            except:
                exact_str = raw_updated
            ToolTip(self.time_lbl, f"Exact Date & Time: {exact_str}")

    def _bind_events(self):
        widgets = [self, self.fav_lbl, self.avatar, self.text_stack, self.service_lbl, self.login_lbl, self.badge_lbl, self.time_lbl]
        
        for w in widgets:
            w.bind("<Enter>", self._on_enter)
            w.bind("<Leave>", self._on_leave)
            w.bind("<Button-1>", self._on_click)
            w.bind("<Double-Button-1>", lambda e: self.on_double_click(self.entry_data['id']))
            w.bind("<Button-3>", lambda e: self.on_right_click(e, self.entry_data['id']))

    def _on_enter(self, event):
        self.hovered = True
        if not self.selected:
            self._set_bg(self.hover_bg)

    def _on_leave(self, event):
        self.hovered = False
        if not self.selected:
            self._set_bg(self.default_bg)

    def _on_click(self, event):
        self.on_click(self.entry_data['id'])

    def set_selected(self, is_selected):
        self.selected = is_selected
        if is_selected:
             self.config(highlightbackground=self.theme_colors['button_bg']) 
             self._set_bg(self.hover_bg) 
        else:
            self.config(highlightbackground=self.theme_colors['bg_card']) 
            self._set_bg(self.default_bg)

    def _set_bg(self, color):
        self.config(bg=color) 
        self.text_stack.config(bg=color)
        
        self.avatar.config_bg(color)
        
        for w in [self.fav_lbl, self.service_lbl, self.login_lbl, self.time_lbl, self.eye_btn]:
            w.config(bg=color)
    def update_data(self, new_data):
        """Update row content efficiently without recreation"""
        if self.entry_data == new_data:
            return 
            
        old_data = self.entry_data
        self.entry_data = new_data
        
        is_fav = new_data.get('favorite', False)
        if old_data.get('favorite') != is_fav:
            self.fav_lbl.config(text="⭐" if is_fav else "")
            
        if old_data.get('service') != new_data.get('service'):
            self.service_lbl.config(text=new_data.get('service', 'Unknown'))
            self.avatar.service_name = new_data.get('service', 'Unknown')
            self.avatar.render()
            
        if old_data.get('login') != new_data.get('login'):
            self.login_lbl.config(text=new_data.get('login', ''))
            self.password_raw = new_data.get('password', '')
            if self.is_revealed:
                self.is_revealed = False
                self.eye_btn.config(text="👁", fg=self.theme_colors['fg_secondary'])
                self.login_lbl.config(fg=self.theme_colors['fg_secondary'])
        
        if old_data.get('password') != new_data.get('password'):
             self.password_raw = new_data.get('password', '')
             
        if old_data.get('strength_text') != new_data.get('strength_text'):
             self.badge_lbl.config(text=new_data.get('strength_text', ''), bg=new_data.get('strength_color', '#95a5a6'))
             
        if old_data.get('updated') != new_data.get('updated'):
             self.time_lbl.config(text=new_data.get('updated', ''))


class VaultList(tk.Frame):
    def __init__(self, parent, theme_colors, on_select, on_double_click, on_right_click):
        super().__init__(parent, bg=theme_colors['bg'])
        self.theme_colors = theme_colors
        self.on_select = on_select
        self.on_double_click = on_double_click
        self.on_right_click = on_right_click
        
        self.rows = {} 
        self.selected_id = None
        
        self.canvas = tk.Canvas(self, bg=theme_colors['bg'], highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.scroll_frame = tk.Frame(self.canvas, bg=theme_colors['bg'])
        
        self.scroll_frame.bind(
            "<Configure>",
            self._on_frame_configure
        )
        
        self.item_id = self.canvas.create_window((0, 0), window=self.scroll_frame, anchor="nw", width=parent.winfo_width())
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        
        self.scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        
        self.canvas.bind("<Enter>", self._bind_mousewheel)
        self.canvas.bind("<Leave>", self._unbind_mousewheel)

    def _on_frame_configure(self, event):
        """Update scrollregion and toggle scrollbar"""
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self._check_scroll_needed()

    def _on_canvas_configure(self, event):
        """Resize row frame to match canvas width"""
        self.canvas.itemconfig(self.item_id, width=event.width)
        self._check_scroll_needed()

    def _check_scroll_needed(self):
        """Show/Hide scrollbar based on content height"""
        try:
            bbox = self.canvas.bbox("all")
            if not bbox: return
            
            scroll_height = bbox[3] - bbox[1]
            canvas_height = self.canvas.winfo_height()
            
            if scroll_height > canvas_height:
                self.scrollbar.pack(side="right", fill="y")
                self._scroll_enabled = True
            else:
                self.scrollbar.pack_forget()
                self._scroll_enabled = False
                self.canvas.yview_moveto(0)
        except Exception:
            pass

    def _bind_mousewheel(self, event):
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

    def _unbind_mousewheel(self, event):
        self.canvas.unbind_all("<MouseWheel>")

    def _on_mousewheel(self, event):
        try:
            if not getattr(self, '_scroll_enabled', True):
                return
            
            if not self.canvas.winfo_exists():
                 return
                 
            self.canvas.yview_scroll(int(-1*(event.delta/120)), "units")
        except tk.TclError:
            pass



    def render(self, entries):
        if not entries:
            for widget in self.scroll_frame.winfo_children():
                widget.destroy()
            self.rows.clear()
            
            tk.Label(
                self.scroll_frame, 
                text="No passwords yet. Click + Add Item to get started!", 
                font=("Segoe UI", 12), 
                fg=self.theme_colors['fg_secondary'],
                bg=self.theme_colors['bg_card']
            ).pack(pady=40)
            return

        current_ids = set(self.rows.keys())
        new_ids = {e['id'] for e in entries}
        
        to_remove = current_ids - new_ids
        for mid in to_remove:
            if mid in self.rows:
                self.rows[mid].destroy()
                del self.rows[mid]
            
        for widget in self.scroll_frame.winfo_children():
            widget.pack_forget()

        BATCH_SIZE = 20
        DELAY_MS = 10
        
        def process_batch(start_idx):
            end_idx = min(start_idx + BATCH_SIZE, len(entries))
            batch = entries[start_idx:end_idx]
            
            for entry in batch:
                eid = entry['id']
                if eid in self.rows:
                    row = self.rows[eid]
                    row.update_data(entry)
                else:
                    row = VaultRow(
                         self.scroll_frame, 
                         entry, 
                         self.theme_colors, 
                         self.handle_row_click,
                         self.on_double_click,
                         self.on_right_click
                     )
                    self.rows[eid] = row
                
                self.rows[eid].pack(fill="x", pady=0, padx=5)
            
            if end_idx < len(entries):
                self.after(DELAY_MS, lambda: process_batch(end_idx))
            else:
                 self._finalize_render()

        process_batch(0)

    def _finalize_render(self):
        if self.selected_id and self.selected_id in self.rows:
            self.rows[self.selected_id].set_selected(True)
        
        self._on_frame_configure(None)

    def handle_row_click(self, entry_id):
        if self.selected_id and self.selected_id in self.rows:
            self.rows[self.selected_id].set_selected(False)
            
        self.selected_id = entry_id
        
        if self.selected_id in self.rows:
            self.rows[self.selected_id].set_selected(True)
            self.on_select(entry_id) 

    def get_selected_id(self):
        return self.selected_id

    def see(self, entry_id):
        pass
