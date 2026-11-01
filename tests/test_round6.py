"""Production round: Emergency Kit confirm/show/verify, file logging, version consistency,
build flags, cloud-backup policy, upgrade consent, and a full lifecycle on a 'v1' vault."""
import logging
import os
import re
import sqlite3
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import MagicMock, patch

from core import app_context, backup, config, database, decoy, decoy_manager, secretkey
from core.crypto import (SecretKeyRequired, build_fernet, decrypt_entry, default_kdf_params, derive_key,
                         encrypt_entry, kdf_is_current)
from core.otp import generate_otp_secret, get_totp
from core.rekey import enable_secret_key, upgrade_kdf_if_needed
from gui import secret_key_ui
from test_security_controls import IsolatedVaultTest

ROOT = Path(__file__).resolve().parent.parent


class KitConfirmationTests(unittest.TestCase):
    def setUp(self):
        self.secret = secretkey.generate_secret()
        self.text = secretkey.format_secret(self.secret)

    def test_retyping_the_last_eight_characters_confirms(self):
        tail = "".join(ch for ch in self.text if ch.isalnum())[-8:]
        for typed in (tail, tail.lower(), tail[:4] + "-" + tail[4:], " " + tail + " ", self.text):
            self.assertTrue(secret_key_ui.kit_confirmation_matches(self.text, typed), typed)

    def test_wrong_short_or_empty_input_is_rejected(self):
        tail = "".join(ch for ch in self.text if ch.isalnum())[-8:]
        wrong = tail[:-1] + ("A" if tail[-1] != "A" else "B")
        for typed in (wrong, tail[:-1], "", None, "12345678"):
            self.assertFalse(secret_key_ui.kit_confirmation_matches(self.text, typed), typed)

    def test_emergency_kit_matches_only_the_real_key(self):
        self.assertTrue(secret_key_ui.emergency_kit_matches(self.secret, self.text.lower()))
        self.assertFalse(secret_key_ui.emergency_kit_matches(self.secret, secretkey.format_secret(secretkey.generate_secret())))
        self.assertFalse(secret_key_ui.emergency_kit_matches(self.secret, "PV1-garbage"))
        self.assertFalse(secret_key_ui.emergency_kit_matches(self.secret, ""))


