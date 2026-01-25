# gui/onboarding.py
"""
Onboarding Screen for First-Time Users
- Step-by-step guide for new users
- Set master password
- Add first account
- Explain backup
"""

import tkinter as tk
from tkinter import ttk, font
from gui.modern_dialogs import show_info

from gui.theme import get_theme, get_theme_colors
from gui.dialogs import AddEditDialog
from core.utils import password_strength_score
from core.config import BACKUP_DIR


class OnboardingScreen:
    """
    Onboarding wizard for first-time users
    """
    
    def __init__(self, root, fernet, on_complete=None):
        self.root = root
        self.fernet = fernet
        self.on_complete = on_complete
        self.current_step = 1
        self.total_steps = 3
        
        # Load theme
        self.current_theme = get_theme()
        self.theme_colors = get_theme_colors(self.current_theme)
        
        # Configure root
        self.root.title("Password_Vault - Welcome")
        self.root.state("zoomed")
        self.root.configure(bg=self.theme_colors['bg_secondary'])
        
        # Create UI
        self._create_ui()
    
    def _create_ui(self):
        """Create the onboarding UI"""
        # Main container
        main_frame = tk.Frame(self.root, bg=self.theme_colors['bg_secondary'])
        main_frame.pack(fill="both", expand=True, padx=40, pady=40)
        
        # Header
        header_frame = tk.Frame(main_frame, bg=self.theme_colors['bg_secondary'])
        header_frame.pack(fill="x", pady=(0, 30))
        
        title_font = font.Font(family="Segoe UI", size=32, weight="bold")
        
        # Header Row Container
        header_row = tk.Frame(header_frame, bg=self.theme_colors['bg_secondary'])
        header_row.pack(anchor="w")
        
        # Icon (Colored)
        header_icon = tk.Label(
            header_row,
            text="🔐",
            font=title_font,
            bg=self.theme_colors['bg_secondary'],
            fg="#f39c12" # Gold
        )
        header_icon.pack(side="left", padx=(0, 10))
        
        # Text (Standard)
        title_label = tk.Label(
            header_row,
            text="Welcome to Password_Vault",
            font=title_font,
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg']
        )
        title_label.pack(side="left")
        
        # Subtitle with Personal Touch
        import os
        try:
            user_name = os.getlogin().title()
        except:
            user_name = os.environ.get('USERNAME', 'User').title()
        
        subtitle_font = font.Font(family="Segoe UI", size=12)
        subtitle_label = tk.Label(
            header_frame,
            text=f"Let's secure your vault, {user_name}.",
            font=subtitle_font,
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['fg_secondary']
        )
        subtitle_label.pack(anchor="w", pady=(4, 0))
        
        # Progress indicator
        progress_frame = tk.Frame(main_frame, bg=self.theme_colors['bg_secondary'])
        progress_frame.pack(fill="x", pady=(0, 30))
        
        progress_text = f"Step {self.current_step} of {self.total_steps}"
        progress_font = font.Font(family="Segoe UI", size=11, weight="bold")
        progress_label = tk.Label(
            progress_frame,
            text=progress_text,
            font=progress_font,
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['button_bg']
        )
        progress_label.pack(anchor="w")
        
        # Progress bar
        progress_bar_frame = tk.Frame(progress_frame, bg=self.theme_colors['bg_secondary'], height=8)
        progress_bar_frame.pack(fill="x", pady=(8, 0))
        progress_bar_frame.pack_propagate(False)
        
        progress_bg = tk.Frame(
            progress_bar_frame,
            bg="#e8e8e8",
            height=8,
            relief="flat"
        )
        progress_bg.place(x=0, y=0, relwidth=1.0, height=8)
        
        progress_fill = tk.Frame(
            progress_bar_frame,
            bg=self.theme_colors['button_bg'],
            height=8,
            relief="flat"
        )
        progress_fill.place(x=0, y=0, relwidth=(self.current_step / self.total_steps), height=8)
        
        # Leading edge glow (highlight)
        glow_bar = tk.Frame(
            progress_fill,
            bg="#ffffff",
            width=2
        )
        glow_bar.pack(side="right", fill="y")
        
        # Content card
        self.content_card = tk.Frame(
            main_frame,
            bg=self.theme_colors['bg_card'],
            relief="flat",
            bd=1,
            highlightbackground=self.theme_colors['border'],
            highlightthickness=1
        )
        self.content_card.pack(fill="both", expand=True, pady=(0, 20))
        
        # Background Watermark (Subtle Illustration)
        self.watermark = tk.Label(
            self.content_card,
            text="",
            font=font.Font(family="Segoe UI", size=120),
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['bg_secondary'] # Very subtle contrast
        )
        self.watermark.place(relx=1.0, rely=1.0, anchor="se", x=20, y=20)
        
        # Store references for updates
        self.progress_label = progress_label
        self.progress_fill = progress_fill
        self.content_card_inner = None
        
        # Show step 1
        self._show_step(1)
    
    def _show_step(self, step):
        """Show a specific onboarding step"""
        self.current_step = step
        
        # Update progress
        # Update progress label immediately
        self.progress_label.config(text=f"Step {step} of {self.total_steps}")
        
        # Animate progress bar
        self._animate_progress(step)

    def _pulse_icon(self, label):
        """Gentle pulse animation for icon"""
        original_size = 48
        target_size = 56 # ~1.15x scale
        steps = 10
        duration = 300 # ms
        interval = duration // steps
        
        # Scale up
        def _anim(step, growing=True):
            if step > steps:
                if growing:
                    # Switch to shrinking
                    self.root.after(50, lambda: _anim(0, False))
                return
                
            progress = step / steps
            if growing:
                current_size = int(original_size + (target_size - original_size) * progress)
            else:
                current_size = int(target_size - (target_size - original_size) * progress)
            
            try:
                label.config(font=font.Font(family="Segoe UI", size=current_size))
                self.root.after(interval, lambda: _anim(step + 1, growing))
            except:
                pass # Label destroyed
        
        # Start after short delay
        self.root.after(200, lambda: _anim(0, True))

    def _animate_progress(self, target_step):
        """Smoothly animate the progress bar"""
        # Get start and end ratios
        start_ratio = (getattr(self, '_current_anim_step', 0) if hasattr(self, '_current_anim_step') else (self.current_step - 1)) / self.total_steps
        if start_ratio < 0: start_ratio = 0
        
        target_ratio = target_step / self.total_steps
        
        # Animation parameters
        frames = 30
        duration = 400 # ms
        interval = duration // frames
        
        # Step increment
        step_val = (target_ratio - start_ratio) / frames
        
        def _update(current_frame, current_ratio):
            if current_frame >= frames:
                # Final position
                self.progress_fill.place(x=0, y=0, relwidth=target_ratio, height=8)
                self._current_anim_step = target_step
                return
            
            # Update position
            new_ratio = current_ratio + step_val
            self.progress_fill.place(x=0, y=0, relwidth=new_ratio, height=8)
            
            # Schedule next frame
            self.root.after(interval, lambda: _update(current_frame + 1, new_ratio))
        
        # Start animation
        _update(0, start_ratio)
        
        # Clear content card
        if self.content_card_inner:
            self.content_card_inner.destroy()
        
        self.content_card_inner = tk.Frame(self.content_card, bg=self.theme_colors['bg_card'], padx=48, pady=40)
        self.content_card_inner.pack(fill="both", expand=True)
        
        if target_step == 1:
            self.watermark.config(text="🔐")
            self._show_step1()
        elif target_step == 2:
            self.watermark.config(text="🛡️")
            self._show_step2()
        elif target_step == 3:
            self.watermark.config(text="✅")
            self._show_step3()
    
    def _show_step1(self):
        """Step 1: Master Password"""
        # Icon
        icon_font = font.Font(family="Segoe UI", size=48)
        icon_label = tk.Label(
            self.content_card_inner,
            text="🔐",
            font=icon_font,
            bg=self.theme_colors['bg_card'],
            fg="#f39c12" # Gold
        )
        icon_label.pack(pady=(0, 20))
        
        # Title
        title_font = font.Font(family="Segoe UI", size=20, weight="bold")
        title_label = tk.Label(
            self.content_card_inner,
            text="Step 1: Your Master Password",
            font=title_font,
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg']
        )
        title_label.pack(pady=(0, 12))
        
        # Description
        desc_font = font.Font(family="Segoe UI", size=11)
        desc_text = (
            "Your master password encrypts all your stored passwords.\n\n"
            "• Make it strong (12+ characters)\n"
            "• Use a mix of letters, numbers, and symbols\n"
            "• Don't share it with anyone\n\n"
            "🔒 Your master password is never stored or sent.\n\n"
            "You've already set your master password during login.\n"
            "Make sure it's strong and memorable!"
        )
        desc_label = tk.Label(
            self.content_card_inner,
            text=desc_text,
            font=desc_font,
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg_secondary'],
            justify="left"
        )
        desc_label.pack(pady=(0, 30))
        
        # Next button
        next_btn = tk.Button(
            self.content_card_inner,
            text="Continue →",
            font=font.Font(family="Segoe UI", size=11, weight="bold"),
            bg=self.theme_colors['button_bg'],
            fg=self.theme_colors['button_fg'],
            relief="flat",
            bd=0,
            activebackground=self.theme_colors['button_hover'],
            activeforeground=self.theme_colors['button_fg'],
            cursor="hand2",
            command=lambda: self._show_step(2),
            padx=32,
            pady=12
        )
        next_btn.pack()
        next_btn.bind("<Enter>", lambda e: next_btn.config(bg=self.theme_colors['button_hover']))
        next_btn.bind("<Leave>", lambda e: next_btn.config(bg=self.theme_colors['button_bg']))
    
    def _show_step2(self):
        """Step 2: Add First Account"""
        # Icon
        icon_font = font.Font(family="Segoe UI", size=48)
        icon_label = tk.Label(
            self.content_card_inner,
            text="🛡️",
            font=icon_font,
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['button_bg']  # Cyan - matches primary CTA
        )
        icon_label.pack(pady=(0, 20))
        
        # Pulse animation
        self._pulse_icon(icon_label)
        
        # Title
        title_font = font.Font(family="Segoe UI", size=20, weight="bold")
        title_label = tk.Label(
            self.content_card_inner,
            text="Step 2: Add Your First Account",
            font=title_font,
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg']
        )
        title_label.pack(pady=(0, 12))
        
        # Description
        desc_font = font.Font(family="Segoe UI", size=11)
        desc_text = (
            "Let's add your first password entry to get started.\n\n"
            "Service • Login • Password • Tags (optional)\n\n"
            "🔒 Your passwords are encrypted immediately after saving.\n\n"
            "Click the button below to add your first account!"
        )
        desc_label = tk.Label(
            self.content_card_inner,
            text=desc_text,
            font=desc_font,
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg_secondary'],
            justify="left"
        )
        desc_label.pack(pady=(0, 30))
        
        # Button frame
        btn_frame = tk.Frame(self.content_card_inner, bg=self.theme_colors['bg_card'])
        btn_frame.pack()
        
        # Add Account button
        add_btn = tk.Button(
            btn_frame,
            text="➕ Add Your First Account",
            font=font.Font(family="Segoe UI", size=11, weight="bold"),
            bg=self.theme_colors['button_bg'],
            fg=self.theme_colors['button_fg'],
            relief="flat",
            bd=0,
            activebackground=self.theme_colors['button_hover'],
            activeforeground=self.theme_colors['button_fg'],
            cursor="hand2",
            command=self._add_first_account,
            padx=32,
            pady=12
        )
        add_btn.pack(side="left", padx=8)
        add_btn.bind("<Enter>", lambda e: add_btn.config(bg=self.theme_colors['button_hover']))
        add_btn.bind("<Leave>", lambda e: add_btn.config(bg=self.theme_colors['button_bg']))
        
        # Skip button
        skip_btn = tk.Button(
            btn_frame,
            text="Skip for now →",
            font=font.Font(family="Segoe UI", size=10),
            bg=self.theme_colors['bg_secondary'],
            fg=self.theme_colors['button_bg'], # Use primary color for subtle link feel
            relief="flat",
            bd=0,
            activebackground=self.theme_colors['bg_card'],
            activeforeground=self.theme_colors['fg'],
            cursor="hand2",
            command=lambda: self._show_step(3),
            padx=20,
            pady=12
        )
        skip_btn.pack(side="left", padx=8)
        skip_btn.bind("<Enter>", lambda e: skip_btn.config(bg=self.theme_colors['bg_card']))
        skip_btn.bind("<Leave>", lambda e: skip_btn.config(bg=self.theme_colors['bg_secondary']))
    
    def _show_step3(self):
        """Step 3: Backup Enabled"""
        # Icon
        icon_font = font.Font(family="Segoe UI", size=48)
        icon_label = tk.Label(
            self.content_card_inner,
            text="✅",
            font=icon_font,
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['button_bg']  # Cyan - matches theme accent
        )
        icon_label.pack(pady=(0, 20))
        
        # Title
        title_font = font.Font(family="Segoe UI", size=20, weight="bold")
        title_label = tk.Label(
            self.content_card_inner,
            text="Step 3: Backup is Enabled",
            font=title_font,
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg']
        )
        title_label.pack(pady=(0, 12))
        
        # Description
        desc_font = font.Font(family="Segoe UI", size=11)
        backup_location = "OneDrive" if "OneDrive" in BACKUP_DIR else "Local folder"
        desc_text = (
            "Your passwords are automatically backed up!\n\n"
            f"• Backups saved to: {backup_location}\n"
            "• Automatic backups on every change\n"
            "• Encrypted backup files\n"
            "• Safe to sync with cloud storage\n\n"
            "🔒 Your data is encrypted and safely stored.\n"
            "🔒 Your backup can only be decrypted with your master password.\n\n"
            "You're all set! Your vault is secure and backed up."
        )
        desc_label = tk.Label(
            self.content_card_inner,
            text=desc_text,
            font=desc_font,
            bg=self.theme_colors['bg_card'],
            fg=self.theme_colors['fg_secondary'],
            justify="left"
        )
        desc_label.pack(pady=(0, 30))
        
        # Complete button
        complete_btn = tk.Button(
            self.content_card_inner,
            text="Get Started →",
            font=font.Font(family="Segoe UI", size=12, weight="bold"),
            bg=self.theme_colors['button_bg'],
            fg=self.theme_colors['button_fg'],
            relief="flat",
            bd=0,
            activebackground=self.theme_colors['button_hover'],
            activeforeground=self.theme_colors['button_fg'],
            cursor="hand2",
            command=self._complete_onboarding,
            padx=40,
            pady=14
        )
        complete_btn.pack()
        complete_btn.bind("<Enter>", lambda e: complete_btn.config(bg=self.theme_colors['button_hover']))
        complete_btn.bind("<Leave>", lambda e: complete_btn.config(bg=self.theme_colors['button_bg']))
    
    def _add_first_account(self):
        """Open add account dialog"""
        from gui.vault_actions import add_entry_db, refresh_list
        from core.backup import auto_export_backup, rotate_backups
        from core.config import BACKUP_DIR, BACKUP_KEEP
        
        dlg = AddEditDialog(self.root, None, self.fernet)
        if dlg.result:
            add_entry_db(self.fernet, dlg.result, fake=False)
            
            # Auto backup
            try:
                auto_export_backup(self.fernet)
                rotate_backups(BACKUP_DIR, BACKUP_KEEP)
            except Exception:
                pass
            
            # Show success and move to next step
            # Auto-advance with Toast (Premium Feel)
            from gui.toast import show_toast
            show_toast(
                self.root,
                "First account added successfully!",
                toast_type="success",
                duration=1500
            )
            
            # Smooth auto-advance
            self.root.after(1500, lambda: self._show_step(3))
    
    def _complete_onboarding(self):
        """Complete onboarding and proceed to dashboard"""
        # Show success toast
        from gui.toast import show_toast
        show_toast(
            self.root,
            "🎉 Setup Complete! Welcome to your vault.",
            toast_type="success",
            duration=2000
        )
        
        # Animate button glow then proceed
        if self.on_complete:
            self.root.after(500, self.on_complete)
