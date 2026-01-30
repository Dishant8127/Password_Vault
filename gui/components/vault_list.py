import tkinter as tk
from tkinter import ttk, font
from gui.theme import get_theme_colors

class ServiceAvatar(tk.Canvas):
    def __init__(self, parent, service_name, size=40, bg_color=None):
        super().__init__(parent, width=size, height=size, bg=bg_color, highlightthickness=0)
        self.service_name = service_name
        self.size = size
        self.default_bg = bg_color # To match row background
        
        self.render()

    def render(self):
        self.delete("all")
        
        # 1. Generate consistent color from service name
        color = self._get_color(self.service_name)
        
        # 2. Draw Circle
        padding = 2
        self.create_oval(
            padding, padding, self.size-padding, self.size-padding,
            fill=color,
            outline=color
        )
        
        # 3. Draw Letter
        letter = self.service_name[0].upper() if self.service_name else "?"
        self.create_text(
            self.size/2,
            self.size/2,
            text=letter,
            fill="white",
            font=("Segoe UI", int(self.size/2.2), "bold")
        )

    def _get_color(self, text):
        """Generate consistent color hash"""
        if not text: return "#95a5a6"
        
        colors = [
            "#e74c3c", "#e67e22", "#f1c40f", "#2ecc71", "#1abc9c", 
            "#3498db", "#9b59b6", "#34495e", "#d35400", "#c0392b",
            "#27ae60", "#2980b9", "#8e44ad", "#2c3e50"
        ]
        
        # Simple hash
        hash_val = sum(ord(c) for c in text)
        return colors[hash_val % len(colors)]
    
    def config_bg(self, color):
        self.configure(bg=color)