class KitFlowRuntimeTests(IsolatedVaultTest):
    def _controller(self, fake=False):
        return MagicMock(fernet=self.fernet, fake_mode=fake)

    def _enable(self):
        database.init_verifier(self.fernet)
        self.secret = secretkey.generate_secret()
        enable_secret_key(self.master_password, self.fernet, self.db_path,
                          database.get_kdf_params(), database.load_salt(), self.secret)

    def test_show_kit_requires_reauth_then_shows_the_real_key_in_view_mode(self):
        self._enable()
        shown = []
        class FakeDialog:
            def __init__(self, parent, text, mode="setup"):
                shown.append((text, mode))
            def exec(self):
                return 0
        with patch("gui.auth_controller.verify_user_identity", return_value=False) as reauth, \
             patch.object(secret_key_ui, "EmergencyKitDialog", FakeDialog):
            secret_key_ui.show_emergency_kit_flow(self._controller())
            reauth.assert_called_once()
            self.assertEqual(shown, [])                               # denied -> nothing revealed
        with patch("gui.auth_controller.verify_user_identity", return_value=True), \
             patch.object(secret_key_ui, "EmergencyKitDialog", FakeDialog):
            secret_key_ui.show_emergency_kit_flow(self._controller())
        self.assertEqual(shown, [(secretkey.format_secret(self.secret), "view")])

    def test_show_kit_without_a_local_copy_or_secret_key_or_in_decoy_mode(self):
        with patch("gui.auth_controller.verify_user_identity", return_value=True), \
             patch.object(secret_key_ui, "EmergencyKitDialog") as dlg, \
             patch.object(secret_key_ui, "show_info") as info:
            secret_key_ui.show_emergency_kit_flow(self._controller())          # sk not enabled
            info.assert_called_once()
            dlg.assert_not_called()
        self._enable()
        secretkey.delete_local_secret()
        with patch("gui.auth_controller.verify_user_identity", return_value=True), \
             patch.object(secret_key_ui, "EmergencyKitDialog") as dlg, \
             patch.object(secret_key_ui, "show_warning") as warn:
            secret_key_ui.show_emergency_kit_flow(self._controller())
            warn.assert_called_once()
            dlg.assert_not_called()
        with patch("gui.auth_controller.verify_user_identity") as reauth:
            secret_key_ui.show_emergency_kit_flow(self._controller(fake=True))
            reauth.assert_not_called()

    def test_verify_my_copy_reports_match_mismatch_and_typos(self):
        self._enable()
        good = secretkey.format_secret(self.secret)
        other = secretkey.format_secret(secretkey.generate_secret())
        for typed, expect in ((good, "info"), (other, "error"), ("PV1-nonsense", "error")):
            with patch.object(secret_key_ui, "ask_string", return_value=typed), \
                 patch.object(secret_key_ui, "show_info") as info, \
                 patch.object(secret_key_ui, "show_error") as err:
                secret_key_ui.verify_emergency_kit_flow(self._controller())
            self.assertEqual((info.called, err.called), (expect == "info", expect == "error"), typed)
        with patch.object(secret_key_ui, "ask_string", return_value=None), \
             patch.object(secret_key_ui, "show_info") as info, patch.object(secret_key_ui, "show_error") as err:
            secret_key_ui.verify_emergency_kit_flow(self._controller())
            self.assertFalse(info.called or err.called)

    def test_setup_flow_refuses_when_the_kit_typed_confirmation_is_not_given(self):
        controller = self._controller()
        with patch.object(secret_key_ui, "ask_string", return_value=self.master_password), \
             patch("gui.auth_controller._verify_entered_master_password", return_value=True), \
             patch.object(secret_key_ui, "ask_yesno", return_value=True), \
             patch.object(secret_key_ui, "_show_kit", return_value=False), \
             patch.object(secret_key_ui, "show_warning"):
            secret_key_ui.enable_secret_key_flow(controller)
        self.assertFalse(database.vault_uses_secret_key())


class FileLoggingTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.log_path = os.path.join(self.tmp.name, "app.log")
        self.name = "pv_test_logger_%d" % time.time_ns()

    def _log(self, **kw):
        logger = app_context.setup_logger(self.name, self.log_path, **kw)
        self.addCleanup(lambda: [h.close() for h in logger.handlers])
        return logger

    def test_messages_reach_the_file_and_secrets_never_do(self):
        logger = self._log()
        secret_text = secretkey.format_secret(secretkey.generate_secret())
        token = "gAAAAB" + "x" * 60
        logger.info("normal event")
        logger.warning("token %s and key %s and password=Hunter2 here", token, secret_text)
        try:
            raise RuntimeError("boom " + token + " otp: 123456")
        except RuntimeError:
            logger.error("failed", exc_info=True)
        for h in logger.handlers:
            h.flush()
        content = open(self.log_path, encoding="utf-8").read()
        self.assertIn("normal event", content)
        for leak in (token, secret_text, "Hunter2", "123456"):
            self.assertNotIn(leak, content)
        self.assertIn("[encrypted-token]", content)
        self.assertIn("[secret-key]", content)

    def test_log_rotates_and_never_stacks_duplicate_handlers(self):
        logger = self._log(max_bytes=2000, backups=2)
        logger = app_context.setup_logger(self.name, self.log_path, max_bytes=2000, backups=2)
        self.assertEqual(len([h for h in logger.handlers if isinstance(h, logging.handlers.RotatingFileHandler)]), 1)
        for i in range(200):
            logger.info("line %d %s", i, "y" * 40)
        self.assertTrue(os.path.exists(self.log_path + ".1"))
        self.assertLessEqual(os.path.getsize(self.log_path), 4000)

    def test_an_unwritable_log_location_never_stops_the_app(self):
        bad = os.path.join(self.tmp.name, "no_such_dir", "deeper", "app.log")
        logger = app_context.setup_logger(self.name + "b", bad)
        logger.info("still works")


