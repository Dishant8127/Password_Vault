"""Round 5: verified SMTP TLS everywhere, fail-closed Secret Key storage, long-password policy,
OTP lockout logic, legacy-folder migration."""
import glob
import os
import re
import smtplib
import sqlite3
import ssl
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import MagicMock, patch

from core import backup, config, database, mailer, secretkey, utils
from core.crypto import derive_key, build_fernet
from core.rekey import enable_secret_key
from gui import secret_key_ui
from test_security_controls import IsolatedVaultTest

ROOT = Path(__file__).resolve().parent.parent

WEAK_LONG = [
    "abcdefghijklmnopqrstuvwxyz", "qwertyuiopasdfghjklzxcvbnm", "passwordpasswordpassword!",
    "iloveyouiloveyouiloveyou1", "12345678901234567890123", "Password1234Password1234",
    "welcomewelcomewelcome2024", "administratoradministrator", "aaaaaaaaaaaaaaaaaaaaaaaaaa",
    "thequickbrownfoxjumpsoverthelazydog", "Admin@2024Admin@2024", "1q2w3e4r5t6y7u8i9o0p",
    "asdfghjklasdfghjkl12", "letmeinletmeinletmein!!", "correct horse battery staple",
]
GOOD = [
    "T7#kLp9!vQ2z", "m4Xr!Lq8@Zd2Wn", "Blue-Horse-Mountain-Tiger-42@", "tiger-plum-orbit-seven-lamp",
    "kX9#mP2$vL7@nQ4&wZ8!", "Quiet Maple Orbit Lantern 7731!", "Kj8mPq2xVn5T",
    "purple-giraffe-eats-cold-pizza-9",
]


class LongPasswordPolicyTests(unittest.TestCase):
    def test_long_but_guessable_passwords_are_rejected(self):
        accepted = [p for p in WEAK_LONG if utils.is_master_password_acceptable(p)]
        self.assertEqual(accepted, [])

    def test_genuinely_good_passwords_and_passphrases_are_accepted(self):
        rejected = [p for p in GOOD if not utils.is_master_password_acceptable(p)]
        self.assertEqual(rejected, [])

    def test_random_password_with_symbols_is_not_penalised_for_its_symbols(self):
        self.assertTrue(utils.is_master_password_acceptable("T7#kLp9!vQ2z"))
        self.assertGreaterEqual(utils.own_content_length("T7#kLp9!vQ2z"), utils.MIN_OWN_CONTENT)


class SmtpTlsEverywhereTests(unittest.TestCase):
    def test_no_module_opens_an_smtp_connection_itself_except_mailer(self):
        offenders = []
        for path in glob.glob(str(ROOT / "**" / "*.py"), recursive=True):
            rel = os.path.relpath(path, ROOT).replace("\\", "/")
            if rel.startswith(("tests/", "venv/", "build/", "dist/")) or rel == "core/mailer.py" or rel in ("check_smtp.py",):
                continue
            text = open(path, encoding="utf-8").read()
            if re.search(r"smtplib\.SMTP(_SSL)?\(", text) or re.search(r"\.starttls\(\s*\)", text):
                offenders.append(rel)
        self.assertEqual(offenders, [])

    def test_test_connection_uses_the_verified_helper_and_reports_certificate_problems(self):
        text = (ROOT / "gui" / "smtp_config_dialog.py").read_text(encoding="utf-8")
        self.assertIn("open_verified_smtp_connection", text)
        self.assertIn("except ssl.SSLError", text)

    def test_verified_helper_uses_cert_required_for_both_paths(self):
        ssl_cls, plain = MagicMock(side_effect=OSError("465 blocked")), MagicMock()
        with patch.object(mailer.smtplib, "SMTP_SSL", ssl_cls), patch.object(mailer.smtplib, "SMTP", plain):
            mailer.open_verified_smtp_connection()
        ctx_a = ssl_cls.call_args.kwargs["context"]
        ctx_b = plain.return_value.starttls.call_args.kwargs["context"]
        for ctx in (ctx_a, ctx_b):
            self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
            self.assertTrue(ctx.check_hostname)

    def test_smtp_gate_uses_the_shared_otp_lockout(self):
        text = (ROOT / "gui" / "smtp_config_dialog.py").read_text(encoding="utf-8")
        self.assertIn("increment_failed_otp_attempts()", text)
        self.assertIn("get_otp_lockout_remaining()", text)
        self.assertIn("clear_failed_otp_attempts()", text)