class VaultRow(tk.Frame):
    def __init__(self, parent, entry_data, theme_colors, on_click, on_double_click, on_right_click):
        super().__init__(parent, bg=theme_colors['bg_card'], cursor="hand2")
        self.entry_data = entry_data
        self.theme_colors = theme_colors
        self.on_click = on_click
        self.on_double_click = on_double_click
        self.on_right_click = on_right_click
        
        self.selected = False
        self.hovered = False
        
        # Determine background color based on logic
        self.default_bg = theme_colors['bg_card']
        self.hover_bg = theme_colors['bg_secondary']
        
        # Configure frame
        self.config(highlightbackground=theme_colors['border'], highlightthickness=0, bd=0)
        
        # Inner layout
        self.inner = tk.Frame(self, bg=self.default_bg, padx=10, pady=12, cursor="hand2")
        self.inner.pack(fill="both", expand=True, padx=2, pady=1) 
        
        self._build_ui(entry_data)
        self._bind_events()

    def _build_ui(self, data):
        # 1. Fav Icon (Leftmost)
        # Fixed width to ensure perfect alignment between favorites and non-favorites
        fav_text = "⭐" if data.get('favorite') else ""
        self.fav_lbl = tk.Label(
            self.inner, 
            text=fav_text, 
            bg=self.default_bg, 
            fg="#f1c40f", 
            font=("Segoe UI Emoji", 12), 
            width=3, # Fixed char width to reserve space
            anchor="center",
            cursor="hand2"
        )
        self.fav_lbl.pack(side="left", padx=(0, 5))
        
        # 2. Service Avatar
        self.avatar = ServiceAvatar(self.inner, data.get('service', 'Unknown'), size=40, bg_color=self.default_bg)
        self.avatar.pack(side="left", padx=(0, 15))
        
        # 3. Text Stack (Service + Login)
        text_stack = tk.Frame(self.inner, bg=self.default_bg, cursor="hand2")
        text_stack.pack(side="left", fill="both", expand=True)
        self.text_stack = text_stack
        
        # Service Name
        service_font = font.Font(family="Segoe UI", size=11, weight="bold")
        self.service_lbl = tk.Label(text_stack, text=data.get('service', 'Unknown'), font=service_font, bg=self.default_bg, fg=self.theme_colors['fg'], cursor="hand2", anchor="w")
        self.service_lbl.pack(side="top", fill="x")
        
        # Login
        self.login_lbl = tk.Label(text_stack, text=data.get('login', ''), font=("Segoe UI", 9), bg=self.default_bg, fg=self.theme_colors['fg_secondary'], cursor="hand2", anchor="w")
        self.login_lbl.pack(side="top", fill="x")
        
        # 4. Strength Badge (Moved to Right)
        # Replacing Strength Badge position or just adding Eye next to it?
        # User wants "Click to reveal". Let's place Eye before badge? Or replace Badge?
        # User request hierarchy says badge is important. 
        # Let's put Eye between Text Stack and Badge.
        
        # Eye Reveal Button
        self.is_revealed = False
        self.password_raw = data.get('password', '')
        
        self.eye_btn = tk.Label(
            self.inner,
            text="👁",
            font=("Segoe UI Emoji", 12),
            bg=self.default_bg,
            fg=self.theme_colors['fg_secondary'],
            cursor="hand2"
        )
        self.eye_btn.pack(side="right", padx=(10, 0))
        
        # Bind Eye Click
        def toggle_reveal(e):
             # Prevent row click from firing
             # e.widget.focus_set() # Maybe?
             self.is_revealed = not self.is_revealed
             if self.is_revealed:
                 self.eye_btn.config(text="🔒", fg=self.theme_colors['fg'])
                 # Show password in toast or tooltip? Or replace Login?
                 # "Click to reveal password". 
                 # Let's show it in a ToolTip-like bubble or just replace the login text temporarily?
                 # Replacing login text is standard "Quick Peek".
                 self.login_lbl.config(text=self.password_raw, fg=self.theme_colors['fg'])
             else:
                 self.eye_btn.config(text="👁", fg=self.theme_colors['fg_secondary'])
                 self.login_lbl.config(text=data.get('login', ''), fg=self.theme_colors['fg_secondary'])
                 
             return "break" # Stop propagation
             
        self.eye_btn.bind("<Button-1>", toggle_reveal)

        strength_text = data.get('strength_text', 'UNKNOWN') # Case preserved for emoji
        strength_color = data.get('strength_color', '#95a5a6')
        
        self.badge_lbl = tk.Label(
            self.inner,
            text=strength_text,
            bg=strength_color,
            fg="#ffffff", 
            font=("Segoe UI", 8, "bold"),
            padx=8, 
            pady=2, 
            cursor="hand2"
        )
        self.badge_lbl.pack(side="right", padx=(15, 0))
        # Store badge color
        self.badge_bg = strength_color
        
        # 5. Updated Time
        self.time_lbl = tk.Label(self.inner, text=data.get('updated', ''), font=("Segoe UI", 9), bg=self.default_bg, fg=self.theme_colors['fg_secondary'], cursor="hand2")
        self.time_lbl.pack(side="right", padx=(15, 0))

    def _bind_events(self):
        # Bind events recursively to all children to ensure click works everywhere
        widgets = [self, self.inner, self.fav_lbl, self.avatar, self.text_stack, self.service_lbl, self.login_lbl, self.badge_lbl, self.time_lbl]
        
        for w in widgets:
            w.bind("<Enter>", self._on_enter)
            w.bind("<Leave>", self._on_leave)
            w.bind("<Button-1>", self._on_click)
            w.bind("<Double-Button-1>", lambda e: self.on_double_click(self.entry_data['id']))
            w.bind("<Button-3>", lambda e: self.on_right_click(e, self.entry_data['id']))
            
        # Bind canvas specifically (it might need its own bindings sometimes)
        self.avatar.bind("<Button-1>", self._on_click)
        self.avatar.bind("<Double-Button-1>", lambda e: self.on_double_click(self.entry_data['id']))
        self.avatar.bind("<Button-3>", lambda e: self.on_right_click(e, self.entry_data['id']))

    def _on_enter(self, event):
        self.hovered = True
        if not self.selected:
            # Use 'hover_bg' which maps to bg_secondary (slightly lighter in dark mode)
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
            # Selected State
             self.config(bg=self.theme_colors['button_bg']) # Border becomes blue
             self.inner.config(padx=1, pady=1) 
             self._set_bg(self.hover_bg) 
        else:
            # Normal State
            self.config(bg=self.theme_colors['bg_card'])
            self.inner.config(padx=10, pady=12)
            self._set_bg(self.default_bg)

    def _set_bg(self, color):
        self.inner.config(bg=color)
        self.text_stack.config(bg=color)
        self.avatar.config_bg(color) 
        
        for w in [self.fav_lbl, self.service_lbl, self.login_lbl, self.time_lbl, self.eye_btn]:
            w.config(bg=color)
    def update_data(self, new_data):
        """Update row content efficiently without recreation"""
        if self.entry_data == new_data:
            return # No changes
            
        old_data = self.entry_data
        self.entry_data = new_data
        
        # 1. Fav Icon
        is_fav = new_data.get('favorite', False)
        if old_data.get('favorite') != is_fav:
            self.fav_lbl.config(text="⭐" if is_fav else "")
            
        # 2. Service & Login
        if old_data.get('service') != new_data.get('service'):
            self.service_lbl.config(text=new_data.get('service', 'Unknown'))
            # Regenerate avatar color if service name changed
            self.avatar.service_name = new_data.get('service', 'Unknown')
            self.avatar.render()
            
        if old_data.get('login') != new_data.get('login'):
            # Only update if not currently revealed or just reset it
            self.login_lbl.config(text=new_data.get('login', ''))
            self.password_raw = new_data.get('password', '')
            if self.is_revealed:
                # If revealed, update the revealed text too? 
                # Or just reset to hidden for security on update
                self.is_revealed = False
                self.eye_btn.config(text="👁", fg=self.theme_colors['fg_secondary'])
                self.login_lbl.config(fg=self.theme_colors['fg_secondary'])
        
        # 3. Password / Eye
        if old_data.get('password') != new_data.get('password'):
             self.password_raw = new_data.get('password', '')
             
        # 4. Strength Badge
        if old_data.get('strength_text') != new_data.get('strength_text'):
             self.badge_lbl.config(text=new_data.get('strength_text', ''), bg=new_data.get('strength_color', '#95a5a6'))
             
        # 5. Time
        if old_data.get('updated') != new_data.get('updated'):
             self.time_lbl.config(text=new_data.get('updated', ''))


