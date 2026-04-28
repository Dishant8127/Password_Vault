import tkinter as tk
from tkinter import ttk, font
from PIL import Image, ImageDraw, ImageFont, ImageTk
from gui.theme import get_theme_colors, get_theme
from gui.dpi_scaler import scale, scale_tuple
from core.crypto import decrypt_entry
from core.database import fetch_vault_entries_paged, count_vault_entries, fetch_entry_details
import time

# Optional decoy support
try:
    from core.decoy import safe_decrypt_fake
except ImportError:
    safe_decrypt_fake = None


_avatar_cache = {}

class ServiceAvatar(tk.Label):
    def __init__(self, parent, service_name, size=40, bg_color=None):
        super().__init__(parent, bg=bg_color, bd=0, padx=0, pady=0, highlightthickness=0)
        self.service_name = service_name
        self.size = scale(size)
        self.bg_color = bg_color 
        
        # Immediate Render (No pop-in)
        self.render()

    def render(self):
        if not self.winfo_exists(): return
        
        cache_key = f"{self.service_name}_{self.size}_{self.bg_color}"
        if cache_key in _avatar_cache:
            self.tk_img = _avatar_cache[cache_key]
            self.config(image=self.tk_img, bg=self.bg_color, width=0, height=0)
            return

        color = self._get_color(self.service_name)
        letter = self.service_name[0].upper() if self.service_name else "?"

        img = self._create_avatar(letter, color)
        self.tk_img = ImageTk.PhotoImage(img)
        _avatar_cache[cache_key] = self.tk_img
        
        if self.winfo_exists():
            self.config(image=self.tk_img, bg=self.bg_color, width=0, height=0)

    def _create_avatar(self, letter, color):
        res_scale = 2
        big = self.size * res_scale
        bg = self.bg_color if self.bg_color else "#1e1e1e"

        img = Image.new("RGBA", (big, big), (0,0,0,0))
        draw = ImageDraw.Draw(img)
        draw.ellipse((0, 0, big-1, big-1), fill=color)

        if not hasattr(ServiceAvatar, '_font_cache'):
            ServiceAvatar._font_cache = {}
        
        try:
            font_size = int(big * 0.52)
            if font_size not in ServiceAvatar._font_cache:
                for font_name in ["seguiemj.ttf", "segoeui.ttf", "arial.ttf"]:
                    try:
                        ServiceAvatar._font_cache[font_size] = ImageFont.truetype(font_name, font_size)
                        break
                    except:
                        continue
                if font_size not in ServiceAvatar._font_cache:
                    ServiceAvatar._font_cache[font_size] = ImageFont.load_default()
            
            avatar_font = ServiceAvatar._font_cache[font_size]
        except:
            avatar_font = ImageFont.load_default()

        bbox = draw.textbbox((0, 0), letter, font=avatar_font)
        w = bbox[2] - bbox[0]
        h = bbox[3] - bbox[1]

        draw.text(((big - w) / 2, (big - h) / 2), letter, fill="white", font=avatar_font)
        img = img.resize((self.size, self.size), Image.BICUBIC)
        
        final = Image.new("RGB", (self.size, self.size), bg)
        final.paste(img, (0, 0), img)
        return final

    def _get_color(self, text):
        colors = ["#e74c3c","#e67e22","#f1c40f","#2ecc71","#1abc9c","#3498db","#9b59b6","#34495e","#d35400","#c0392b","#27ae60","#2980b9","#8e44ad","#2c3e50"]
        hash_val = sum(ord(c) for c in text) if text else 0
        return colors[hash_val % len(colors)]

    def config_bg(self, color):
        if self.bg_color == color: return
        self.bg_color = color
        self.config(bg=color)
        self.render()


