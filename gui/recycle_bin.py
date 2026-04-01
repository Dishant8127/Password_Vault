import tkinter as tk
from tkinter import ttk, font
import sqlite3
from datetime import datetime, timezone
from PIL import ImageTk

from core.database import fetch_deleted_entries, restore_entry_db, hard_delete_entry_db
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
        self.fernet = fernet
        self.theme_colors = theme_colors
        self.fake_mode = fake_mode
        self.controller = controller
        self.on_back = on_back

        self.root.configure(bg=self.theme_colors['bg_secondary'])

        self._current_theme_name = "dark" if self.theme_colors.get('bg') in ["#1e1e1e", "#121212"] else "light"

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

        header_frame = tk.Frame(self.root, bg=self.theme_colors['bg_secondary'])
        header_frame.pack(fill="x", padx=40, pady=(40, 20))

        title_font = font.Font(family="Segoe UI", size=28, weight="bold")
        title_top = tk.Frame(header_frame, bg=self.theme_colors['bg_secondary'])
        title_top.pack(side="left")
        
        tk.Label(
            title_top, 
            text="🗑️", 
            font=title_font,
            bg=self.theme_colors['bg_secondary'], 
            fg="#e74c3c"
        ).pack(side="left", padx=(0, 10))
        
        tk.Label(
            title_top, 
            text="Recycle Bin", 
            font=title_font,
            bg=self.theme_colors['bg_secondary'], 
            fg=self.theme_colors['fg']
        ).pack(side="left")

        from gui.components.buttons import ModernButton
        self.empty_btn = ModernButton(
            header_frame, 
            text="Empty Recycle Bin", 
            command=self.empty_bin,
            bg_color="#e74c3c",
            hover_color="#c0392b",
            width=200,
            height=45
        )
        self.empty_btn.pack(side="right")

        tk.Label(
            header_frame,
            text="Deleted passwords reside here until permanently removed.",
            font=("Segoe UI", 11),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg_secondary']
        ).pack(side="left", padx=20, pady=10)

        list_container = tk.Frame(
            self.root, 
            bg=self.theme_colors['bg_card'], 
            highlightthickness=1, 
            highlightbackground=self.theme_colors['border']
        )
        list_container.pack(fill="both", expand=True, padx=40, pady=(0, 40))

        self.canvas = tk.Canvas(list_container, bg=self.theme_colors['bg_card'], highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(list_container, orient="vertical", command=self.canvas.yview)
        self.scroll_frame = tk.Frame(self.canvas, bg=self.theme_colors['bg_card'])

        self.scroll_frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        )

        self.window_id = self.canvas.create_window((0, 0), window=self.scroll_frame, anchor="nw")
        
        self.canvas.bind(
            "<Configure>",
            lambda e: self.canvas.itemconfig(self.window_id, width=e.width)
        )

        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        
        def _on_mousewheel(event):
            try:
                self.canvas.yview_scroll(int(-1*(event.delta/120)), "units")
            except:
                pass
        self.canvas.bind_all("<MouseWheel>", _on_mousewheel)

        self.scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)

    def refresh_list(self):
        for child in self.scroll_frame.winfo_children():
            child.destroy()

        rows = fetch_deleted_entries(fake=self.fake_mode)
        
        count = len(rows) if rows else 0
        if count == 0:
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
            
        self.empty_btn.config_text(f"Empty Recycle Bin ({count})")
        self.empty_btn.set_state("normal")
        
        for id_, updated_at_raw, blob in rows:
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

            row = tk.Frame(self.scroll_frame, bg=self.theme_colors['bg_card'], highlightthickness=1, highlightbackground=self.theme_colors['border'])
            row.pack(fill="x", pady=6, padx=12, ipady=4)
            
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
                bg_color="#27ae60", hover_color="#219150",
                width=100, height=36
            ).pack(side="left", padx=(0, 10))

            ModernButton(
                actions_frame, text="🗑 Permanent Delete",
                command=lambda eid=id_, svc=service: self.hard_delete_item(eid, svc),
                bg_color="#e74c3c", hover_color="#c0392b",
                width=160, height=36
            ).pack(side="left")

    def restore_item(self, entry_id):
        restore_entry_db(entry_id, fake=self.fake_mode)
        show_toast(self.root, "Entry Restored!", "success", 3000)
        self.refresh_list()

    def hard_delete_item(self, entry_id, service_name):
        confirm = ask_yesno(
            self.root, 
            "Permanent Delete", 
            f"Are you sure you want to permanently delete {service_name}?\n\nThis cannot be undone."
        )
        if confirm:
            hard_delete_entry_db(entry_id, fake=self.fake_mode)
            show_toast(self.root, "Permanently Deleted", "success", 2000)
            self.refresh_list()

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
            for id_, _, _ in rows:
                hard_delete_entry_db(id_, fake=self.fake_mode)
            show_toast(self.root, "Recycle Bin Emptied", "success", 3000)
            self.refresh_list()