def _fake_dpapi_ok(testcase):
    """Pretend to be Windows with a working DPAPI (reversible XOR stand-in)."""
    x = lambda b: bytes(c ^ 0x5A for c in b)
    stack = [patch.object(secretkey, "_IS_WINDOWS", True),
             patch.object(secretkey, "_dpapi_protect", x),
             patch.object(secretkey, "_dpapi_unprotect", x)]
    for p in stack:
        p.start()
        testcase.addCleanup(p.stop)


def _fake_dpapi_broken(testcase):
    def boom(_):
        raise OSError("DPAPI unavailable")
    stack = [patch.object(secretkey, "_IS_WINDOWS", True),
             patch.object(secretkey, "_dpapi_protect", boom),
             patch.object(secretkey, "_dpapi_unprotect", boom)]
    for p in stack:
        p.start()
        testcase.addCleanup(p.stop)


class SecretKeyFailClosedTests(IsolatedVaultTest):
    def _files(self):
        return sorted(n for n in os.listdir(self.temp_dir.name) if n.startswith("secret"))

    def test_with_working_dpapi_the_file_never_contains_the_key_in_clear(self):
        _fake_dpapi_ok(self)
        secret = secretkey.generate_secret()
        secretkey.save_local_secret(secret)
        self.assertEqual(secretkey.local_secret_mode(), "dpapi")
        raw = open(secretkey.secret_path(), "rb").read()
        self.assertNotIn(secret, raw)
        self.assertNotIn(secretkey.format_secret(secret).encode(), raw)
        self.assertEqual(secretkey.load_local_secret(), secret)

    def test_dpapi_failure_refuses_to_store_anything(self):
        _fake_dpapi_broken(self)
        ok, why = secretkey.storage_available()
        self.assertFalse(ok)
        self.assertIn("DPAPI", why)
        with self.assertRaises(secretkey.SecretKeyProtectionError):
            secretkey.save_local_secret(secretkey.generate_secret())
        self.assertEqual(self._files(), [])              # no plaintext fallback, no leftovers

    def test_failed_permission_restriction_removes_the_file(self):
        with patch.object(database, "secure_file_permissions", lambda *a, **k: False):
            with self.assertRaises(secretkey.SecretKeyProtectionError):
                secretkey.save_local_secret(secretkey.generate_secret())
        self.assertEqual(self._files(), [])

    def test_a_failed_overwrite_never_destroys_the_existing_working_key(self):
        old = secretkey.generate_secret()
        secretkey.save_local_secret(old)
        with patch.object(database, "secure_file_permissions", lambda *a, **k: False):
            with self.assertRaises(secretkey.SecretKeyProtectionError):
                secretkey.save_local_secret(secretkey.generate_secret())
        self.assertEqual(secretkey.load_local_secret(), old)
        self.assertEqual(self._files(), ["secret.key"])

    def test_file_written_by_another_windows_account_is_treated_as_missing(self):
        _fake_dpapi_ok(self)
        secretkey.save_local_secret(secretkey.generate_secret())
        def other_account(_):
            raise OSError("not your DPAPI blob")
        with patch.object(secretkey, "_dpapi_unprotect", other_account):
            self.assertIsNone(secretkey.load_local_secret())

    def test_enabling_the_secret_key_with_broken_dpapi_changes_nothing(self):
        database.init_verifier(self.fernet)
        database.add_entry_db(self.fernet, {"service": "A", "password": "x"})
        params, salt = database.get_kdf_params(), database.load_salt()
        _fake_dpapi_broken(self)
        with self.assertRaises(secretkey.SecretKeyProtectionError):
            enable_secret_key(self.master_password, self.fernet, self.db_path, params, salt,
                              secretkey.generate_secret())
        self.assertEqual(database.get_kdf_params(), params)
        self.assertEqual(database.load_salt(), salt)
        self.assertEqual(self._files(), [])

    def test_the_setup_flow_checks_storage_BEFORE_showing_the_emergency_kit(self):
        _fake_dpapi_broken(self)
        controller = MagicMock(fernet=self.fernet, fake_mode=False)
        with patch.object(secret_key_ui, "_show_kit") as kit, \
             patch.object(secret_key_ui, "ask_string") as ask, \
             patch.object(secret_key_ui, "show_error") as err:
            secret_key_ui.enable_secret_key_flow(controller)
        kit.assert_not_called()
        ask.assert_not_called()
        err.assert_called_once()
        self.assertIn("DPAPI", err.call_args.args[2])

    def test_an_old_plain_file_is_upgraded_when_dpapi_works_and_kept_when_it_does_not(self):
        secret = secretkey.generate_secret()
        with patch.object(secretkey, "_IS_WINDOWS", False):       # force the legacy 'plain' format on any OS
            secretkey.save_local_secret(secret)
        self.assertEqual(secretkey.local_secret_mode(), "plain")
        _fake_dpapi_broken(self)
        self.assertFalse(secretkey.upgrade_local_secret_protection())
        self.assertEqual(secretkey.load_local_secret(), secret)   # untouched, still works
        self.assertEqual(secretkey.local_secret_mode(), "plain")
        with patch.object(secretkey, "_dpapi_protect", lambda b: bytes(c ^ 1 for c in b)), \
             patch.object(secretkey, "_dpapi_unprotect", lambda b: bytes(c ^ 1 for c in b)):
            self.assertTrue(secretkey.upgrade_local_secret_protection())
            self.assertEqual(secretkey.local_secret_mode(), "dpapi")
            self.assertEqual(secretkey.load_local_secret(), secret)
            self.assertFalse(secretkey.upgrade_local_secret_protection())   # already protected

    def test_restore_still_succeeds_when_the_key_cannot_be_cached_locally(self):
        database.init_verifier(self.fernet)
        database.add_entry_db(self.fernet, {"service": "A", "password": "x"})
        secret = secretkey.generate_secret()
        f_sk = enable_secret_key(self.master_password, self.fernet, self.db_path,
                                 database.get_kdf_params(), database.load_salt(), secret)
        path = backup.auto_export_backup(f_sk, out_dir=self.temp_dir.name + "/bk")
        secretkey.delete_local_secret()
        _fake_dpapi_broken(self)
        backup.restore_from_vault(self.master_password, path, clear_existing=False, secret_key=secret)
        self.assertIsNone(secretkey.load_local_secret())          # not cached -> login will ask for the kit


