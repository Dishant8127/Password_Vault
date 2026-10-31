import base64
import gc
import json
import os
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from cryptography.fernet import Fernet

from core import backup, database, decoy_manager
from core.crypto import build_fernet, derive_key, decrypt_entry, encrypt_entry
from core.otp import generate_otp_secret, get_totp
from gui import auth_controller


class IsolatedVaultTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(prefix="vault_security_test_")
        self.addCleanup(self._cleanup_temp_dir)
        self.db_path = str(Path(self.temp_dir.name) / "vault.db")
        self.patches = [
            patch.object(database, "DB_FILE", self.db_path),
            patch.object(database, "APP_DIR", self.temp_dir.name),
            patch.object(database, "secure_file_permissions", lambda *a, **k: True),
            patch.object(backup, "DB_FILE", self.db_path),
            patch.object(backup, "secure_file_permissions", lambda *a, **k: True),
            patch.object(decoy_manager, "DB_FILE", self.db_path),
            patch.object(auth_controller, "DB_FILE", self.db_path),
        ]
        for active_patch in self.patches:
            active_patch.start()
            self.addCleanup(active_patch.stop)
        database.init_db()
        database.set_kdf_iterations(200_000)
        self.master_password = "Synthetic Test Master 492!"
        self.salt = database.load_salt()
        self.fernet = build_fernet(
            derive_key(self.master_password, self.salt, database.get_kdf_iterations())
        )

    def _cleanup_temp_dir(self):
        for attempt in range(5):
            gc.collect()
            try:
                self.temp_dir.cleanup()
                return
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.05)


class KdfBoundsTests(IsolatedVaultTest):
    def test_database_and_derivation_reject_out_of_range_costs(self):
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute(
                "UPDATE meta SET v = ? WHERE k = 'kdf_iterations'",
                ("999999999999",),
            )
            conn.commit()
        with self.assertRaises(ValueError):
            database.get_kdf_iterations()
        with self.assertRaises(ValueError):
            derive_key("synthetic", os.urandom(16), 999999999999)
        with self.assertRaises(ValueError):
            database.set_kdf_iterations(99_999)


class LoginLockoutTests(IsolatedVaultTest):
    def test_lockout_persists_and_can_be_cleared(self):
        for _ in range(database.MAX_WRONG_ATTEMPTS):
            database.increment_failed_login_attempts()
        self.assertGreater(database.get_login_lockout_remaining(), 0)
        database.clear_failed_login_attempts()
        self.assertEqual(database.get_login_lockout_remaining(), 0)

    def test_otp_lockout_persists_and_can_be_cleared(self):
        for _ in range(database.MAX_OTP_ATTEMPTS):
            database.increment_failed_otp_attempts()
        self.assertGreater(database.get_otp_lockout_remaining(), 0)
        database.clear_failed_otp_attempts()
        self.assertEqual(database.get_otp_lockout_remaining(), 0)


class FilePermissionTests(IsolatedVaultTest):
    def test_app_data_directory_is_restricted(self):
        self.assertTrue(database.secure_app_directory_permissions())
        if os.name != "nt":
            mode = os.stat(self.temp_dir.name).st_mode & 0o777
            self.assertEqual(mode, 0o700)

    def test_permission_failure_is_reported(self):
        self.patches[2].stop()
        with (
            patch.object(database.platform, "system", return_value="Linux"),
            patch.object(database.os, "chmod", side_effect=PermissionError),
        ):
            self.assertFalse(database.secure_file_permissions(self.db_path))

    def test_database_initialization_refuses_unprotected_data_directory(self):
        with patch.object(database, "secure_app_directory_permissions", return_value=False):
            with self.assertRaises(PermissionError):
                database.init_db()


