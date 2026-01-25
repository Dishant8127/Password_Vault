# gui/toast.py
"""
Modern Toast Notification System
- Bottom-right positioning
- Auto-hide after timeout
- Different types: success, info, warning
- Smooth animations
"""

import tkinter as tk
from tkinter import font
import threading
import os
import os
# from core.config import APP_DIR # Removed

# Calculate correct asset path (Project Root / assets)
ASSET_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")


class ToastNotification:
    """
    Modern toast notification that appears in bottom-right corner
    """
    
    _active_toasts = []  # Track active toasts for stacking
    _toast_lock = threading.Lock()
    _image_cache = {}    # Cache for loaded icons
    
    def __init__(self, parent, message, toast_type="info", duration=3000, icon=None, image=None):
        """
        Create a toast notification
        
        Args:
            parent: Parent window
            message: Message to display
            toast_type: "success", "info", or "warning"
            duration: Duration in milliseconds before auto-hide
        """
        self.parent = parent
        self.message = message
        self.toast_type = toast_type
        self.duration = duration
        self.duration = duration
        self.icon = icon  # Custom icon override (text)
        self.image = image # Custom image override (path or object)
        
        # Auto-assign colorful icons if not provided
        if not self.image and not self.icon:
            msg_lower = self.message.lower()
            if "backup" in msg_lower or "onedrive" in msg_lower:
                self.image = "icon_backup.png"
            elif "copy" in msg_lower or "clipboard" in msg_lower:
                self.image = "icon_clipboard.png"
            elif "lock" in msg_lower:
                self.image = "icon_lock.png"
            elif self.toast_type == "success":
                self.image = "dot_green.png"
            elif self.toast_type == "warning":
                self.image = "dot_yellow.png"
            elif self.toast_type == "error":
                self.image = "dot_red.png"
            elif self.toast_type == "info":
                # Default info icon
                self.image = "icon.png" # Shield icon? Or dot_green? standard 'icon.png' is safer if exists.
                # Actually 'icon_lock.png' might be good for vault info. 
                # Let's use 'icon.png' (App Icon) for general info if available.
                self.image = "icon_lock.png" 

        self.toast_window = None
        self._animation_id = None
        
        # Create toast window
        self._create_toast()
    
    def _create_toast(self):
        """Create and show toast window"""
        with ToastNotification._toast_lock:
            # Create overlay window
            self.toast_window = tk.Toplevel(self.parent)
            self.toast_window.withdraw() # Hide initially to prevent flash
            self.toast_window.overrideredirect(True)  # Remove window decorations
            self.toast_window.attributes("-topmost", True)
            self.toast_window.attributes("-alpha", 0.0)  # Start transparent
            
            # Configure background
            bg_color = self._get_bg_color()
            self.toast_window.configure(bg=bg_color)
            
            # Create content frame
            content_frame = tk.Frame(
                self.toast_window,
                bg=bg_color,
                relief="flat",
                bd=1,
                highlightbackground="#d0d0d0",
                highlightthickness=1
            )
            content_frame.pack(fill="both", expand=True, padx=2, pady=2)
            
            # Icon and message frame
            main_frame = tk.Frame(content_frame, bg=bg_color)
            main_frame.pack(fill="both", expand=True, padx=16, pady=12)
            
            # Icon
            if self.image:
                # Handle Image Icon
                img_obj = None
                if isinstance(self.image, str):
                    # Load from file (check cache first)
                    if self.image in ToastNotification._image_cache:
                        img_obj = ToastNotification._image_cache[self.image]
                    else:
                        full_path = os.path.join(ASSET_DIR, self.image)
                        if os.path.exists(full_path):
                            try:
                                img_obj = tk.PhotoImage(file=full_path)
                                # Resize if too big? Standard is 64x64, might need 32x32 for toast?
                                # Toast height is 80. 64x64 fits gracefully.
                                # Let's subsample if needed, but 64 should be okay.
                                # Actually font size 18 text is roughly 30px height.
                                # 64px might be big. Let's try subsample(2,2) to make it 32x32 if it's 64.
                                if img_obj.width() > 48:
                                    img_obj = img_obj.subsample(2, 2)
                                ToastNotification._image_cache[self.image] = img_obj
                            except:
                                pass
                else:
                    # Assumed to be PhotoImage
                    img_obj = self.image

                if img_obj:
                    icon_label = tk.Label(
                        main_frame,
                        image=img_obj,
                        bg=bg_color
                    )
                    icon_label.image = img_obj # Keep ref
                else:
                    # Fallback to text if image failed
                    icon_label = tk.Label(
                        main_frame,
                        text=self._get_icon(),
                        font=font.Font(family="Segoe UI", size=18),
                        bg=bg_color,
                        fg=self._get_icon_color()
                    )
            else:
                # Text Icon
                icon_text = self._get_icon()
                icon_label = tk.Label(
                    main_frame,
                    text=icon_text,
                    font=font.Font(family="Segoe UI", size=18),
                    bg=bg_color,
                    fg=self._get_icon_color()
                )
            icon_label.pack(side="left", padx=(0, 12))
            
            # Message
            message_label = tk.Label(
                main_frame,
                text=self.message,
                font=font.Font(family="Segoe UI", size=11, weight="normal"),
                bg=bg_color,
                fg="#2c3e50",
                wraplength=300,
                justify="left"
            )
            message_label.pack(side="left", fill="both", expand=True)
            
            # Position in bottom-right
            self.toast_window.deiconify()
            self._position_toast()
            
            # Add to active toasts
            ToastNotification._active_toasts.append(self)
            
            # Animate in
            self._animate_in()
            
            # Animate Icon (Pop effect)
            if self.toast_type == "success":
                self._animate_icon()
            
            # Auto-hide after duration
            self.toast_window.after(self.duration, self._animate_out)
    
    def _animate_icon(self):
        """Animate icon pop/bounce"""
        if not hasattr(self, 'icon_label'): return
        
        # Only animate text icons for smoothness
        # Images would need complex resizing
        try:
            start_size = 1
            target_size = 18
            
            def _pop(step):
                if step > 8:
                    return
                
                # Overshoot logic (bounce)
                if step <= 6:
                    # Grow to 22 (overshoot)
                    size = int(start_size + (22 - start_size) * (step / 6))
                else:
                    # Settle back to 18
                    size = int(22 - (22 - 18) * ((step - 6) / 2))
                
                try:
                    self.icon_label.configure(font=font.Font(family="Segoe UI", size=size))
                    self.toast_window.after(30, lambda: _pop(step + 1))
                except:
                    pass
            
            _pop(0)
        except:
            pass

    def _get_bg_color(self):
        """Get background color based on type"""
        colors = {
            "success": "#d4edda",
            "info": "#d1ecf1",
            "warning": "#fff3cd",
            "error": "#fadbd8"
        }
        return colors.get(self.toast_type, "#f8f9fa")

    def _get_icon(self):
        """Get icon emoji based on type"""
        if hasattr(self, 'icon') and self.icon:
            return self.icon
            
        icons = {
            "success": "✅",
            "cloud": "⛅",
            "warning": "⚠",
            "error": "❌"
        }
        return icons.get(self.toast_type, "ℹ")
    
    def _get_icon_color(self):
        """Get icon color based on type"""
        colors = {
            "success": "#27ae60",
            "info": "#3498db",
            "warning": "#f39c12",
            "error": "#c0392b"
        }
        return colors.get(self.toast_type, "#7f8c8d")
    
    def _position_toast(self):
        """Position toast in bottom-right corner"""
        self.toast_window.update_idletasks()
        
        # Get screen dimensions
        screen_width = self.parent.winfo_screenwidth()
        screen_height = self.parent.winfo_screenheight()
        
        # Calculate position (bottom-right with margin)
        margin = 20
        toast_width = 400  # Increased for better text wrapping
        toast_height = 100 # Increased for padding safety
        
        # Stack toasts vertically
        stack_offset = len(ToastNotification._active_toasts) * (toast_height + 10)
        
        x = screen_width - toast_width - margin
        y = screen_height - toast_height - margin - stack_offset
        
        self.toast_window.geometry(f"{toast_width}x{toast_height}+{x}+{y}")

    def _animate_in(self):
        """Animate toast sliding in and fading"""
        def fade_step(alpha):
            if alpha < 1.0:
                try:
                    self.toast_window.attributes("-alpha", alpha)
                    self._animation_id = self.toast_window.after(10, lambda: fade_step(min(alpha + 0.1, 1.0)))
                except:
                    pass
            else:
                self.toast_window.attributes("-alpha", 1.0)
        
        fade_step(0.0)
    
    def _animate_out(self):
        """Animate toast fading out and remove"""
        def fade_step(alpha):
            if alpha > 0.0:
                try:
                    self.toast_window.attributes("-alpha", alpha)
                    self._animation_id = self.toast_window.after(10, lambda: fade_step(max(alpha - 0.1, 0.0)))
                except:
                    self._remove_toast()
            else:
                self._remove_toast()
        
        fade_step(1.0)
    
    def _remove_toast(self):
        """Remove toast from screen and active list"""
        try:
            with ToastNotification._toast_lock:
                if self in ToastNotification._active_toasts:
                    ToastNotification._active_toasts.remove(self)
                
                # Reposition remaining toasts
                for i, toast in enumerate(ToastNotification._active_toasts):
                    if toast.toast_window and toast.toast_window.winfo_exists():
                        toast._position_toast()
                
                if self.toast_window and self.toast_window.winfo_exists():
                    self.toast_window.destroy()
        except:
            pass


def show_toast(parent, message, toast_type="info", duration=3000, icon=None, image=None):
    """
    Convenience function to show a toast notification
    
    Args:
        parent: Parent window
        message: Message to display
        toast_type: "success", "info", or "warning"
        duration: Duration in milliseconds (default 3000ms)
        icon: Optional custom icon emoji
        image: Optional custom image filename (in assets) or PhotoImage
    """
    try:
        ToastNotification(parent, message, toast_type, duration, icon, image)
    except Exception:
        # Fallback to messagebox if toast fails
        from tkinter import messagebox
        messagebox.showinfo("Info", message)