class ReleaseConsistencyTests(unittest.TestCase):
    def test_version_is_the_same_everywhere(self):
        info = (ROOT / "version_info.txt").read_text(encoding="utf-8")
        file_version = tuple(int(part) for part in config.APP_VERSION.split(".")) + (0,)
        version_tuple = ", ".join(str(part) for part in file_version)
        self.assertIn("filevers=(%s)" % version_tuple, info)
        self.assertIn("prodvers=(%s)" % version_tuple, info)
        self.assertIn("u'%s.0'" % config.APP_VERSION, info)
        iss = (ROOT / "Password Vault.iss").read_text(encoding="utf-8")
        self.assertIn("AppVersion={#AppVersion}", iss)
        workflow = (ROOT / ".github" / "workflows" / "publish-release.yml").read_text(encoding="utf-8")
        self.assertIn('"/DAppVersion=$env:APP_VERSION"', workflow)
        login = (ROOT / "gui" / "login_screen.py").read_text(encoding="utf-8")
        self.assertNotIn('"v1.0.0"', login)
        self.assertIn("APP_VERSION", login)

    def test_packaged_build_bundles_the_lazily_imported_crypto_modules(self):
        build = (ROOT / "build_app.py").read_text(encoding="utf-8")
        for mod in ("kdf.argon2", "kdf.hkdf", "kdf.pbkdf2"):
            self.assertIn("--hidden-import=cryptography.hazmat.primitives.%s" % mod, build)

    def test_build_script_console_messages_are_ascii_safe_on_windows(self):
        build = (ROOT / "build_app.py").read_text(encoding="utf-8")
        for line in build.splitlines():
            if "print(" in line:
                self.assertTrue(line.isascii(), line)

    def test_the_one_way_upgrade_asks_for_consent_before_running(self):
        main = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertLess(main.index("Security upgrade available"), main.index("upgrade_kdf_if_needed("))
        self.assertIn("ONE-WAY", main)

    def test_default_policy_does_not_silently_disable_backups(self):
        self.assertFalse(config.REQUIRE_SECRET_KEY_FOR_CLOUD_BACKUP)


class CloudBackupPolicyTests(IsolatedVaultTest):
    def _cloud_dir(self):
        d = os.path.join(self.temp_dir.name, "OneDrive", "bk")
        return d

    def test_policy_on_blocks_password_only_cloud_backups_but_not_local_or_secret_key_ones(self):
        database.init_verifier(self.fernet)
        database.add_entry_db(self.fernet, {"service": "A", "password": "x"})
        with patch.object(config, "REQUIRE_SECRET_KEY_FOR_CLOUD_BACKUP", True):
            self.assertIsNone(backup.auto_export_backup(self.fernet, out_dir=self._cloud_dir()))
            self.assertFalse(os.path.exists(self._cloud_dir()))                      # nothing was written
            local = backup.auto_export_backup(self.fernet, out_dir=os.path.join(self.temp_dir.name, "local"))
            self.assertTrue(local and os.path.exists(local))
            f_sk = enable_secret_key(self.master_password, self.fernet, self.db_path,
                                     database.get_kdf_params(), database.load_salt(), secretkey.generate_secret())
            self.assertTrue(backup.auto_export_backup(f_sk, out_dir=self._cloud_dir()))

    def test_policy_off_is_the_old_behaviour(self):
        database.init_verifier(self.fernet)
        self.assertTrue(backup.auto_export_backup(self.fernet, out_dir=self._cloud_dir()))

    def test_manual_backup_tells_the_user_when_policy_blocks_it(self):
        from gui import backup_ui
        with patch.object(backup_ui, "auto_export_backup", return_value=None), \
             patch.object(backup_ui, "rotate_backups") as rotate, \
             patch.object(backup_ui, "show_toast") as toast:
            backup_ui.manual_backup(None, self.fernet)
        rotate.assert_not_called()
        self.assertIn("Secret Key", toast.call_args.args[1])


