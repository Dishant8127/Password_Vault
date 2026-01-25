# main.py
"""
SimpleVault - Secure Entry Point
- Clean auth flow
- Panic password
- DB-based decoy passwords (HASHED, restart-safe)
- Auto DB migration + backfill
"""

import tkinter as tk
import threading
import ctypes # 🖥️ DPI Awareness
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    ctypes.windll.user32.SetProcessDPIAware()
import sqlite3
from tkinter import messagebox
import logging
import os # Import os explicitly

# Setup Logging & Context
from core.app_context import logger, get_resource_path


from core.config import DB_FILE, MAX_WRONG_ATTEMPTS
from core.database import (
    init_db,
    load_salt,
    fetch_all_entries,
    migrate_decoy_passwords_schema,
)
from core.crypto import derive_key, build_fernet, decrypt_entry
from core.backup import restore_from_vault, find_latest_backup, Requires2FAError, Invalid2FAError
from core.utils import anti_debug, set_app_icon
from gui.modern_dialogs import show_error, show_info, show_toast, ask_yesno, ask_string
from gui.theme import get_theme, apply_title_bar_theme

from core.decoy import (
    is_panic_password,
    build_decoy_fernet,
    handle_panic_password,
)

from core.decoy_manager import (
    check_decoy_password,
    add_decoy_password,
    load_decoy_passwords,
    backfill_decoy_password_hashes
)
from core.audit import log_login_event # 🛡️ Audit Logging
from core.database import get_force_reset_flag # 🚨 Emergency Check

from gui.dialogs import MasterPasswordDialog
from gui.auth_controller import change_master_password
from gui.modern_dialogs import show_warning
import types
# ... (existing imports)

