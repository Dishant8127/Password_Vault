import tkinter as tk
from tkinter import ttk, font
import sqlite3
from datetime import datetime, timezone
from PIL import ImageTk

from core.database import fetch_deleted_entries, restore_entry_db, hard_delete_entry_db, fetch_entry_details
from core.crypto import decrypt_entry
from gui.components.vault_list import ServiceAvatar
from gui.modern_dialogs import ask_yesno, show_toast, show_error
from gui.components.buttons import StyledButton
from gui.theme import apply_title_bar_theme

try:
    from core.decoy import safe_decrypt_fake
except ImportError:
    safe_decrypt_fake = None

class RecycleBinScreen:
    """
    Recycle Bin UI showing soft-deleted passwords.
    Allows restoration or permanent deletion.
    """
    def __init__(self, root, fernet, theme_colors, fake_mode=False, controller=None, on_back=None):
        self.root = root
        self.theme_colors = theme_colors
        self.canvas = None
        self.rows = {}
        self.current_count = 0
        self.fernet = fernet
        self.fake_mode = fake_mode
        self.controller = controller
        self.on_back = on_back
        
        self.all_rows_data = []
        self.displayed_count = 0
        self.PAGE_SIZE = 20
        self._is_rendering = False
        
        self.root.configure(bg=self.theme_colors['bg_secondary'])
        
        # Detect theme from background color
        self._current_theme_name = "dark" if self.theme_colors.get('bg') in ["#1e1e1e", "#121212", "#181818"] else "light"


        self._setup_layout()
        self.refresh_list()

    def _setup_layout(self):
        style = ttk.Style()
        if self._current_theme_name == "dark":
            try:
                if "clam" in style.theme_names():
                    style.theme_use("clam")
            except:
                pass
            style.configure("Vertical.TScrollbar", background="#555555", troughcolor="#2a2a2a", bordercolor="#2a2a2a", arrowcolor="#e0e0e0", width=6, relief="flat")

        # Ensure root is configured for grid
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(1, weight=1)

        # -----------------------------------------------------
        # COMPACT HEADER (FIXED TOP)
        # -----------------------------------------------------
        header_container = tk.Frame(self.root, bg=self.theme_colors['bg_secondary'])
        header_container.grid(row=0, column=0, sticky="ew", padx=40, pady=(30, 0))

        # Row 1: Title and Empty Button
        title_row = tk.Frame(header_container, bg=self.theme_colors['bg_secondary'])
        title_row.pack(fill="x")

        title_group = tk.Frame(title_row, bg=self.theme_colors['bg_secondary'])
        title_group.pack(side="left")
        
        tk.Label(
            title_group, text="🗑️", 
            font=("Segoe UI", 24),
            bg=self.theme_colors['bg_secondary'], fg="#e74c3c"
        ).pack(side="left", padx=(0, 10))
        
        tk.Label(
            title_group, text="Recycle Bin", 
            font=("Segoe UI", 22, "bold"),
            bg=self.theme_colors['bg_secondary'], fg=self.theme_colors['fg']
        ).pack(side="left")

        from gui.components.buttons import ModernButton
        self.empty_btn = ModernButton(
            title_row, text="Empty Recycle Bin", 
            command=self.empty_bin,
            bg_color="#e74c3c", hover_color="#c0392b",
            width=180, height=40
        )
        self.empty_btn.pack(side="right")

        # Row 2: Description
        tk.Label(
            header_container,
            text="Deleted passwords reside here until permanently removed.",
            font=("Segoe UI", 10),
            bg=self.theme_colors['bg_secondary'], fg=self.theme_colors['fg_secondary']
        ).pack(anchor="nw", pady=(2, 15))

        # -----------------------------------------------------
        # LIST AREA (EXPANDING)
        # -----------------------------------------------------
        list_container = tk.Frame(
            self.root, bg=self.theme_colors['bg_card'], 
            highlightthickness=1, highlightbackground=self.theme_colors['border']
        )
        list_container.grid(row=1, column=0, sticky="nsew", padx=40, pady=(0, 30))

        self.canvas = tk.Canvas(list_container, bg=self.theme_colors['bg_card'], highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(list_container, orient="vertical", command=self.canvas.yview)
        
        # Internal scroll frame
        self.scroll_frame = tk.Frame(self.canvas, bg=self.theme_colors['bg_card'])
        self.window_id = self.canvas.create_window((0, 0), window=self.scroll_frame, anchor="nw")

        # Sync width and scrollregion
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.scroll_frame.bind("<Configure>", self._on_frame_configure)

        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        
        # Localized scroll binding with boundary protection
        def _on_mousewheel(event):
            # 1. Total Content Check: If all items fit, ignore the wheel
            v_start, v_end = self.canvas.yview()
            if v_start <= 0.0 and v_end >= 1.0:
                return
            
            # 2. Top-Clamp: If we are at the top, ignore "Up" scroll
            delta = event.delta
            if delta > 0 and v_start <= 0.0:
                return
                
            # 3. Bottom-Clamp: If we are at the bottom, ignore "Down" scroll
            if delta < 0 and v_end >= 1.0:
                return

            # Apply scroll
            self.canvas.yview_scroll(int(-1*(delta/120)), "units")
        
        self.canvas.bind("<Enter>", lambda e: self.canvas.bind_all("<MouseWheel>", _on_mousewheel))
        self.canvas.bind("<Leave>", lambda e: self.canvas.unbind_all("<MouseWheel>"))
        self.canvas.bind("<MouseWheel>", lambda e: self.root.after(50, self._check_infinite_scroll), add="+")

        self.scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)

    def _on_canvas_configure(self, event):
        # Match inner frame width to canvas
        self.canvas.itemconfig(self.window_id, width=event.width)

    def _on_frame_configure(self, event):
        # Update scroll region only to content size
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def refresh_list(self):
        # Reset scroll on refresh to prevent jumps
        try:
            self.canvas.yview_moveto(0)
        except:
            pass

        for child in self.scroll_frame.winfo_children():
            child.destroy()
        self.rows = {}
        self.all_rows_data = fetch_deleted_entries(fake=self.fake_mode)
        self.displayed_count = 0
        self._is_rendering = False
        
        self.current_count = len(self.all_rows_data) if self.all_rows_data else 0
        if self.current_count == 0:
            self.empty_btn.set_state("disabled")
            
            emp = tk.Label(
                self.canvas,
                text="🗑️\nRecycle Bin is Empty",
                font=("Segoe UI", 16, "bold"),
                bg=self.theme_colors['bg_card'],
                fg="#555555"
            )
            emp.place(relx=0.5, rely=0.4, anchor="center")
            
            # Keep track so we can remove it later
            if not hasattr(self, '_empty_lbl'):
                self._empty_lbl = emp
            else:
                self._empty_lbl.destroy()
                self._empty_lbl = emp
            return

        if hasattr(self, '_empty_lbl') and self._empty_lbl.winfo_exists():
            self._empty_lbl.destroy()
        self.empty_btn.config_text(f"Empty Recycle Bin ({self.current_count})")
        self.empty_btn.set_state("normal")
        
        self._render_next_page()

    def _check_infinite_scroll(self):
        """Load more entries if we are near the bottom of the list"""
        if self._is_rendering or self.displayed_count >= self.current_count:
             return
             
        y1, y2 = self.canvas.yview()
        if y2 > 0.8: # Load more when 80% through current view
            self._render_next_page()

    def _render_next_page(self):
        if self._is_rendering:
            return
            
        start_idx = self.displayed_count
        if start_idx >= len(self.all_rows_data):
            return
            
        self._is_rendering = True
        end_idx = min(start_idx + self.PAGE_SIZE, len(self.all_rows_data))
        batch = self.all_rows_data[start_idx:end_idx]
        
        # Prepare IDs for fetching details
        batch_ids = [r[0] for r in batch]
        # Fetch the heavy blobs ONLY for this page
        detailed_rows = fetch_entry_details(batch_ids, fake=self.fake_mode)
        # Create a lookup for data consistency
        details_lookup = {r[0]: (r[1], r[2]) for r in detailed_rows}
        
        # Incremental sub-batch during the process for better frame rate
        SUB_BATCH_SIZE = 20
        
        def process_sub_batch(s_idx):
            if not self.canvas.winfo_exists(): return
            
            sub_end = min(s_idx + SUB_BATCH_SIZE, len(batch))
            sub_batch = batch[s_idx:sub_end]
            
            for id_, service_name in sub_batch:
                # Get the detailed info for this ID
                updated_at_raw, blob = details_lookup.get(id_, (None, None))
                if not blob: continue

                try:
                    payload = (
                        safe_decrypt_fake(self.fernet, blob)
                        if self.fake_mode and safe_decrypt_fake
                        else decrypt_entry(self.fernet, blob)
                    )
                except Exception:
                    continue

                service = payload.get("service", "Unknown")
                login = payload.get("login", "")
                
                deleted_date_str = "Deleted recently"
                warning_str = ""
                if updated_at_raw and updated_at_raw != "—":
                    try:
                        from datetime import datetime, timezone
                        dt = datetime.fromisoformat(updated_at_raw.replace("Z", "+00:00"))
                        deleted_date_str = f"Deleted: {dt.strftime('%B %d, %Y')}"
                        
                        now = datetime.now(timezone.utc)
                        delta = now - dt
                        days_passed = delta.days
                        days_left = max(0, 30 - days_passed)
                        if days_left <= 5:
                            warning_str = f"⚠️ Will be permanently deleted in {days_left} days"
                        else:
                            warning_str = f"Will be permanently deleted in {days_left} days"
                    except:
                        pass

                # Render Row
                row = tk.Frame(self.scroll_frame, bg=self.theme_colors['bg_card'], highlightthickness=1, highlightbackground=self.theme_colors['border'])
                row.pack(fill="x", pady=(0, 12), padx=12, ipady=4)
                self.rows[id_] = row
                
                hover_bg = "#2a2a2a" if self._current_theme_name == "dark" else "#f0f0f0"
                border_hover = "#444444" if self._current_theme_name == "dark" else "#cccccc"
                
                def set_row_bg(target_row, color, border_color):
                    target_row.config(bg=color, highlightbackground=border_color)
                    stack = [target_row]
                    while stack:
                        w = stack.pop()
                        if isinstance(w, tk.Button):
                            continue
                        try:
                            w.config(bg=color)
                        except:
                            pass
                        stack.extend(w.winfo_children())
                    # specific reset for avatar
                    for child in target_row.winfo_children():
                        if isinstance(child, tk.Frame):
                             for sub in child.winfo_children():
                                 if isinstance(sub, ServiceAvatar):
                                      sub.config_bg(color)

                def on_enter(e, r=row, hb=hover_bg, bh=border_hover): set_row_bg(r, hb, bh)
                def on_leave(e, r=row, nc=self.theme_colors['bg_card'], nb=self.theme_colors['border']): set_row_bg(r, nc, nb)
                
                row.bind("<Enter>", on_enter)
                row.bind("<Leave>", on_leave)

                info_frame = tk.Frame(row, bg=self.theme_colors['bg_card'])
                info_frame.pack(side="left", fill="y", padx=12, pady=6)
                info_frame.bind("<Enter>", on_enter)
                info_frame.bind("<Leave>", on_leave)
                
                avatar = ServiceAvatar(info_frame, service, size=32, bg_color=self.theme_colors['bg_card'])
                avatar.pack(side="left", padx=(0, 12))

                text_frame = tk.Frame(info_frame, bg=self.theme_colors['bg_card'])
                text_frame.pack(side="left")
                text_frame.bind("<Enter>", on_enter)
                text_frame.bind("<Leave>", on_leave)

                tk.Label(
                    text_frame, text=service, font=("Segoe UI", 12, "bold"), 
                    bg=self.theme_colors['bg_card'], fg=self.theme_colors['fg']
                ).pack(anchor="w")
                
                if login:
                    tk.Label(
                        text_frame, text=login, font=("Segoe UI", 10), 
                        bg=self.theme_colors['bg_card'], fg=self.theme_colors['fg_secondary']
                    ).pack(anchor="w")
                    
                date_frame = tk.Frame(text_frame, bg=self.theme_colors['bg_card'])
                date_frame.pack(anchor="w", pady=(4, 0))
                date_frame.bind("<Enter>", on_enter)
                date_frame.bind("<Leave>", on_leave)
                
                tk.Label(
                    date_frame, text=deleted_date_str, font=("Segoe UI", 9), 
                    bg=self.theme_colors['bg_card'], fg=self.theme_colors['fg_secondary']
                ).pack(side="left")
                
                if warning_str:
                    tk.Label(
                        date_frame, text=f"  •  {warning_str}", font=("Segoe UI", 9), 
                        bg=self.theme_colors['bg_card'], fg="#e67e22" if "⚠️" in warning_str else self.theme_colors['fg_secondary']
                    ).pack(side="left")

                actions_frame = tk.Frame(row, bg=self.theme_colors['bg_card'])
                actions_frame.pack(side="right", fill="y", padx=12, pady=10)
                actions_frame.bind("<Enter>", on_enter)
                actions_frame.bind("<Leave>", on_leave)
                
                from gui.components.buttons import ModernButton
                ModernButton(
                    actions_frame, text="♻ Restore",
                    command=lambda eid=id_: self.restore_item(eid),
                    bg_color="#10b981", hover_color="#059669",
                    width=105, height=34
                ).pack(side="left", padx=5)

                ModernButton(
                    actions_frame, text="🗑 Permanent Delete",
                    command=lambda eid=id_, svc=service: self.hard_delete_item(eid, svc),
                    bg_color="#ef4444", hover_color="#dc2626",
                    width=168, height=34
                ).pack(side="left")
                
            if sub_end < len(batch):
                # Small yield
                self.root.after(1, lambda: process_sub_batch(sub_end))
            else:
                self.displayed_count = end_idx
                self._is_rendering = False
                self.canvas.update_idletasks()
                self._on_frame_configure(None)
                
                # Check if we should load another page if it's still not enough to fill screen
                self.root.after(100, self._check_infinite_scroll)

        process_sub_batch(0)

    def remove_item_ui(self, entry_id):
        """Surgically remove an item's row from the UI instantly"""
        if entry_id in self.rows:
            self.rows[entry_id].destroy()
            del self.rows[entry_id]
            self.current_count = max(0, self.current_count - 1)
            
            # Update Button Text
            if self.current_count == 0:
                self.empty_btn.config_text("Empty Recycle Bin")
                self.empty_btn.set_state("disabled")
                
                # Show Empty State
                emp = tk.Label(
                    self.canvas,
                    text="🗑️\nRecycle Bin is Empty",
                    font=("Segoe UI", 16, "bold"),
                    bg=self.theme_colors['bg_card'],
                    fg="#555555"
                )
                emp.place(relx=0.5, rely=0.4, anchor="center")
                self._empty_lbl = emp
            else:
                self.empty_btn.config_text(f"Empty Recycle Bin ({self.current_count})")
            
            # Recalculate scroll
            self._on_frame_configure(None)

    def restore_item(self, entry_id):
        restore_entry_db(entry_id, fake=self.fake_mode)
        if self.controller:
            self.controller.data_stale = True
        show_toast(self.root, "Entry Restored!", "success", 2000)
        self.remove_item_ui(entry_id)

    def hard_delete_item(self, entry_id, service_name):
        confirm = ask_yesno(
            self.root, 
            "Permanent Delete", 
            f"Are you sure you want to permanently delete {service_name}?\n\nThis cannot be undone."
        )
        if confirm:
            hard_delete_entry_db(entry_id, fake=self.fake_mode)
            show_toast(self.root, "Permanently Deleted", "success", 2000)
            self.remove_item_ui(entry_id)

    def empty_bin(self):
        rows = fetch_deleted_entries(fake=self.fake_mode)
        if not rows: return
        count = len(rows)
        
        dlg = tk.Toplevel(self.root)
        dlg.withdraw()
        dlg.title("Empty Recycle Bin")
        dlg.minsize(360, 180)
        dlg.resizable(False, False)
        dlg.configure(bg=self.theme_colors['bg_secondary'])
        
        dlg.transient(self.root)
        dlg.grab_set()
        
        dlg.geometry("+%d+%d" % (
            self.root.winfo_rootx() + (self.root.winfo_width() / 2) - 180,
            self.root.winfo_rooty() + (self.root.winfo_height() / 2) - 90
        ))
        
        tk.Label(
            dlg, text="🗑️ Empty Recycle Bin", font=("Segoe UI", 14, "bold"),
            bg=self.theme_colors['bg_secondary'], fg="#e74c3c"
        ).pack(pady=(20, 10))
        
        tk.Label(
            dlg, text=f"Are you sure? This will permanently delete\nall {count} passwords. This cannot be undone.",
            font=("Segoe UI", 10), justify="center",
            bg=self.theme_colors['bg_secondary'], fg=self.theme_colors['fg']
        ).pack(pady=(0, 20))
        
        btn_frame = tk.Frame(dlg, bg=self.theme_colors['bg_secondary'])
        btn_frame.pack(fill="x", padx=20, pady=(0, 20))
        
        result = [False]
        def on_yes():
            result[0] = True
            dlg.destroy()
            
        def on_no():
            dlg.destroy()
            
        from gui.components.buttons import ModernButton
        ModernButton(
            btn_frame, text="Cancel",
            command=on_no,
            bg_color="#333333" if self._current_theme_name == "dark" else "#e2e6ea",
            hover_color="#4d4d4d" if self._current_theme_name == "dark" else "#dae0e5",
            fg_color=self.theme_colors['fg'],
            width=120, height=45
        ).pack(side="left", expand=True)
        
        ModernButton(
            btn_frame, text="Yes, Empty All",
            command=on_yes,
            bg_color="#e74c3c", hover_color="#c0392b",
            width=160, height=45
        ).pack(side="right", expand=True)
        
        dlg.update()
        apply_title_bar_theme(dlg, self._current_theme_name == "dark")
        dlg.deiconify()
        self.root.wait_window(dlg)

        if result[0]:
            for id_, _ in rows:
                hard_delete_entry_db(id_, fake=self.fake_mode)
            show_toast(self.root, "Recycle Bin Emptied", "success", 3000)
            self.refresh_list()
