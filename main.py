"""
Password Vault - Secure Entry Point
- Clean auth flow
- DB-based decoy passwords (HASHED, restart-safe)
- Auto DB migration + backfill
"""

import sys


def _secret_opens_vault(password, salt, params, secret):
    """True only if `secret` really unlocks this vault (needs the verifier row; no false positives)."""
    from core.crypto import derive_key, build_fernet
    from core.database import has_master_password_verifier, verify_master_password
    try:
        key = derive_key(password, salt, params=params, secret=secret)
        return has_master_password_verifier() and verify_master_password(build_fernet(key))
    except Exception:
        return False


def main():
    from PyQt6.QtWidgets import QApplication, QMainWindow, QMessageBox, QWidget
    from PyQt6.QtGui import QIcon
    from PyQt6.QtCore import QTimer, QEventLoop
    from gui.boot_splash import BootSplash
    from gui.theme import get_theme, get_theme_colors
    import ctypes

    # Set the Windows taskbar identity before creating the first window.
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "Dishant8127.PasswordVault.VaultApp.V2"
        )
    except Exception:
        pass

    # Resolve the saved/system theme before the first frame is painted.
    base_theme = get_theme()
    base_colors = get_theme_colors(base_theme)

    app = QApplication(sys.argv)
    main_container = QMainWindow()
    main_container.setWindowTitle("Password Vault")
    splash = BootSplash(
        main_container,
        is_dark=base_theme == "dark",
        foreground=base_colors["fg"],
    )
    main_container.setCentralWidget(splash)
    main_container.showMaximized()
    app.processEvents()
    splash.set_status("Loading security components...")
    app.processEvents()
    import sqlite3
    import logging
    import os
    import threading


    from core.app_context import logger, get_resource_path
    from core.config import DB_FILE, MAX_WRONG_ATTEMPTS, LOGIN_LOCKOUT_SECONDS
    from core.database import (
        init_db,
        migrate_old_db_if_any,
        load_salt,
        fetch_all_entries,
        fetch_entries_for_backup,
        init_verifier,
        has_master_password_verifier,
        verify_master_password,
        migrate_decoy_passwords_schema,
        migrate_vault_columns,
        get_kdf_params, set_kdf_params,
        get_login_lockout_remaining, clear_failed_login_attempts, increment_failed_login_attempts,
        backfill_vault_columns,
        auto_purge_expired_deleted,
    )
    app.processEvents()

    from core.crypto import derive_key, build_fernet, decrypt_entry, default_kdf_params
    from core.rekey import upgrade_kdf_if_needed
    from core.database import bind_session_key, unbind_session_key, encrypt_plain_meta
    from core import secretkey
    from core.crypto import SecretKeyRequired, kdf_is_current
    app.processEvents()

    from gui.secret_key_ui import recover_with_secret_key, maybe_suggest_secret_key
    from core.backup import find_latest_backup, auto_export_backup
    from gui.restore_flow import restore_backup_with_prompts
    from core.utils import anti_debug, set_app_icon
    app.processEvents()

    from gui.modern_dialogs import show_error, show_info, ask_yesno, ask_string
    from gui.toast import show_toast
    from core.decoy import build_decoy_fernet
    app.processEvents()

    from core.decoy_manager import (
        check_decoy_password,
        add_decoy_password,
        load_decoy_passwords,
        backfill_decoy_password_hashes
    )
    from core.audit import log_login_event, log_event
    from core.database import get_force_reset_flag
    app.processEvents()

    from gui.dialogs import MasterPasswordDialog
    from gui.auth_controller import change_master_password
    from gui.modern_dialogs import show_warning

    # One copy at a time: a second unlocked copy could keep writing with an old key after a re-key.
    from core.instance_lock import SingleInstance
    from core.config import APP_DIR as _APP_DIR
    instance_guard = SingleInstance(os.path.join(str(_APP_DIR), "app.lock"))
    if not instance_guard.acquire():
        from PyQt6.QtWidgets import QMessageBox
        QMessageBox.warning(None, "Password Vault",
                            "Password Vault is already running.\n\nClose the other window first.")
        return

    # Set Global Application Icon (Title Bar + Taskbar)
    from core.app_context import get_resource_path
    # Prefer .ico (multi-size) → looks sharp at all DPIs on Windows
    ico_path = get_resource_path("assets/app_icon.ico")
    png_path = get_resource_path("assets/app_icon_sharp.png")
    if os.path.exists(ico_path):
        app_icon = QIcon(ico_path)
    elif os.path.exists(png_path):
        app_icon = QIcon(png_path)
    else:
        app_icon = QIcon()
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    # Global stylesheet setting for standard widgets
    app.setStyleSheet(f"""
        QWidget {{
            font-family: 'Segoe UI';
        }}
        QMessageBox {{
            background-color: {base_colors['bg_secondary']};
        }}
        QMessageBox QLabel {{
            color: {base_colors['fg']};
        }}
    """)

    splash.set_status("Preparing your vault...")
    app.processEvents()

    # Detect/move a legacy working-directory DB before deciding whether this
    # is a new database; otherwise its KDF could be overwritten as new.
    migrate_old_db_if_any()
    app.processEvents()
    is_new_database = not os.path.exists(DB_FILE)
    init_db()
    app.processEvents()
    if is_new_database:
        set_kdf_params(default_kdf_params())          # new vaults start on Argon2id
    migrate_decoy_passwords_schema()
    app.processEvents()
    migrate_vault_columns()
    app.processEvents()

    # The DB file is created before the user sets a master password. Treat an
    # empty, unverified vault as setup-incomplete so closing the app during
    # first-run setup does not strand the user at a password-entry screen.
    is_fresh_install = (
        not has_master_password_verifier()
        and not fetch_entries_for_backup(fake=False)
    )
    
    # Auto-purge Recycle Bin entries older than 30 days
    try:
        purged = auto_purge_expired_deleted(days=30)
        if purged:
            logger.info(f"Auto-purged {purged} expired Recycle Bin entries (30-day rule).")
    except Exception:
        pass

    # One-time fix: reset recycle bin entries that have incorrect/old dates
    # (from imports or old soft-delete code that didn't stamp deletion time)
    try:
        import sqlite3 as _sqlite3
        from datetime import datetime, timezone, timedelta
        _now = datetime.now(timezone.utc)
        _cutoff = (_now - timedelta(days=29)).isoformat()  # entries with < 1 day left get reset
        _conn = _sqlite3.connect(DB_FILE)
        try:
            _c = _conn.cursor()
            for _tbl in ["entries", "entries_aux"]:
                _c.execute(
                    f"UPDATE {_tbl} SET updated_at = ? WHERE is_deleted = 1 AND (updated_at IS NULL OR updated_at <= ?)",
                    (_now.isoformat(), _cutoff)
                )
            _conn.commit()
        finally:
            _conn.close()
    except Exception as _fix_err:
        logger.warning(f"Recycle bin date reset skipped: {_fix_err}")

    
    from gui.login_screen import ModernLoginScreen
    from gui.main_window import VaultGUI
    from gui.onboarding import OnboardingScreen

    # Set app icon for the container — use the same sharp icon
    if not app_icon.isNull():
        main_container.setWindowIcon(app_icon)

    current_vault_gui = None

    def handle_login(password):
        nonlocal current_vault_gui
        
        # =================================================
        # 🎭 2. DECOY CHECK
        # =================================================
        if check_decoy_password(password):
             unbind_session_key()
             from core.decoy import log_decoy_access
             log_decoy_access(source="login_screen")
             log_event("DECOY_LOGIN", "Decoy vault opened from the login screen")
             
             fake_fernet = build_decoy_fernet("fake_vault", load_salt())
             backfill_vault_columns(fake_fernet, fake=True)

             current_vault_gui = VaultGUI(
                 fake_fernet,
                 fake_mode=True, 
                 on_logout=handle_logout
             )
             current_vault_gui.showMaximized()
             main_container.hide()
             return

        remaining = get_login_lockout_remaining()
        if remaining:
            target = main_container.centralWidget() or main_container
            if hasattr(target, "update_login_lockout"):
                target.update_login_lockout(remaining)
            else:
                show_toast(target, f"Login temporarily locked. Try again in {remaining}s.", toast_type="error", duration=4000)
            return

        # =================================================
        # 🔐 3. REAL MASTER PASSWORD
        # =================================================
        try:
            # IMPORTANT: Reload salt from DB in case it was just restored
            current_salt = load_salt()
            kdf_params = get_kdf_params()
            login_secret = None
            secret_was_typed = False
            if kdf_params.get("sk"):
                login_secret = secretkey.load_local_secret()
                if not login_secret:
                    staged = secretkey.load_staged_secret()      # crash-window recovery
                    if staged and _secret_opens_vault(password, current_salt, kdf_params, staged):
                        login_secret = staged
                        secret_was_typed = True                  # cache it properly after sign-in
                if not login_secret:
                    secret_was_typed = True
                    target = main_container.centralWidget() or main_container
                    login_secret = recover_with_secret_key(
                        target, "This device does not have a locally saved Secret Key.")
                    if not login_secret:
                        return      # cancelled - not counted as a failed attempt
            key = derive_key(password, current_salt, params=kdf_params, secret=login_secret)
            fernet = build_fernet(key)

            # Validate a saved verifier when available. Legacy vaults did not
            # always have one, so validate against all rows, including recycle
            # bin entries, before creating it for the first time.
            all_rows = fetch_entries_for_backup(fake=False)
            if has_master_password_verifier():
                if not verify_master_password(fernet):
                    raise ValueError("Invalid master password")
            elif all_rows:
                # Verify the key against ANY entry. After a restore the oldest
                # rows can be leftovers encrypted under the previous vault key,
                # so checking rows[0] alone would reject a correct password.
                decodable = False
                for _, _, blob, _, _ in all_rows:
                    try:
                        decrypt_entry(fernet, blob)
                        decodable = True
                        break
                    except Exception:
                        continue

                if not decodable:
                    raise ValueError("Invalid password - decryption failed")

            # Initialize a verifier after successful legacy validation, or for
            # a genuinely empty vault created by this login.
            init_verifier(fernet)
            clear_failed_login_attempts()
            log_event("LOGIN_OK", "Master password accepted")
            if login_secret:
                try:
                    if secret_was_typed:
                        secretkey.save_local_secret(login_secret)   # remember it on this device
                    else:
                        secretkey.upgrade_local_secret_protection() # old plain file -> DPAPI
                except Exception:
                    logger.warning("Could not store the Secret Key on this device; "
                                   "the Emergency Kit key will be asked again next time")
            # Upgrade legacy decoy records that predate indexed password hashes.
            backfill_decoy_password_hashes(fernet)

            # Silent security upgrade: a legacy PBKDF2 vault is re-keyed to the
            # memory-hard default while the master password is in hand. Must run
            # BEFORE anything else captures `fernet` (alert e-mail thread, GUI).
            kdf_upgraded = False
            upgrade_now = True
            if not kdf_is_current(get_kdf_params()):
                upgrade_now = ask_yesno(
                    main_container.centralWidget() or main_container,
                    "Security upgrade available",
                    "Your vault can be upgraded to the stronger Argon2id key protection used by this "
                    "version. This is a ONE-WAY change: older versions of the app will no longer open "
                    "the vault afterwards.\n\nIt is a good idea to copy your vault folder before "
                    "upgrading.",
                    yes_label="Upgrade now", no_label="Later")
            if upgrade_now:
                fernet, kdf_upgraded = upgrade_kdf_if_needed(
                    password, fernet, DB_FILE, get_kdf_params(), current_salt, log=logger.warning,
                    secret=login_secret)
            if kdf_upgraded:
                log_event("KDF_UPGRADED", "Vault upgraded to the memory-hard Argon2id key derivation")
                try:
                    auto_export_backup(fernet)        # rolling backup must not stay on the weak KDF
                except Exception:
                    logger.warning("Backup refresh after KDF upgrade failed")
            bind_session_key(fernet)             # encrypted metadata (e-mail, name, categories) opens now
            try:
                encrypt_plain_meta(fernet)       # one-time migration of older plaintext values
            except Exception:
                logger.warning("Metadata encryption migration skipped", exc_info=True)
            rows = fetch_all_entries(fake=False)
            is_first_run = len(all_rows) == 0

            try:
                from core.prefs import save_last_login
                save_last_login()

                def on_email_fail(err_msg):
                    try:
                        # Use the active window for toast
                        target = current_vault_gui if current_vault_gui else main_container
                        QTimer.singleShot(0, lambda: show_toast(
                            target, 
                            f"✉️ Alert Failed: {err_msg}", 
                            toast_type="error", 
                            duration=4000
                        ))
                    except Exception:
                        pass

                threading.Thread(
                    target=log_login_event,
                    args=("LOGIN",),
                    kwargs={"fernet": fernet, "failed_callback": on_email_fail},
                    daemon=True
                ).start()
            except Exception:
                pass

            if get_force_reset_flag():
                # Use current central widget of main_container or main_container itself
                target = main_container.centralWidget() or main_container
                show_warning(
                    target,
                    "⚠️ Security Alert",
                    "Emergency Lockdown was triggered.\n\n"
                    "You MUST change your Master Password to continue."
                )
                
                class TempController:
                    def __init__(self, r, f):
                        self.root_window = r
                        self.fernet = f
                        self.fake_mode = False
                
                temp_ctrl = TempController(target, fernet)
                change_master_password(target, fernet, temp_ctrl)
                
                if get_force_reset_flag():
                    show_error(target, "Access Denied", "Password change required.")
                    # Return to login screen
                    ModernLoginScreen(main_container, handle_login, is_fresh_install=is_fresh_install)
                    return
                
                password = None
                fernet = temp_ctrl.fernet

            backfill_vault_columns(fernet, fake=False)

            def _kdf_upgrade_notice():
                try:
                    if kdf_upgraded and current_vault_gui is not None:
                        show_toast(
                            current_vault_gui,
                            "Security upgrade complete: your vault now uses memory-hard Argon2id key "
                            "protection. A stolen vault file is far harder to crack.",
                            toast_type="success", duration=7000)
                except Exception:
                    pass

            if is_first_run:
                def on_onboarding_complete():
                    nonlocal current_vault_gui
                    current_vault_gui = VaultGUI(
                        fernet,
                        fake_mode=False,
                        on_logout=handle_logout,
                        on_check_updates=check_for_updates,
                        update_state=update_state,
                    )
                    current_vault_gui.showMaximized()
                    main_container.hide()
                    QTimer.singleShot(0, resume_pending_update_after_login)
                
                OnboardingScreen(main_container, fernet, on_complete=on_onboarding_complete)
            else:
                current_vault_gui = VaultGUI(
                    fernet,
                    fake_mode=False,
                    on_logout=handle_logout,
                    on_check_updates=check_for_updates,
                    update_state=update_state,
                )
                current_vault_gui.showMaximized()
                main_container.hide()
                QTimer.singleShot(0, resume_pending_update_after_login)
                QTimer.singleShot(1500, _kdf_upgrade_notice)
                def _suggest_secret_key():
                    try:
                        if current_vault_gui is not None and current_vault_gui.isVisible():
                            maybe_suggest_secret_key(current_vault_gui)
                    except Exception:
                        logger.warning("Secret Key suggestion skipped", exc_info=True)
                QTimer.singleShot(3500, _suggest_secret_key)
            return

        except SecretKeyRequired:
            target = main_container.centralWidget() or main_container
            show_error(target, "Secret Key required",
                      "This vault needs its Secret Key as well as the master password.")
            return

        except ValueError:
            wrong_attempts = increment_failed_login_attempts()
            log_event("LOGIN_FAILED", f"Wrong master password (consecutive failure {wrong_attempts})")
            target = main_container.centralWidget() or main_container
            if wrong_attempts >= MAX_WRONG_ATTEMPTS:
                lock_secs = max(get_login_lockout_remaining(), LOGIN_LOCKOUT_SECONDS)
                log_event("LOGIN_LOCKOUT", f"Login locked for {lock_secs}s after repeated failures")
                show_toast(target, f"Login temporarily locked for {lock_secs} seconds.", toast_type="error", duration=5000)
                if hasattr(target, "update_login_lockout"):
                    target.update_login_lockout()
                elif hasattr(target, 'pw_entry'):
                    target.pw_entry.clear()
                    target.pw_entry.setEnabled(False)
                    QTimer.singleShot(lock_secs * 1000, lambda: target.pw_entry.setEnabled(True))
                return
            else:
                show_toast(
                    target, 
                f"❌ Wrong password. ({MAX_WRONG_ATTEMPTS - wrong_attempts} attempts left)",
                    toast_type="error", 
                    duration=3000
                )
                # Clear the password field and shake the card
                if hasattr(target, 'pw_entry'):
                    target.pw_entry.clear()
                    target.pw_entry.setFocus()
                if hasattr(target, 'shake_error'):
                    target.shake_error()

        except Exception as e:
            target = main_container.centralWidget() or main_container
            # Details go to the log only; never show raw exception text.
            logger.error("Unexpected login error: %s", type(e).__name__, exc_info=True)
            show_error(
                target,
                "Login Error",
                "An unexpected error occurred during login. Please try again."
            )
            # Re-init login screen in same container
            ModernLoginScreen(main_container, handle_login)
            # Return to the login screen in a regular, resizable window. The
            # vault may have been maximized, but that should not force the
            # login window to maximize again after a minimize/auto-lock cycle.
            main_container.showNormal()
            main_container.resize(900, 820)

    def handle_logout():
        """Handle logout - return to login screen"""
        nonlocal current_vault_gui

        unbind_session_key()                 # the metadata key must not outlive the session
        try:
            from core.audit import log_event
            log_event("LOGOUT", "User logged out")
        except Exception:
            pass
            
        from gui.theme import get_theme, get_theme_colors
        bg_color = get_theme_colors(get_theme())['bg']
        main_container.setStyleSheet(f"QMainWindow {{ background-color: {bg_color}; }}")
        
        ModernLoginScreen(main_container, handle_login, is_fresh_install=is_fresh_install, has_backup=False)
        
        # Every logout/lock path returns through this callback. Keep the
        # unlock screen maximized regardless of the state reported by the
        # vault window during its close transition.
        main_container.showMaximized()
        QApplication.processEvents()  # Force paint to happen immediately
        
        if current_vault_gui:
            vault_to_close = current_vault_gui
            current_vault_gui = None
            # Keep old window alive for 150ms behind the new one to prevent desktop flashing
            QTimer.singleShot(100, vault_to_close.hide)
            QTimer.singleShot(150, vault_to_close.close)
            
        # Closing the old maximized vault can cause Windows to rearrange
        # top-level windows. Reassert the login window state after it closes.
        QTimer.singleShot(200, main_container.showMaximized)
        QTimer.singleShot(220, main_container.activateWindow)

    # Initial screen — tell it whether a cloud backup was found
    backup_path = find_latest_backup() if is_fresh_install else None
    _has_backup = bool(backup_path and os.path.exists(backup_path))

    # Allow enough animation frames after synchronous startup work so the
    # loading state is visibly animated even on a very fast launch.
    while splash.animation_frames < 36:
        splash_wait = QEventLoop()
        QTimer.singleShot(45, splash_wait.quit)
        splash_wait.exec()

    login_screen = ModernLoginScreen(
        main_container, handle_login,
        is_fresh_install=is_fresh_install,
        has_backup=_has_backup
    )
    QTimer.singleShot(50, main_container.activateWindow)

    if is_fresh_install and _has_backup:
        def start_restore():
            nonlocal login_screen
            msg = (
                "Welcome back!\n\n"
                f"We found a vault backup here:\n{backup_path}\n\n"
                "Would you like to restore it now? You will need the backup's master password "
                "and, if enabled, its Secret Key and 2FA code."
            )
            if ask_yesno(main_container, "Vault Backup Found", msg,
                         yes_label="Yes, Restore Now", no_label="Start Fresh",
                         accent_type="info"):
                def handle_restore_login(password):
                    try:
                        count = restore_backup_with_prompts(
                            main_container, password, backup_path
                        )
                        if count is None:
                            return
                        show_info(
                            main_container,
                            "Restore Successful",
                            f"Successfully restored {count} entries!",
                            type="success",
                        )
                        handle_login(password)
                    except ValueError:
                        show_error(
                            main_container,
                            "Restore Failed",
                            "Incorrect master password for this backup.",
                        )
                    except Exception as exc:
                        show_error(main_container, "Restore Failed", str(exc))

                login_screen.login_btn.setText("  Restore & Unlock")
                login_screen.sub_lbl.setText("Backup Restore Mode")
                login_screen.pw_lbl.setText("Enter Backup Password")
                login_screen.on_success = handle_restore_login
            else:
                login_screen = ModernLoginScreen(
                    main_container,
                    handle_login,
                    is_fresh_install=True,
                    has_backup=False,
                )
                QTimer.singleShot(50, main_container.showMaximized)

        QTimer.singleShot(1000, start_restore)

    # Check releases off the UI thread. The manifest and installer are both
    # authenticated before the installer is offered to the user.
    from PyQt6.QtCore import QThread, pyqtSignal
    import subprocess
    from core.update_service import check_for_update, download_verified_installer
    from core.config import APP_VERSION

    update_threads = []
    update_state = {"text": "Not checked yet", "kind": "neutral", "checking": False}
    check_active = False
    pending_update_manifest = None

    class UpdateWorker(QThread):
        completed = pyqtSignal(object, object)
        progress = pyqtSignal(int, object)

        def __init__(self, operation, *args, report_progress=False):
            super().__init__(app)
            self.operation = operation
            self.args = args
            self.report_progress = report_progress

        def run(self):
            try:
                if self.report_progress:
                    result = self.operation(
                        *self.args,
                        progress_callback=lambda downloaded, total: self.progress.emit(
                            downloaded, total
                        ),
                    )
                else:
                    result = self.operation(*self.args)
                self.completed.emit(result, None)
            except Exception as exc:
                self.completed.emit(None, exc)

    def keep_update_worker(worker):
        update_threads.append(worker)
        worker.finished.connect(lambda: update_threads.remove(worker) if worker in update_threads else None)
        worker.start()

    def set_update_state(text, kind="neutral", checking=False):
        update_state.update(text=text, kind=kind, checking=checking)
        if current_vault_gui is not None:
            current_vault_gui.set_app_update_state(text, kind, checking)

    def set_update_progress(downloaded, total):
        update_state.update(
            kind="downloading", checking=False, downloaded=downloaded, total=total
        )
        if current_vault_gui is not None:
            current_vault_gui.set_app_update_progress(downloaded, total)

    def begin_update_download(manifest, parent):
        set_update_state(f"Downloading Password Vault {manifest['version']}...", "downloading")
        worker = UpdateWorker(download_verified_installer, manifest, report_progress=True)
        worker.progress.connect(set_update_progress)

        def download_finished(path, error):
            if error:
                logger.warning("Verified update download failed: %s", error)
                set_update_state("Update download or verification failed", "error")
                show_error(parent, "Update Failed", f"The update could not be downloaded or verified.\n\n{error}")
                return
            set_update_state(f"Version {manifest['version']} is ready to install", "available")
            if not ask_yesno(
                parent,
                "Install Update",
                f"Password Vault {manifest['version']} is downloaded and its signature and checksum are valid.\n\n"
                "The Windows installer is not code-signed, so Windows SmartScreen may show an unknown-publisher warning.\n\n"
                "Run the installer now? You may be asked to approve the Windows installer.",
                yes_label="Install Update",
                no_label="Later",
                accent_type="info",
            ):
                return
            try:
                subprocess.Popen(
                    [path, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"],
                    close_fds=True,
                )
                app.quit()
            except OSError as exc:
                show_error(parent, "Could Not Start Installer", str(exc))

        worker.completed.connect(download_finished)
        keep_update_worker(worker)

    def resume_pending_update_after_login():
        nonlocal pending_update_manifest
        if (
            pending_update_manifest is None
            or current_vault_gui is None
            or current_vault_gui.fake_mode
        ):
            return
        manifest = pending_update_manifest
        pending_update_manifest = None
        current_vault_gui.show_settings()
        QTimer.singleShot(
            250,
            lambda: begin_update_download(manifest, current_vault_gui)
            if current_vault_gui is not None and not current_vault_gui.fake_mode
            else None,
        )

    def open_update_settings(manifest, parent):
        nonlocal pending_update_manifest
        if current_vault_gui is not None and not current_vault_gui.fake_mode:
            current_vault_gui.show_settings()
            QTimer.singleShot(
                250, lambda: begin_update_download(manifest, current_vault_gui)
            )
            return

        # Update checks can finish while the login screen is still visible.
        # Honor the user's choice after a real vault session opens.
        pending_update_manifest = manifest
        show_info(
            parent,
            "Sign In to Update",
            "After you sign in to your real vault, Settings will open and the verified update will download.",
        )

    def update_check_finished(manifest, error, parent, interactive):
        nonlocal check_active
        check_active = False
        if error:
            logger.debug("Release check unavailable: %s", error)
            set_update_state("Could not check for updates. Check your internet and try again.", "error")
            if interactive:
                show_error(parent, "Update Check Failed", "Could not check for updates. Check your internet connection and try again.")
            return
        if manifest is None:
            set_update_state(f"You're up to date - v{APP_VERSION}", "current")
            if interactive:
                show_info(parent, "No Updates Available", f"You're already using the latest version (v{APP_VERSION}).")
            return
        set_update_state(f"Version {manifest['version']} is available", "available")
        if ask_yesno(
            parent,
            "Password Vault Update Available",
            f"Version {manifest['version']} is available.\n\n"
            "Open Settings to download it. Download progress will appear in the Updates box.",
            yes_label="Open Settings",
            no_label="Later",
            accent_type="info",
        ):
            open_update_settings(manifest, parent)

    def check_for_updates(parent=None, interactive=True):
        nonlocal check_active
        parent = parent or current_vault_gui or main_container
        if check_active:
            if interactive:
                show_info(parent, "Update Check", "An update check is already running. Please wait for it to finish.")
            return
        check_active = True
        set_update_state("Checking for updates...", "checking", checking=True)
        worker = UpdateWorker(check_for_update)
        worker.completed.connect(
            lambda manifest, error: update_check_finished(
                manifest, error, parent, interactive
            )
        )
        keep_update_worker(worker)

    QTimer.singleShot(5000, lambda: check_for_updates(main_container, interactive=False))

    try:
        sys.exit(app.exec())
    except Exception as e:
        logger.error(f"Mainloop error: {e}")
        raise


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        try:
            from core.app_context import logger
            logger.critical("Fatal application error", exc_info=True)
        except Exception:
            pass
        try:
            from PyQt6.QtWidgets import QMessageBox
            msg_box = QMessageBox()
            msg_box.setIcon(QMessageBox.Icon.Critical)
            msg_box.setWindowTitle("Critical Error")
            msg_box.setText(f"Application crashed:\n{e}")
            msg_box.exec()
        except Exception:
            pass
        raise