class OtpLockoutLogicTests(IsolatedVaultTest):
    def test_lockout_after_max_failures_then_clear(self):
        self.assertEqual(database.get_otp_lockout_remaining(), 0)
        for _ in range(config.MAX_OTP_ATTEMPTS - 1):
            database.increment_failed_otp_attempts()
        self.assertEqual(database.get_otp_lockout_remaining(), 0)
        database.increment_failed_otp_attempts()
        remaining = database.get_otp_lockout_remaining()
        self.assertGreater(remaining, config.OTP_LOCKOUT_SECONDS - 5)
        self.assertLessEqual(remaining, config.OTP_LOCKOUT_SECONDS)
        database.clear_failed_otp_attempts()
        self.assertEqual(database.get_otp_lockout_remaining(), 0)

    def test_an_expired_lock_does_not_linger_and_counting_restarts(self):
        for _ in range(config.MAX_OTP_ATTEMPTS):
            database.increment_failed_otp_attempts()
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("UPDATE meta SET v=? WHERE k='otp_lock_started'",
                         (str(time.time() - config.OTP_LOCKOUT_SECONDS - 5),))
            conn.commit()
        self.assertEqual(database.get_otp_lockout_remaining(), 0)
        for _ in range(config.MAX_OTP_ATTEMPTS):
            database.increment_failed_otp_attempts()
        self.assertGreater(database.get_otp_lockout_remaining(), 0)

    def test_legacy_lock_without_start_time_is_capped_to_the_current_policy(self):
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('otp_lock_until', ?)",
                         (str(time.time() + 10_000),))
            conn.commit()
        self.assertLessEqual(database.get_otp_lockout_remaining(), config.OTP_LOCKOUT_SECONDS)
        self.assertGreater(database.get_otp_lockout_remaining(), 0)

    def test_garbage_lock_values_do_not_crash_or_lock(self):
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('otp_lock_started', 'junk')")
            conn.commit()
        self.assertEqual(database.get_otp_lockout_remaining(), 0)


class LegacyFolderMigrationTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)

    def _make(self, folder, names):
        (self.base / folder).mkdir(parents=True, exist_ok=True)
        for n in names:
            (self.base / folder / n).write_text(n)

    def test_existing_vault_is_moved_to_the_new_folder_with_all_its_files(self):
        self._make("password_vault", ["vault.db", "secret.key", "device.secret"])
        used = config.adopt_legacy_dir(self.base / "simple_vault", self.base / "password_vault",
                                       marker_suffixes=("vault.db",))
        self.assertEqual(used, self.base / "simple_vault")
        self.assertEqual(sorted(os.listdir(used)), ["device.secret", "secret.key", "vault.db"])
        self.assertFalse((self.base / "password_vault").exists())     # no stale copy left behind

    def test_nothing_to_migrate_returns_the_new_folder(self):
        used = config.adopt_legacy_dir(self.base / "simple_vault", self.base / "password_vault",
                                       marker_suffixes=("vault.db",))
        self.assertEqual(used, self.base / "simple_vault")
        self.make_old = self._make("password_vault", ["notes.txt"])    # old folder without vault data
        used = config.adopt_legacy_dir(self.base / "simple_vault", self.base / "password_vault",
                                       marker_suffixes=("vault.db",))
        self.assertEqual(used, self.base / "simple_vault")
        self.assertTrue((self.base / "password_vault" / "notes.txt").exists())

    def test_both_folders_exist_missing_files_are_brought_across_and_nothing_is_overwritten(self):
        self._make("password_vault", ["vault.db", "secret.key"])
        self._make("simple_vault", ["vault.db"])
        (self.base / "simple_vault" / "vault.db").write_text("NEW")
        used = config.adopt_legacy_dir(self.base / "simple_vault", self.base / "password_vault",
                                       marker_suffixes=("vault.db",))
        self.assertEqual((used / "vault.db").read_text(), "NEW")      # existing new data wins
        self.assertTrue((used / "secret.key").exists())

    def test_backup_folder_migration_moves_vault_and_checksum_files(self):
        self._make("Password_vault_backups", ["Password_vault.vault", "Password_vault.vault.sha256", "x.txt"])
        used = config.adopt_legacy_dir(self.base / "simple_vault_backups",
                                       self.base / "Password_vault_backups",
                                       marker_suffixes=(".vault", ".sha256"))
        self.assertTrue((used / "Password_vault.vault").exists())
        self.assertTrue((used / "Password_vault.vault.sha256").exists())

    def test_failed_move_keeps_using_the_old_folder_so_the_vault_is_never_lost(self):
        self._make("password_vault", ["vault.db"])
        with patch("os.replace", side_effect=PermissionError("locked")):
            used = config.adopt_legacy_dir(self.base / "simple_vault", self.base / "password_vault",
                                           marker_suffixes=("vault.db",))
        self.assertEqual(used, self.base / "password_vault")
        self.assertTrue((used / "vault.db").exists())


if __name__ == "__main__":
    unittest.main()