class ProductionLifecycleTests(IsolatedVaultTest):
    """A 'v1' (PBKDF2 200k, no Secret Key) vault with real-looking data goes through the whole
    production path: upgrade -> Secret Key -> backup -> new device restore -> everything works."""

    def test_v1_vault_to_secret_key_to_new_device(self):
        pw = self.master_password
        f1 = self.fernet
        database.init_verifier(f1)
        e1 = database.add_entry_db(f1, {"service": "Bank", "login": "me", "password": "bank-pw", "notes": "n1"})
        e2 = database.add_entry_db(f1, {"service": "Mail", "login": "me", "password": "mail-pw"})
        database.save_password_history(f1, e1, "bank-old")
        otp = generate_otp_secret()
        database.save_security_value("otp_secret", encrypt_entry(f1, {"otp_secret": otp}))
        database.save_recovery_codes(["AAAAAA-BBBBBB", "CCCCCC-DDDDDD"])
        decoy_manager.add_decoy_password(f1, "Decoy-Pass-123!")
        database.ensure_fake_vault_seeded(decoy.build_decoy_fernet("fake_vault", database.load_salt()))
        self.assertEqual(database.get_kdf_params()["kdf"], "pbkdf2")

        # 1) automatic upgrade (what the user consents to at login)
        f2, upgraded = upgrade_kdf_if_needed(pw, f1, self.db_path, database.get_kdf_params(), database.load_salt())
        self.assertTrue(upgraded)
        self.assertTrue(kdf_is_current(database.get_kdf_params()))

        # 2) Secret Key
        secret = secretkey.generate_secret()
        f3 = enable_secret_key(pw, f2, self.db_path, database.get_kdf_params(), database.load_salt(), secret)
        self.assertTrue(database.vault_uses_secret_key())
        rolling = backup.auto_export_backup(f3, out_dir=self.temp_dir.name + "/cloud")
        self.assertTrue(rolling)

        # every piece of data survived two re-keys
        rows = {r[0]: decrypt_entry(f3, r[2]) for r in database.fetch_all_entries()}
        self.assertEqual(rows[e1]["password"], "bank-pw")
        self.assertEqual(rows[e2]["password"], "mail-pw")
        self.assertEqual(database.get_password_history(f3, e1)[0]["password"], "bank-old")
        self.assertEqual(decrypt_entry(f3, database.load_security_value("otp_secret"))["otp_secret"], otp)
        self.assertTrue(decoy_manager.check_decoy_password("Decoy-Pass-123!"))
        self.assertTrue(database.fetch_all_entries(fake=True))

        # 3) a thief with ONLY the backup file and the correct password gets nowhere
        secretkey.delete_local_secret()
        with self.assertRaises(SecretKeyRequired):
            backup.restore_from_vault(pw, rolling, clear_existing=False, otp_code=get_totp(otp).now())

        # 4) the owner on a brand-new PC: password + Emergency Kit key (+ 2FA code)
        new_dir = os.path.join(self.temp_dir.name, "new_pc")
        os.makedirs(new_dir)
        new_db = os.path.join(new_dir, "vault.db")
        with patch.object(database, "DB_FILE", new_db), patch.object(database, "APP_DIR", new_dir), \
             patch.object(backup, "DB_FILE", new_db), patch.object(decoy_manager, "DB_FILE", new_db):
            database.init_db()
            with self.assertRaises(SecretKeyRequired):
                backup.restore_from_vault(pw, rolling, otp_code=get_totp(otp).now())
            backup.restore_from_vault(pw, rolling, otp_code=get_totp(otp).now(), secret_key=secret)
            self.assertEqual(secretkey.load_local_secret(), secret)             # cached on the new device
            params, salt = database.get_kdf_params(), database.load_salt()
            self.assertTrue(params["sk"])
            key = build_fernet(derive_key(pw, salt, params=params, secret=secretkey.load_local_secret()))
            self.assertTrue(database.verify_master_password(key))
            restored = {r[0]: decrypt_entry(key, r[2]) for r in database.fetch_all_entries()}
            self.assertEqual({v["service"] for v in restored.values()}, {"Bank", "Mail"})
            self.assertEqual(sorted(v["password"] for v in restored.values()), ["bank-pw", "mail-pw"])
            self.assertTrue(decoy_manager.check_decoy_password("Decoy-Pass-123!"))
            # main.py's login check when no verifier row exists yet: the key must open an entry
            wrong = build_fernet(derive_key("a wrong password 123", salt, params=params, secret=secret))
            for row in database.fetch_all_entries():
                with self.assertRaises(Exception):
                    decrypt_entry(wrong, row[2])


if __name__ == "__main__":
    unittest.main()
