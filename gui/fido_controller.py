from PyQt6.QtCore import QThread, pyqtSignal
from gui.modern_dialogs import show_info, show_error, show_warning, ask_string
from core.database import is_fido2_enabled, save_fido2_credential, delete_fido2_credential
from core.fido2_auth import make_fido2_credential
from gui.toast import show_toast

class Fido2RegistrationThread(QThread):
    finished_success = pyqtSignal(bytes)
    finished_error = pyqtSignal(str)

    def __init__(self, parent=None, win_id=None):
        super().__init__(parent)
        self.win_id = win_id

    def run(self):
        try:
            credential_data = make_fido2_credential(self.win_id)
            self.finished_success.emit(credential_data)
        except Exception as e:
            self.finished_error.emit(str(e))

def enable_fido2(root_window, fernet, controller=None):
    if getattr(controller, 'fake_mode', False):
        show_warning(root_window, "Not allowed", "FIDO2 cannot be enabled in decoy vault.")
        return

    if is_fido2_enabled():
        show_info(root_window, "Hardware Security Key", "A security key is already registered.")
        return

    # Show a loading/instruction toast
    show_toast(root_window, "Please follow the Windows Security prompt and touch your key...", "info", duration=5000)

    # Disable further interactions if needed, though toast is usually enough
    # Run in background thread
    try:
        win_id = int(root_window.winId())
    except:
        win_id = None
        
    thread = Fido2RegistrationThread(root_window, win_id=win_id)
    
    def on_success(credential_data):
        save_fido2_credential(fernet, credential_data)
        if controller:
            controller.fido2_enabled = True
        show_toast(root_window, "✅ Hardware Security Key registered successfully", "success", duration=3000)
        # Refresh UI
        if hasattr(controller, 'refresh_settings'):
            controller.refresh_settings()

    def on_error(error_msg):
        show_error(root_window, "Registration Failed", f"Could not register key:\n{error_msg}")

    thread.finished_success.connect(on_success)
    thread.finished_error.connect(on_error)
    
    # Store thread reference to prevent garbage collection
    root_window._fido2_thread = thread
    thread.start()


def disable_fido2(root_window, fernet=None, controller=None):
    if getattr(controller, 'fake_mode', False):
        show_warning(root_window, "Not allowed", "Security settings disabled in decoy vault.")
        return

    confirm_text = ask_string(
        root_window,
        "Remove Security Key",
        "Type REMOVE to confirm:",
        step="Step 1/2",
        step_color="#00BCD4", 
        ok_label="Confirm Remove",
        danger=True,
        warning="⚠️ Removing your Hardware Security Key will reduce your account security."
    )

    if confirm_text != "REMOVE":
        if confirm_text is not None:
            show_error(root_window, "Denied", "Confirmation text mismatch.")
        return

    mp_input = ask_string(
        root_window,
        "Master Password",
        "Re-enter master password:",
        password=True,
        step="Step 2/2",
        step_color="#00BCD4", 
        ok_label="Verify Password"
    )

    if mp_input != getattr(controller, 'master_password', None):
        if mp_input is not None:
            show_error(root_window, "Denied", "Wrong master password.")
        return

    delete_fido2_credential()
    if controller:
        controller.fido2_enabled = False

    try:
        from core.backup import auto_export_backup
        auto_export_backup(fernet)
    except Exception as e:
        print(f"Backup trigger failed: {e}")

    show_info(
        root_window,
        "Security Key Removed",
        "Hardware Security Key removed successfully.",
        ok_label="Done",
        type="warning"
    )
    if hasattr(controller, 'refresh_settings'):
        controller.refresh_settings()