class VaultRow(tk.Frame):
    def __init__(self, parent, entry_data, theme_colors, on_select=None, on_double_click=None, on_right_click=None):
        row_height = scale(76)
        super().__init__(parent, bg=theme_colors['bg_card'], cursor="hand2", padx=scale(5), pady=scale(6), height=row_height)
        self.pack_propagate(False)
        
        self.entry_data = entry_data
        self.theme_colors = theme_colors
        self.on_click = on_select
        self.on_double_click = on_double_click
        self.on_right_click = on_right_click
        
        self.selected = False
        self.hovered = False
        self.is_revealed = False
        
        self.default_bg = theme_colors['bg_card']
        self.hover_bg = "#2a2a2a" if theme_colors.get('bg') == "#121212" else "#e2e8f0"
        self.config(highlightthickness=2, highlightbackground=theme_colors['bg_card'], bd=0)
        
        self._build_ui(entry_data)
        self._bind_events()

    def _build_ui(self, data):
        self.fav_lbl = tk.Label(self, text="", bg=self.default_bg, fg="#f1c40f", font=("Segoe UI Emoji", 12), width=3, anchor="center", cursor="hand2")
        self.fav_lbl.pack(side="left", padx=(0, scale(5)))
        
        self.avatar = ServiceAvatar(self, "Unknown", size=40, bg_color=self.default_bg)
        self.avatar.pack(side="left", padx=(0, scale(15)))
        
        text_stack = tk.Frame(self, bg=self.default_bg, cursor="hand2")
        text_stack.pack(side="left", fill="both", expand=True)
        self.text_stack = text_stack
        
        self.service_lbl = tk.Label(text_stack, text="...", font=("Segoe UI", 11, "bold"), bg=self.default_bg, fg=self.theme_colors['fg'], cursor="hand2", anchor="w")
        self.service_lbl.pack(side="top", fill="x")
        
        self.login_lbl = tk.Label(text_stack, text="", font=("Segoe UI", 9), bg=self.default_bg, fg=self.theme_colors['fg_secondary'], cursor="hand2", anchor="w")
        self.login_lbl.pack(side="top", fill="x")
        
        self.eye_btn = tk.Label(self, text="👁", font=("Segoe UI Emoji", 14), bg=self.default_bg, fg=self.theme_colors['fg_secondary'], cursor="hand2", padx=4, width=2)
        self.eye_btn.pack(side="right", padx=(scale(10), 0))
        
        self.badge_lbl = tk.Label(self, text="", bg=self.default_bg, fg="#ffffff", font=("Segoe UI", 8, "bold"), padx=scale(8), pady=scale(2), cursor="hand2")
        self.badge_lbl.pack(side="right", padx=(scale(15), 0))
        
        self.time_lbl = tk.Label(self, text="", font=("Segoe UI", 8), bg=self.default_bg, fg=self.theme_colors['fg_secondary'], cursor="hand2")
        self.time_lbl.pack(side="right", padx=(scale(15), 0))

        def toggle_reveal(e):
             if not self.entry_data or 'password' not in self.entry_data: return "break"
             self.is_revealed = not self.is_revealed
             if self.is_revealed:
                 self.eye_btn.config(text="🔒", fg=self.theme_colors['fg'])
                 self.login_lbl.config(text=self.entry_data.get('password'), fg=self.theme_colors['fg'])
             else:
                 self.eye_btn.config(text="👁", fg=self.theme_colors['fg_secondary'])
                 self.login_lbl.config(text=self.entry_data.get('login', ''), fg=self.theme_colors['fg_secondary'])
             return "break"
        self.eye_btn.bind("<Button-1>", toggle_reveal)
        if data: self.update_metadata(data)

    def update_metadata(self, data):
        self.entry_data = data 
        self.selected = False
        self.hovered = False
        self.is_revealed = False
        self.login_lbl.config(text="••••••••", fg=self.theme_colors['fg_secondary'])
        self.badge_lbl.config(text="", bg=self.default_bg)
        self.time_lbl.config(text="")
        self.eye_btn.config(text="👁", fg=self.theme_colors['fg_secondary'], bg=self.default_bg)
        self.config(highlightbackground=self.theme_colors['bg_card'])
        self._set_bg(self.default_bg)
        self.service_lbl.config(text=data.get('service', 'Unknown'))
        self.fav_lbl.config(text="⭐" if data.get('favorite') else "")
        self.avatar.service_name = data.get('service', 'Unknown')
        self.avatar.render()

    def update_details(self, details):
        if not details: return
        self.entry_data.update(details)
        
        # If the Decrypted service name is better than the metadata one, update it
        new_service = details.get('service')
        if new_service and (self.service_lbl.cget("text") in ["...", "Unknown", ""]):
            self.service_lbl.config(text=new_service)
            self.avatar.service_name = new_service
            self.avatar.render()

        if not self.is_revealed:
            self.login_lbl.config(text=details.get('login', ''), fg=self.theme_colors['fg_secondary'])
        self.badge_lbl.config(text=details.get('strength_text', ''), bg=details.get('strength_color', '#95a5a6'))
        self.time_lbl.config(text=details.get('updated', ''))

    def _bind_events(self):
        widgets = [self, self.fav_lbl, self.avatar, self.text_stack, self.service_lbl, self.login_lbl, self.badge_lbl, self.time_lbl]
        for w in widgets:
            w.bind("<Enter>", self._on_enter)
            w.bind("<Leave>", self._on_leave)
            w.bind("<Button-1>", self._on_click)
            w.bind("<Double-Button-1>", lambda e: self.on_double_click(self.entry_data['id']) if self.entry_data else None)
            w.bind("<Button-3>", lambda e: self.on_right_click(e, self.entry_data['id']) if self.entry_data else None)

    def _on_enter(self, event):
        self.hovered = True
        if not self.selected: self._set_bg(self.hover_bg)

    def _on_leave(self, event):
        self.hovered = False
        if not self.selected: self._set_bg(self.default_bg)

    def _on_click(self, event):
        if self.entry_data: self.on_click(self.entry_data['id'])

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