class BackupTwoFactorTests(IsolatedVaultTest):
    def _create_otp_backup(self):
        database.add_entry_db(self.fernet, {"service": "Synthetic", "password": "entry"})
        secret = generate_otp_secret()
        database.save_security_value(
            "otp_secret", encrypt_entry(self.fernet, {"otp_secret": secret})
        )
        database.save_recovery_codes(["T7Q4-M9W2"])
        path = backup.auto_export_backup(
            self.fernet, out_dir=os.path.join(self.temp_dir.name, "backups")
        )
        return path, secret

    def test_restore_rejects_missing_or_wrong_otp_without_mutation(self):
        path, _secret = self._create_otp_backup()
        database.add_entry_db(self.fernet, {"service": "Keep", "password": "current"})
        count_before = len(database.fetch_entries_for_backup())
        with patch.object(backup, "auto_export_backup", lambda *a, **k: None):
            with self.assertRaises(backup.Requires2FAError):
                backup.restore_from_vault(self.master_password, path, clear_existing=True)
            for _ in range(database.MAX_OTP_ATTEMPTS):
                with self.assertRaises(backup.Invalid2FAError):
                    backup.restore_from_vault(
                        self.master_password, path, clear_existing=True, otp_code="000000"
                    )
            self.assertGreater(database.get_otp_lockout_remaining(), 0)
        self.assertEqual(len(database.fetch_entries_for_backup()), count_before)

    def test_restore_accepts_totp_and_recovery_code_once(self):
        path, secret = self._create_otp_backup()
        with patch.object(backup, "auto_export_backup", lambda *a, **k: None):
            backup.restore_from_vault(
                self.master_password, path, clear_existing=True,
                otp_code=get_totp(secret).now(),
            )
        self.assertEqual(len(database.fetch_entries_for_backup()), 1)
        self.assertEqual(database.get_otp_lockout_remaining(), 0)

        # A second export provides a fresh recovery code for its matching backup.
        second_path = backup.auto_export_backup(
            self.fernet, out_dir=os.path.join(self.temp_dir.name, "backups2")
        )
        with patch.object(backup, "auto_export_backup", lambda *a, **k: None):
            backup.restore_from_vault(
                self.master_password, second_path, clear_existing=True,
                otp_code="T7Q4-M9W2",
            )
        self.assertEqual(database.count_recovery_codes(), 0)

    def test_restore_rejects_unbounded_backup_kdf_metadata(self):
        path = Path(self.temp_dir.name) / "malformed.vault"
        path.write_text(json.dumps({
            "salt_b64": base64.b64encode(self.salt).decode("ascii"),
            "token_b64": base64.b64encode(b"not-a-token").decode("ascii"),
            "kdf_iterations": 999999999999,
        }), encoding="utf-8")
        with self.assertRaises(ValueError):
            backup.restore_from_vault(self.master_password, str(path))


class MasterPasswordRotationTests(IsolatedVaultTest):
    def _run_rotation(self, controller, current_password, new_password):
        class Dialog:
            calls = 0

            def __init__(self, *args, **kwargs):
                Dialog.calls += 1
                self.result = current_password if Dialog.calls == 1 else new_password

        with (
            patch.object(auth_controller, "MasterPasswordDialog", Dialog),
            patch.object(auth_controller, "show_toast"),
            patch.object(auth_controller, "auto_export_backup"),
            patch.object(auth_controller, "rotate_backups"),
            patch.object(auth_controller, "set_force_reset_flag"),
        ):
            auth_controller.change_master_password(None, controller.fernet, controller)

    def test_rotation_reencrypts_history_and_rolls_back_corrupt_history(self):
        database.init_verifier(self.fernet)
        entry_id = database.add_entry_db(
            self.fernet, {"service": "Synthetic", "password": "current-entry"}
        )
        database.save_password_history(self.fernet, entry_id, "synthetic-old-entry")
        controller = SimpleNamespace(
            fernet=self.fernet, fake_mode=False
        )
        new_password = "Synthetic New Master 583!"
        self._run_rotation(controller, self.master_password, new_password)
        new_fernet = controller.fernet
        self.assertFalse(hasattr(controller, "master_password"))
        self.assertEqual(
            database.get_password_history(new_fernet, entry_id)[0]["password"],
            "synthetic-old-entry",
        )
        self.assertEqual(
            decrypt_entry(new_fernet, database.fetch_entries_for_backup()[0][2])["password"],
            "current-entry",
        )

        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute(
                "UPDATE password_history SET password_enc = ? WHERE entry_id = ?",
                (b"corrupt-token", entry_id),
            )
            conn.commit()
        salt_before = database.load_salt()
        self._run_rotation(controller, new_password, "Another Synthetic Master 824!")
        self.assertEqual(database.load_salt(), salt_before)
        self.assertEqual(
            decrypt_entry(new_fernet, database.fetch_entries_for_backup()[0][2])["password"],
            "current-entry",
        )

    def test_rotation_rolls_back_if_smtp_secret_cannot_be_reencrypted(self):
        database.init_verifier(self.fernet)
        database.add_entry_db(self.fernet, {"service": "Synthetic", "password": "keep"})
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO meta (k, v) VALUES ('smtp_password', ?)",
                ("gAAAA-corrupt-token",),
            )
            conn.commit()
        controller = SimpleNamespace(
            master_password=self.master_password, fernet=self.fernet, fake_mode=False
        )
        salt_before = database.load_salt()
        self._run_rotation(controller, self.master_password, "Synthetic New Master 583!")
        self.assertEqual(database.load_salt(), salt_before)
        self.assertEqual(
            decrypt_entry(self.fernet, database.fetch_entries_for_backup()[0][2])["password"],
            "keep",
        )

    def test_rotation_rolls_back_if_decoy_secret_cannot_be_reencrypted(self):
        database.init_verifier(self.fernet)
        database.add_entry_db(self.fernet, {"service": "Synthetic", "password": "keep"})
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute(
                "INSERT INTO auth_aux (password_hash, password_enc, created_at, active) VALUES (?, ?, ?, 1)",
                ("synthetic-hash", b"corrupt-token", "2026-10-24T00:00:00Z"),
            )
            conn.commit()
        controller = SimpleNamespace(fernet=self.fernet, fake_mode=False)
        salt_before = database.load_salt()
        self._run_rotation(controller, self.master_password, "Synthetic New Master 583!")
        self.assertEqual(database.load_salt(), salt_before)
        self.assertEqual(
            decrypt_entry(self.fernet, database.fetch_entries_for_backup()[0][2])["password"],
            "keep",
        )


