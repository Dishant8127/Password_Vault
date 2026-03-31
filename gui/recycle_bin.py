import tkinter as tk
from tkinter import ttk, font
import sqlite3

from core.database import fetch_deleted_entries, restore_entry_db, hard_delete_entry_db
from core.crypto import decrypt_entry
from gui.modern_dialogs import ask_yesno, show_toast, show_error
from gui.components.buttons import StyledButton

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

        toplevel = self.root.winfo_toplevel()
        toplevel.title("Password_Vault - Recycle Bin")
        self.root.configure(bg=self.theme_colors['bg_secondary'])

        self._setup_layout()
        self.refresh_list()

    def _setup_layout(self):
        header_frame = tk.Frame(self.root, bg=self.theme_colors['bg_secondary'])
        header_frame.pack(fill="x", padx=40, pady=(40, 20))

        title_font = font.Font(family="Segoe UI", size=28, weight="bold")
        tk.Label(
            header_frame, 
            text="🗑️ Recycle Bin", 
            font=title_font,
            bg=self.theme_colors['bg_secondary'], 
            fg=self.theme_colors['fg']
        ).pack(side="left")

        self.empty_btn = StyledButton(
            header_frame, 
            text="Empty Recycle Bin", 
            command=self.empty_bin,
            button_type="danger",
            theme_colors=self.theme_colors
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
        """Fetch and render deleted entries"""
        for child in self.scroll_frame.winfo_children():
            child.destroy()

        rows = fetch_deleted_entries(fake=self.fake_mode)

        if not rows:
            tk.Label(
                self.scroll_frame,
                text="Recycle Bin is empty.",
                font=("Segoe UI", 14),
                bg=self.theme_colors['bg_card'],
                fg=self.theme_colors['fg_secondary']
            ).pack(pady=60)
            self.empty_btn.config(state="disabled")
            return

        self.empty_btn.config(state="normal")
        
        for id_, _, blob in rows:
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

            row = tk.Frame(self.scroll_frame, bg=self.theme_colors['bg_card'])
            row.pack(fill="x", pady=5, padx=10)
            
            def on_enter(e, r=row): r.config(bg=self.theme_colors['bg_secondary'])
            def on_leave(e, r=row): r.config(bg=self.theme_colors['bg_card'])
            row.bind("<Enter>", on_enter)
            row.bind("<Leave>", on_leave)

            info_frame = tk.Frame(row, bg=self.theme_colors['bg_card'])
            info_frame.pack(side="left", fill="y")
            info_frame.bind("<Enter>", on_enter)
            info_frame.bind("<Leave>", on_leave)

            tk.Label(
                info_frame, text=service, font=("Segoe UI", 12, "bold"), 
                bg=self.theme_colors['bg_card'], fg=self.theme_colors['fg']
            ).pack(anchor="w")
            
            tk.Label(
                info_frame, text=login, font=("Segoe UI", 10), 
                bg=self.theme_colors['bg_card'], fg=self.theme_colors['fg_secondary']
            ).pack(anchor="w")

            actions_frame = tk.Frame(row, bg=self.theme_colors['bg_card'])
            actions_frame.pack(side="right", fill="y", pady=10)
            actions_frame.bind("<Enter>", on_enter)
            actions_frame.bind("<Leave>", on_leave)
            tk.Button(
                actions_frame, text="♻ Restore", font=("Segoe UI", 10, "bold"),
                bg="#27ae60", fg="#ffffff", cursor="hand2", relief="flat", padx=10,
                command=lambda eid=id_: self.restore_item(eid)
            ).pack(side="left", padx=(0, 10))

            tk.Button(
                actions_frame, text="🗑 Permanent Delete", font=("Segoe UI", 10, "bold"),
                bg="#e74c3c", fg="#ffffff", cursor="hand2", relief="flat", padx=10,
                command=lambda eid=id_, svc=service: self.hard_delete_item(eid, svc)
            ).pack(side="left")

            tk.Frame(self.scroll_frame, height=1, bg=self.theme_colors['border']).pack(fill="x", padx=10)

    def restore_item(self, entry_id):
        restore_entry_db(entry_id, fake=self.fake_mode)
        show_toast(self.root, "Entry Restored", "success", 2000)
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

        confirm = ask_yesno(
            self.root,
            "Empty Recycle Bin",
            "Are you sure you want to permanently delete ALL items in the Recycle Bin?\n\nThis action is irreversible."
        )
        if confirm:
            for id_, _, _ in rows:
                hard_delete_entry_db(id_, fake=self.fake_mode)
            show_toast(self.root, "Recycle Bin Emptied", "success", 3000)
            self.refresh_list()