def main():
    # Check if this is a fresh install (DB missing)
    is_fresh_install = not os.path.exists(DB_FILE)

    # Initialize DB (creates structure if missing)
    init_db()
    migrate_decoy_passwords_schema()
    
    # ♻️ Auto-Restore Logic (Fresh Install Only)
    if is_fresh_install:
        backup_path = find_latest_backup()
        if backup_path and os.path.exists(backup_path):
            try:
                # Need a temporary root to show dialogs (before main loop)
                temp_root = tk.Tk()
                temp_root.withdraw()
                # Center dummy logic if needed, but simple dialogs confirm placement relative to screen if parent is None/withdrawn
                
                # We need imports locally to avoid early triggering
                # from gui.modern_dialogs import ask_yesno, ask_string, show_error, show_info  <-- REMOVED
                
                from datetime import datetime
                mod_time = os.path.getmtime(backup_path)
                file_size = os.path.getsize(backup_path) / 1024 # KB
                backup_date = datetime.fromtimestamp(mod_time).strftime('%b %d, %Y at %I:%M %p')
                
                # Note: "Contains" count requires decryption, so we show Size instead.
                msg = (
                    f"📂 Backup Found: {os.path.basename(backup_path)}\n"
                    f"📅 Created: {backup_date}\n"
                    f"📦 Size: {file_size:.1f} KB\n\n"
                    "Restoring will replace your current vault with this backup.\n\n"
                    "Since this is a new installation, would you like to restore your passwords from this backup?"
                )
                
                if ask_yesno(
                    temp_root, 
                    "Restore Backup?", 
                    msg, 
                    icon="♻️", 
                    icon_color="#3498db", # Blue for information/action (not warning)
                    yes_label="Restore Backup", 
                    no_label="Cancel"
                ):
                     # Password Loop
                     for attempt in range(3):
                         remaining = 2 - attempt
                         
                         prompt_msg = (
                             f"File: {os.path.basename(backup_path)}\n\n"
                             "Enter the Master Password that was used to create this backup.\n"
                             "(This is usually your main vault password)\n\n"
                             "🔒 This password is used only to decrypt the backup locally."
                         )
                         
                         pwd = ask_string(
                             temp_root, 
                             "Decrypt Backup", 
                             prompt_msg, 
                             password=True,
                             ok_label="Decrypt & Restore"
                         )
                         if not pwd:
                             break # User skipped
                             
                         try:
                             restore_from_vault(pwd, backup_path, clear_existing=True)
                             show_info(temp_root, "Success", f"Vault restored successfully! ✅\n\nRestored from backup created on {backup_date}.\nAll passwords and settings have been recovered.\n🔒 Your data is encrypted and secure.\n\nPlease log in with your password.", ok_label="Login Now", type="success")
                             break # Done
                             
                         except Requires2FAError:
                             # 🔐 2FA Required for Restore
                             from gui.modern_dialogs import ask_otp
                             otp_code = ask_otp(
                                 temp_root, 
                                 "2FA Required", 
                                 "Enter your 2FA Code (Authenticator):",
                                 ok_label="Verify Code"
                             )
                             if not otp_code:
                                 break # Cancelled
                                 
                             try:
                                 # Retry with OTP
                                 restore_from_vault(pwd, backup_path, clear_existing=True, otp_code=otp_code)
                                 show_info(temp_root, "Success", f"Vault restored successfully! ✅\n\nRestored from backup created on {backup_date}.\nAll passwords and settings have been recovered.\n🔒 Your data is encrypted and secure.\n\nPlease log in with your password.", ok_label="Login Now", type="success")
                                 break
                             except Invalid2FAError:
                                 show_error(temp_root, "Failed", "❌ Invalid 2FA Code.")
                             except Exception as e:
                                 show_error(temp_root, "Failed", f"❌ Restore Failed: {e}")
                                 
                         except Exception:
                             if remaining > 0:
                                 show_error(temp_root, "Decryption Failed", f"❌ Incorrect Password.\n\n{remaining} attempts remaining.")
                             else:
                                 show_error(temp_root, "Restore Failed", "❌ Incorrect Password.\n\nBackup could not be decrypted.")
                
                temp_root.destroy()
            except Exception as e:
                print(f"Auto-Restore Error: {e}") 


    # Setup Root
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1) # 🖥️ Make DPI aware
    except Exception:
        pass # Fallback for non-Windows or older Windows

    root = tk.Tk()
    root.withdraw() # Hide initially
    
    # 📏 Geometry & Sizing
    root.geometry("1200x800")
    root.minsize(1100, 750) 
    root.resizable(True, True)
    current_theme = get_theme()
    apply_title_bar_theme(root, current_theme == "dark")
    set_app_icon(root)

    # Late imports to avoid circular deps
    from gui.login_screen import ModernLoginScreen
    from gui.main_window import VaultGUI
    from gui.onboarding import OnboardingScreen

    salt = load_salt()
    login_screen = None
    wrong_attempts = 0

    def handle_login(password):
        nonlocal wrong_attempts, login_screen
        
        # =================================================
        # 🎭 2. DECOY CHECK
        # =================================================
        if check_decoy_password(password):
             print("🎭 DECOY PASSWORD DETECTED")
             
             # Log it
             from core.decoy import log_decoy_access
             log_decoy_access(password, source="login_screen")
             
             # Build Fake Fernet
             fake_fernet = build_decoy_fernet("fake_vault", salt)
             
             # Clear login screen
             for widget in root.winfo_children():
                 widget.destroy()
                 
             # Launch Dashboard in FAKE MODE
             VaultGUI(
                 root, 
                 fake_fernet, 
                 password, 
                 fake_mode=True, 
                 on_logout=handle_logout
             )
             return

        # =================================================
        # 🔐 3. REAL MASTER PASSWORD
        # =================================================
        try:
            key = derive_key(password, salt)
            fernet = build_fernet(key)

            # Verify password by attempting to decrypt an entry (if vault has entries)
            rows = fetch_all_entries(fake=False)
            is_first_run = len(rows) == 0
            
            if rows:
                try:
                    decrypt_entry(fernet, rows[0][2])  # verify key
                except Exception as decrypt_err:
                    # Decryption failed - wrong password
                    # Re-raise as ValueError so we can catch it specifically
                    raise ValueError("Invalid password - decryption failed") from decrypt_err

            # 🛡️ LOG SUCCESSFUL LOGIN
            try:
                # Save Last Login Time 🕒
                from core.prefs import save_last_login
                save_last_login()

                # Callback for email errors (threaded)
                def on_email_fail(err_msg):
                    # Schedule toast on main thread
                    try:
                        root.after(0, lambda: show_toast(
                            root, 
                            f"✉️ Alert Failed: {err_msg}", 
                            toast_type="error", 
                            duration=4000
                        ))
                    except:
                        pass

                # Run Audit + Email in Background Thread 🚀
                threading.Thread(
                    target=log_login_event,
                    args=("LOGIN",),
                    kwargs={"fernet": fernet, "failed_callback": on_email_fail},
                    daemon=True
                ).start()
            except Exception:
                pass

            # 🚨 EMERGENCY LOCKDOWN CHECK
            if get_force_reset_flag():
                show_warning(
                    root,
                    "⚠️ Security Alert",
                    "Emergency Lockdown was triggered.\n\n"
                    "You MUST change your Master Password to continue."
                )
                
                # Create temp controller for password change
                class TempController:
                    def __init__(self, r, f, p):
                        self.root = r
                        self.fernet = f
                        self.master_password = p
                        self.fake_mode = False
                
                temp_ctrl = TempController(root, fernet, password)
                
                # Force change
                change_master_password(temp_ctrl)
                
                # Check if successful (flag should be cleared)
                if get_force_reset_flag():
                    show_error(root, "Access Denied", "Password change required.")
                    # Clear any widgets if any
                    for widget in root.winfo_children():
                        widget.destroy()
                    # Re-show login
                    login_screen = ModernLoginScreen(root, handle_login)
                    return
                
                # Update locals with NEW credentials
                password = temp_ctrl.master_password
                fernet = temp_ctrl.fernet

            # � Backfill decoy hashes (safe, once) - don't fail login if this errors
            try:
                backfill_decoy_password_hashes(fernet)
            except Exception:
                # Backfill failure shouldn't prevent login - just continue silently
                pass
            
            # Clear login screen
            for widget in root.winfo_children():
                widget.destroy()
            
            # Show onboarding for first-time users, otherwise show vault
            if is_first_run:
                def on_onboarding_complete():
                    """After onboarding, show vault"""
                    for widget in root.winfo_children():
                        widget.destroy()
                    VaultGUI(
                        root,
                        fernet,
                        password,
                        fake_mode=False,
                        on_logout=handle_logout
                    )
                
                onboarding = OnboardingScreen(root, fernet, on_complete=on_onboarding_complete)
            else:
                VaultGUI(
                    root,
                    fernet,
                    password,
                    fake_mode=False,
                    on_logout=handle_logout
                )
            # root.mainloop() # Removed redundant mainloop
            return

        except ValueError:
            # Wrong password (decryption failed)
            wrong_attempts += 1
            if wrong_attempts >= MAX_WRONG_ATTEMPTS:
                show_error(
                    root,
                    "Locked",
                    "Too many wrong attempts.\nApplication will close."
                )
                root.destroy()
                return
            else:
                # Show toast instead of popup
                show_toast(
                    root, 
                    f"❌ Wrong password. Please enter valid password. ({MAX_WRONG_ATTEMPTS - wrong_attempts} left)", 
                    toast_type="error", 
                    duration=3000
                )
                # Clear password field without recreating screen
                if 'login_screen' in locals() or 'login_screen' in globals():
                     try:
                         login_screen.pw_var.set("")
                     except:
                         pass
                # Also try to clear assuming it's closed over
                try:
                    # In case login_screen is not bound yet or overwritten
                    # We can iterate widgets to find the entry? No need if we just don't destroy it.
                    # The user can just backspace. But clearing is nice.
                    # Due to closure scoping, accessing 'login_screen' here checks the variable in main() scope.
                    if login_screen:
                        login_screen.pw_var.set("")
                except Exception:
                   pass
        except Exception as e:
            # Other unexpected errors - show more details for debugging
            import traceback
            error_msg = str(e)
            show_error(
                root,
                "Login Error",
                f"An unexpected error occurred during login:\n{error_msg}\n\nPlease try again or contact support."
            )
            # Recreate login screen
            for widget in root.winfo_children():
                widget.destroy()
            login_screen = ModernLoginScreen(root, handle_login)
            login_screen.pw_var.set("")  # Clear password field

    def handle_logout():
        """Handle logout - return to login screen"""
        nonlocal login_screen
        
        # 🛡️ LOG LOGOUT
        try:
            log_login_event("LOGOUT")
        except Exception:
            pass
            
        for widget in root.winfo_children():
            widget.destroy()
        # Re-show login screen
        login_screen = ModernLoginScreen(root, handle_login)

    # Show Splash Screen then Login
    # Show Login Screen directly
    # print("Showing login screen now...")
    login_screen = ModernLoginScreen(root, handle_login)
    root.deiconify()
    
    try:
        root.mainloop()
    except tk.TclError as e:
        if "application has been destroyed" not in str(e):
            raise
    except Exception as e:
        logger.error(f"Mainloop error: {e}")
        raise


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        if "application has been destroyed" in str(e):
             # Ignore destruction errors on exit
             pass
        else:
            logger.critical("Fatal application error", exc_info=True)
            try:
                messagebox.showerror("Critical Error", f"Application crashed:\n{e}\n\nCheck log at:\n{get_resource_path('')}")
            except:
                pass
            raise