class SensitiveActionAuthTests(IsolatedVaultTest):
    def test_idle_lock_ends_session_and_requires_full_login(self):
        controller = SimpleNamespace(
            is_locked=False,
            _is_refreshing=False,
            logout=Mock(),
        )
        with patch.object(auth_controller, "ask_string") as password_prompt:
            self.assertFalse(auth_controller.lock_vault(controller, reason="idle"))
        controller.logout.assert_called_once_with()
        password_prompt.assert_not_called()

    def test_sensitive_action_denies_access_when_otp_verification_raises(self):
        database.init_verifier(self.fernet)
        class PasswordDialog:
            result = "Synthetic Test Master 492!"

            def __init__(self, *args, **kwargs):
                pass

        controller = SimpleNamespace(
            root_window=None,
            master_password=self.master_password,
            fernet=self.fernet,
            fake_mode=False,
        )
        with (
            patch.object(auth_controller, "MasterPasswordDialog", PasswordDialog),
            patch.object(auth_controller, "load_security_value", return_value=b"corrupt-otp"),
            patch.object(auth_controller, "decrypt_entry", side_effect=ValueError("bad OTP data")),
            patch.object(auth_controller, "show_error"),
            patch.object(auth_controller, "show_toast"),
        ):
            self.assertFalse(auth_controller.verify_user_identity(controller, "export backup"))


class BackupTransactionTests(IsolatedVaultTest):
    def test_import_rolls_back_entries_when_security_restore_fails(self):
        database.add_entry_db(self.fernet, {"service": "Incoming", "password": "incoming-secret"})
        path = backup.auto_export_backup(
            self.fernet, out_dir=os.path.join(self.temp_dir.name, "backup-source")
        )
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("DELETE FROM entries")
            conn.commit()
        before = len(database.fetch_entries_for_backup())
        with patch.object(backup, "restore_security_import", side_effect=RuntimeError("synthetic restore failure")):
            with self.assertRaises(RuntimeError):
                backup.import_encrypted_file(self.fernet, path, restore_settings=True)
        self.assertEqual(len(database.fetch_entries_for_backup()), before)

    def test_full_restore_rolls_back_clear_and_insert_on_settings_failure(self):
        path = backup.auto_export_backup(
            self.fernet, out_dir=os.path.join(self.temp_dir.name, "full-restore-source")
        )
        database.add_entry_db(self.fernet, {"service": "Keep", "password": "current"})
        before = len(database.fetch_entries_for_backup())
        with patch.object(backup, "restore_security_import", side_effect=RuntimeError("synthetic restore failure")):
            with self.assertRaises(RuntimeError):
                backup.restore_from_vault(self.master_password, path, clear_existing=True)
        self.assertEqual(len(database.fetch_entries_for_backup()), before)