class VaultList(tk.Frame):
    def __init__(self, parent, theme_colors, fernet=None, fake_mode=False, on_select=None, on_double_click=None, on_right_click=None):
        super().__init__(parent, bg=theme_colors['bg'])
        self.theme_colors = theme_colors
        self.fernet = fernet
        self.fake_mode = fake_mode
        self.on_select = on_select
        self.on_double_click = on_double_click
        self.on_right_click = on_right_click
        
        self.search_query = None
        self.category = "All"
        self.filter_type = "all"
        self.total_count = 0
        self.selected_id = None
        
        self.top_index = 0
        self.visible_count = 0
        self.row_height = scale(76)
        
        self._metadata = [] 
        self._details_cache = {} 
        self._lazy_timer = None
        
        self.container = tk.Frame(self, bg=theme_colors['bg'])
        self.container.pack(side="left", fill="both", expand=True)
        
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self._on_scrollbar)
        self.scrollbar.pack(side="right", fill="y")
        
        self.row_pool = []
        self.container.bind("<Configure>", self._on_resize)
        
        self.bottom_spacer = tk.Frame(self.container, height=scale(80), bg=theme_colors['bg'])
        # Don't pack yet, will be packed dynamically at the bottom
        
        # Mousewheel
        self.container.bind("<Enter>", lambda e: self.bind_all("<MouseWheel>", self._on_mousewheel))
        self.container.bind("<Leave>", lambda e: self.unbind_all("<MouseWheel>"))

    def _on_resize(self, event):
        # Actual capacity of visible rows (ignoring buffer)
        self.fit_count = event.height // self.row_height
        new_visible = self.fit_count + 2
        if new_visible != self.visible_count:
            self.visible_count = new_visible
            self._adjust_pool()
            self._refresh_viewport()

    def _adjust_pool(self):
        while len(self.row_pool) < self.visible_count:
            row = VaultRow(self.container, None, self.theme_colors, on_select=self._handle_row_click, on_double_click=self.on_double_click, on_right_click=self.on_right_click)
            row.pack(fill="x", side="top", pady=0)
            self.row_pool.append(row)
        while len(self.row_pool) > self.visible_count:
            self.row_pool.pop().destroy()

    def refresh_data(self, search_query=None, category="All", filter_type="all"):
        self.search_query = search_query
        self.category = category
        self.filter_type = filter_type
        self._fetch_all_metadata()
        self.top_index = 0
        self._details_cache.clear()
        self._refresh_viewport()

    def _fetch_all_metadata(self):
        self.total_count = count_vault_entries(self.fake_mode, self.search_query, self.category, self.filter_type)
        rows = fetch_vault_entries_paged(self.fake_mode, limit=5000, offset=0, search_query=self.search_query, category=self.category, filter_type=self.filter_type)
        self._metadata = [{"id": r[0], "service": r[1], "favorite": False} for r in rows]

    def _refresh_viewport(self):
        if self._lazy_timer: self.after_cancel(self._lazy_timer)
        start = self.top_index / self.total_count if self.total_count > 1 else 0
        end = (self.top_index + self.visible_count) / self.total_count if self.total_count > 1 else 1
        self.scrollbar.set(start, end)

        # Show padding only if the last item is visible
        show_padding = False
        for i, row in enumerate(self.row_pool):
            idx = i + self.top_index
            if 0 <= idx < len(self._metadata):
                meta = self._metadata[idx]
                row.update_metadata(meta)
                row.set_selected(meta['id'] == self.selected_id)
                if meta['id'] in self._details_cache:
                    row.update_details(self._details_cache[meta['id']])
                row.pack(fill="x", side="top")
                if idx == self.total_count - 1:
                    show_padding = True
            else:
                row.pack_forget()
        
        if show_padding:
            # Re-pack at the very end of the top-packed items
            self.bottom_spacer.pack(side="top", fill="x", before=None)
        else:
            self.bottom_spacer.pack_forget()
            
        self._lazy_timer = self.after_idle(self._lazy_fetch_visible)

    def _lazy_fetch_visible(self):
        visible_ids = []
        for i in range(self.visible_count):
            idx = i + self.top_index
            if 0 <= idx < len(self._metadata):
                eid = self._metadata[idx]['id']
                if eid not in self._details_cache: visible_ids.append(eid)
        if not visible_ids: return

        from core.utils import mask_login, password_strength_score, get_strength_display, time_ago
        details = fetch_entry_details(visible_ids, self.fake_mode)
        for d in details:
            eid, updated_time, blob = d
            try:
                payload = safe_decrypt_fake(self.fernet, blob) if self.fake_mode else decrypt_entry(self.fernet, blob)
                score = password_strength_score(payload.get("password", ""))
                emoji, text = get_strength_display(score)
                info = {
                    "login": mask_login(payload.get("login", "")),
                    "password": payload.get("password", ""),
                    "service": payload.get("service", ""),
                    "strength_text": f"{emoji} {text} ({score}%)",
                    "strength_color": "#27ae60" if score >= 80 else "#f39c12" if score >= 50 else "#e74c3c",
                    "updated": time_ago(updated_time),
                    "favorite": payload.get("favorite", False)
                }
                self._details_cache[eid] = info
            except: pass
            
        for row in self.row_pool:
            if row.winfo_ismapped() and row.entry_data:
                eid = row.entry_data.get('id')
                if eid in self._details_cache:
                    row.update_details(self._details_cache[eid])
                    row.fav_lbl.config(text="⭐" if self._details_cache[eid]['favorite'] else "")

    def _on_scrollbar(self, action, *args):
        if action == "scroll":
            self.top_index += int(args[0]) * (self.visible_count if args[1] == "pages" else 1)
        elif action == "moveto":
            self.top_index = int(float(args[0]) * self.total_count)
        self._clamp_and_refresh()

    def _on_mousewheel(self, event):
        self.top_index += (-1 if event.delta > 0 else 1) * 3
        self._clamp_and_refresh()

    def _clamp_and_refresh(self):
        # We allow scrolling until the last item is properly visible
        # Using fit_count instead of visible_count (buffer) for clamping
        max_idx = max(0, self.total_count - getattr(self, 'fit_count', 1))
        self.top_index = max(0, min(self.top_index, max_idx))
        self._refresh_viewport()

    def _handle_row_click(self, entry_id):
        self.selected_id = entry_id
        for row in self.row_pool:
            row.set_selected(row.winfo_ismapped() and row.entry_data and row.entry_data.get('id') == entry_id)
        self.on_select(entry_id)

    def remove_entry(self, entry_id):
        self.refresh_data(self.search_query, self.category, self.filter_type)

    def get_selected_id(self): return self.selected_id
    def see(self, entry_id): pass