class VaultList(tk.Frame):
    def __init__(self, parent, theme_colors, on_select, on_double_click, on_right_click):
        super().__init__(parent, bg=theme_colors['bg'])
        self.theme_colors = theme_colors
        self.on_select = on_select
        self.on_double_click = on_double_click
        self.on_right_click = on_right_click
        
        self.rows = {} # id -> VaultRow
        self.selected_id = None
        
        # Scrollable Canvas setup
        self.canvas = tk.Canvas(self, bg=theme_colors['bg'], highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.scroll_frame = tk.Frame(self.canvas, bg=theme_colors['bg'])
        
        self.scroll_frame.bind(
            "<Configure>",
            self._on_frame_configure
        )
        
        self.item_id = self.canvas.create_window((0, 0), window=self.scroll_frame, anchor="nw", width=parent.winfo_width())
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        
        # Pack
        self.scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        
        # Resize listener to adjust rows width
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        
        # Scoped Mousewheel (Only when hovering)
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
                # Reset view to top if content fits
                self.canvas.yview_moveto(0)
        except Exception:
            pass

    def _bind_mousewheel(self, event):
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

    def _unbind_mousewheel(self, event):
        self.canvas.unbind_all("<MouseWheel>")

    def _on_mousewheel(self, event):
        if not getattr(self, '_scroll_enabled', True):
            return
        self.canvas.yview_scroll(int(-1*(event.delta/120)), "units")

    def render(self, entries):
        # Smart Rendering (Diff) to prevent flickering
        
        if not entries:
            # Clear all
            for widget in self.scroll_frame.winfo_children():
                widget.destroy()
            self.rows.clear()
            
            tk.Label(
                self.scroll_frame, 
                text="No passwords found", 
                font=("Segoe UI", 12), 
                fg=self.theme_colors['fg_secondary'],
                bg=self.theme_colors['bg']
            ).pack(pady=40)
            return

        # 1. Identify IDs
        current_ids = set(self.rows.keys())
        new_ids = {e['id'] for e in entries}
        
        # 2. Remove deleted rows
        to_remove = current_ids - new_ids
        for mid in to_remove:
            self.rows[mid].destroy()
            del self.rows[mid]
            
        # 3. Update existing or Create new
        # We must repack ALL rows to ensure correct sort order
        # So we unpack all first? Or just pack in order. 
        # Pack order determines display order.
        
        for widget in self.scroll_frame.winfo_children():
            widget.pack_forget()
            
        for entry in entries:
            eid = entry['id']
            if eid in self.rows:
                # Update
                row = self.rows[eid]
                row.update_data(entry)
            else:
                # Create
                row = VaultRow(
                     self.scroll_frame, 
                     entry, 
                     self.theme_colors, 
                     self.handle_row_click,
                     self.on_double_click,
                     self.on_right_click
                 )
                self.rows[eid] = row
            
            # Pack in order
            self.rows[eid].pack(fill="x", pady=2, padx=5)
        
        # Restore selection highlight
        if self.selected_id and self.selected_id in self.rows:
            self.rows[self.selected_id].set_selected(True)

    def handle_row_click(self, entry_id):
        # Deselect old
        if self.selected_id and self.selected_id in self.rows:
            self.rows[self.selected_id].set_selected(False)
            
        self.selected_id = entry_id
        
        # Select new
        if self.selected_id in self.rows:
            self.rows[self.selected_id].set_selected(True)
            self.on_select(entry_id) # Callback to controller

    def get_selected_id(self):
        return self.selected_id

    def see(self, entry_id):
        # Scroll to item (Complex calc, skipping for MVP)
        pass