class SecretHandlingTests(IsolatedVaultTest):
    def test_smtp_update_requires_master_password_and_stores_encrypted_value(self):
        import update_smtp

        database.init_verifier(self.fernet)
        user_input = patch.object(update_smtp, "input", return_value="qa@example.invalid")
        password_inputs = patch.object(
            update_smtp.getpass, "getpass",
            side_effect=["synthetic-smtp-app-password", self.master_password],
        )
        with user_input, password_inputs:
            self.assertEqual(update_smtp.update_smtp_credentials(), 0)
        self.assertEqual(
            database.get_smtp_credentials(self.fernet),
            ("qa@example.invalid", "synthetic-smtp-app-password"),
        )

        user_input = patch.object(update_smtp, "input", return_value="other@example.invalid")
        password_inputs = patch.object(
            update_smtp.getpass, "getpass",
            side_effect=["new-synthetic-password", "incorrect-master"],
        )
        with user_input, password_inputs:
            self.assertEqual(update_smtp.update_smtp_credentials(), 1)
        self.assertEqual(
            database.get_smtp_credentials(self.fernet),
            ("qa@example.invalid", "synthetic-smtp-app-password"),
        )

    def test_smtp_failure_does_not_log_or_return_server_details(self):
        import smtplib
        from core import mailer

        class FailingSMTP:
            def __init__(self, *args, **kwargs):
                pass

            def login(self, user, password):
                raise smtplib.SMTPAuthenticationError(535, b"synthetic-secret-detail")

        callbacks = []
        old_cwd = os.getcwd()
        test_cwd = Path(self.temp_dir.name) / "mailer-work"
        test_cwd.mkdir()
        try:
            os.chdir(test_cwd)
            with (
                patch.object(mailer, "get_smtp_credentials", return_value=("qa@example.invalid", "synthetic")),
                patch.object(mailer, "get_alert_email", return_value="recipient@example.invalid"),
                patch.object(mailer.smtplib, "SMTP_SSL", FailingSMTP),
            ):
                mailer._send_async("Test event", "Synthetic body", failed_callback=callbacks.append)
        finally:
            os.chdir(old_cwd)
        self.assertEqual(len(callbacks), 1)
        self.assertNotIn("synthetic-secret-detail", callbacks[0])
        self.assertFalse((test_cwd / "email_error.log").exists())


    def test_recovery_pdf_uses_aes256_and_removes_plaintext_temp_file(self):
        from pypdf import PdfReader
        from core.recovery_pdf import export_recovery_codes_pdf

        output = Path(self.temp_dir.name) / "recovery.pdf"
        export_recovery_codes_pdf(
            ["T7Q4-M9W2", "C3J8-R4P6"], str(output), "synthetic-pdf-password"
        )
        self.assertEqual(
            {p.name for p in Path(self.temp_dir.name).iterdir()},
            {"vault.db", "recovery.pdf"},
        )
        reader = PdfReader(str(output))
        self.assertTrue(reader.is_encrypted)
        self.assertTrue(reader.decrypt("synthetic-pdf-password"))
        encryption = reader.trailer["/Encrypt"]
        self.assertEqual(encryption["/CF"]["/StdCF"]["/CFM"], "/AESV3")
        self.assertIn("T7Q4-M9W2", reader.pages[0].extract_text())

    def test_emergency_kit_pdf_requires_strong_password_and_encrypts_the_key(self):
        from pypdf import PdfReader
        from core.recovery_pdf import export_emergency_kit_pdf

        output = Path(self.temp_dir.name) / "Password_Vault_Emergency_Kit.pdf"
        key = "PV1-ABCD-EFGH-JKLM-NPQR-STUV-WXYZ-2345"
        with self.assertRaisesRegex(ValueError, "strong PDF password"):
            export_emergency_kit_pdf(key, str(output), "short")
        with self.assertRaisesRegex(ValueError, "strong PDF password"):
            export_emergency_kit_pdf(key, str(output), "synthetic-pdf-password")
        pdf_password = "T7!mQ4#zL8@vP2"
        export_emergency_kit_pdf(key, str(output), pdf_password)

        self.assertEqual(
            {p.name for p in Path(self.temp_dir.name).iterdir()},
            {"vault.db", "Password_Vault_Emergency_Kit.pdf"},
        )
        reader = PdfReader(str(output))
        self.assertTrue(reader.is_encrypted)
        self.assertFalse(reader.decrypt("wrong-pdf-password"))
        self.assertTrue(reader.decrypt(pdf_password))
        self.assertEqual(reader.trailer["/Encrypt"]["/CF"]["/StdCF"]["/CFM"], "/AESV3")
        self.assertIn(key, reader.pages[0].extract_text())


if __name__ == "__main__":
    unittest.main()
