"""Code-review fixes: commit-failure safety, single instance, encrypted metadata, cloud detection,
stable device secret, connection hygiene, utcnow, installer, secure delete."""
import ast
import base64
import glob
import json
import os
import subprocess
import sys
import textwrap
import time
import unittest
import warnings
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from core import audit, backup, config, database, secretkey, utils
from core.crypto import build_fernet, decrypt_entry, derive_key, default_kdf_params
from core.instance_lock import SingleInstance
from core.rekey import SecretKeyNotCached, enable_secret_key, upgrade_kdf_if_needed
from core.timeutil import utc_now_iso
from gui import secret_key_ui
from test_security_controls import IsolatedVaultTest

ROOT = Path(__file__).resolve().parent.parent


# ----------------------------------------------------------------------------- H1
class CommitFailureSafetyTests(IsolatedVaultTest):
    def _flow(self, controller):
        with patch.object(secret_key_ui, "ask_string", return_value=self.master_password), \
             patch("gui.auth_controller._verify_entered_master_password", return_value=True), \
             patch.object(secret_key_ui, "ask_yesno", return_value=True), \
             patch.object(secret_key_ui, "_show_kit", return_value=True), \
             patch.object(secret_key_ui, "show_info") as info, \
             patch.object(secret_key_ui, "show_warning") as warn, \
             patch.object(secret_key_ui, "show_error") as err, \
             patch.object(secret_key_ui, "DB_FILE", self.db_path), \
             patch("core.backup.auto_export_backup"), \
             patch("gui.backup_cleanup.offer_stale_backup_cleanup"), \
             patch.object(secretkey, "commit_staged_secret", side_effect=PermissionError("antivirus lock")):
            secret_key_ui.enable_secret_key_flow(controller)
        return info, warn, err

    def test_a_failed_key_file_commit_never_leaves_the_app_on_the_old_key(self):
        database.init_verifier(self.fernet)
        database.add_entry_db(self.fernet, {"service": "Bank", "password": "p4ss"})
        screen = SimpleNamespace(fernet=self.fernet)
        controller = MagicMock(fernet=self.fernet, fake_mode=False)
        controller.findChildren.return_value = [screen]
        info, warn, err = self._flow(controller)

        self.assertTrue(database.vault_uses_secret_key())
        err.assert_not_called()                                  # no false "vault was not changed"
        warn.assert_called_once()
        self.assertIn("Emergency Kit", warn.call_args.args[2])
        self.assertIsNot(controller.fernet, self.fernet)         # the app moved to the NEW key
        self.assertIs(screen.fernet, controller.fernet)
        # an entry saved afterwards is readable with the real vault key (the staged key survived)
        new_id = database.add_entry_db(screen.fernet, {"service": "After", "password": "kept"})
        staged = secretkey.load_staged_secret()
        self.assertIsNotNone(staged)
        key = build_fernet(derive_key(self.master_password, database.load_salt(),
                                      params=database.get_kdf_params(), secret=staged))
        rows = {r[0]: r for r in database.fetch_all_entries()}
        self.assertEqual(decrypt_entry(key, rows[new_id][2])["password"], "kept")

    def test_rekey_layer_reports_the_new_fernet_in_the_exception(self):
        database.init_verifier(self.fernet)
        secret = secretkey.generate_secret()
        with patch.object(secretkey, "commit_staged_secret", side_effect=PermissionError("locked")):
            with self.assertRaises(SecretKeyNotCached) as ctx:
                enable_secret_key(self.master_password, self.fernet, self.db_path,
                                  database.get_kdf_params(), database.load_salt(), secret)
        self.assertTrue(database.vault_uses_secret_key())
        key = build_fernet(derive_key(self.master_password, database.load_salt(),
                                      params=database.get_kdf_params(), secret=secret))
        self.assertTrue(database.verify_master_password(ctx.exception.fernet))
        self.assertEqual(ctx.exception.fernet.decrypt(ctx.exception.fernet.encrypt(b"x")), b"x")
        self.assertTrue(key)

    def test_login_can_use_a_staged_key_after_a_crash_but_only_if_it_really_unlocks(self):
        import main as app_main
        database.init_verifier(self.fernet)
        secret = secretkey.generate_secret()
        with patch.object(secretkey, "commit_staged_secret", side_effect=PermissionError("locked")):
            with self.assertRaises(SecretKeyNotCached):
                enable_secret_key(self.master_password, self.fernet, self.db_path,
                                  database.get_kdf_params(), database.load_salt(), secret)
        params, salt = database.get_kdf_params(), database.load_salt()
        self.assertTrue(app_main._secret_opens_vault(self.master_password, salt, params, secretkey.load_staged_secret()))
        self.assertFalse(app_main._secret_opens_vault("another password 12", salt, params, secretkey.load_staged_secret()))
        self.assertFalse(app_main._secret_opens_vault(self.master_password, salt, params, secretkey.generate_secret()))


class WindowsDpapiIntegrationTests(IsolatedVaultTest):
    @unittest.skipUnless(os.name == "nt", "requires the Windows DPAPI service")
    def test_enabling_secret_key_uses_real_dpapi_and_keeps_vault_readable(self):
        import sqlite3

        # Do not patch _IS_WINDOWS or either DPAPI function here: this is the
        # integration check that must run under the real Windows account.
        database.init_verifier(self.fernet)
        entry_id = database.add_entry_db(
            self.fernet,
            {"service": "DPAPI smoke", "login": "test", "password": "synthetic-only"},
        )
        database.bind_session_key(self.fernet)
        self.addCleanup(database.unbind_session_key)
        database.set_alert_email("dpapi-smoke@example.test")

        secret = secretkey.generate_secret()
        new_fernet = enable_secret_key(
            self.master_password, self.fernet, self.db_path,
            database.get_kdf_params(), database.load_salt(), secret,
        )
        database.bind_session_key(new_fernet)

        path = Path(secretkey.secret_path())
        document = json.loads(path.read_text(encoding="utf-8"))
        raw = path.read_bytes()
        self.assertEqual(document["mode"], "dpapi")
        self.assertNotIn(secret, raw)
        self.assertNotIn(secretkey.format_secret(secret).encode("ascii"), raw)
        self.assertEqual(secretkey.load_local_secret(), secret)
        self.assertTrue(database.vault_uses_secret_key())
        rows = {row[0]: row for row in database.fetch_all_entries()}
        self.assertEqual(decrypt_entry(new_fernet, rows[entry_id][2])["password"], "synthetic-only")
        with sqlite3.connect(self.db_path) as conn:
            sealed_email = conn.execute(
                "SELECT v FROM meta WHERE k='alert_email'"
            ).fetchone()[0]
        self.assertTrue(sealed_email.startswith("enc1:"))
        self.assertEqual(database.get_alert_email(), "dpapi-smoke@example.test")


# ----------------------------------------------------------------------------- H2
class SingleInstanceTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "sub", "app.lock")

    def test_second_instance_is_refused_until_the_first_releases(self):
        a, b = SingleInstance(self.path), SingleInstance(self.path)
        self.assertTrue(a.acquire())
        self.assertTrue(a.active)
        self.assertFalse(b.acquire())
        a.release()
        self.assertTrue(b.acquire())
        b.release()

    def test_lock_is_released_automatically_when_the_process_dies(self):
        code = textwrap.dedent(f"""
            import sys, time
            sys.path.insert(0, {str(ROOT)!r})
            from core.instance_lock import SingleInstance
            g = SingleInstance({self.path!r}); assert g.acquire(); print("LOCKED", flush=True); time.sleep(30)
        """)
        child = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(child.stdout.readline().strip(), "LOCKED")
            self.assertFalse(SingleInstance(self.path).acquire())      # a real second PROCESS is refused
        finally:
            child.kill()
            child.wait()
        deadline = time.time() + 5
        got = False
        while time.time() < deadline and not got:
            g = SingleInstance(self.path)
            got = g.acquire()
            if got:
                g.release()
            else:
                time.sleep(0.1)
        self.assertTrue(got)

    def test_an_unusable_lock_location_never_stops_the_app_from_starting(self):
        blocker = os.path.join(self.tmp.name, "afile")
        open(blocker, "w").write("x")
        self.assertTrue(SingleInstance(os.path.join(blocker, "app.lock")).acquire())

    def test_a_second_copy_exits_before_it_can_touch_the_vault(self):
        import main as app_main
        with patch("core.instance_lock.SingleInstance.acquire", return_value=False), \
             patch("core.database.init_db") as init, \
             patch("core.database.migrate_old_db_if_any", create=True), \
             patch("PyQt6.QtWidgets.QMessageBox.warning") as warning:
            app_main.main()
        init.assert_not_called()                                           # never reached the database
        warning.assert_called()                                             # and the person was told why

    def test_main_takes_the_lock_before_touching_the_database(self):
        text = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertLess(text.index("SingleInstance("), text.index("init_db()"))
        self.assertIn("AppMutex=PasswordVaultSingleInstance", (ROOT / "Password Vault.iss").read_text(encoding="utf-8"))
        self.assertIn("ArchitecturesInstallIn64BitMode=x64", (ROOT / "Password Vault.iss").read_text(encoding="utf-8"))


# ----------------------------------------------------------------------------- M1
class EncryptedMetadataTests(IsolatedVaultTest):
    EMAIL, NAME = "dishant.private@gmail.com", "Dishant Vekariya"

    def _raw(self, key):
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(self.db_path)) as c:
            row = c.execute("SELECT v FROM meta WHERE k=?", (key,)).fetchone()
        return None if not row else (row[0].decode() if isinstance(row[0], bytes) else row[0])

    def setUp(self):
        super().setUp()
        database.bind_session_key(self.fernet)
        self.addCleanup(database.unbind_session_key)

    def test_values_are_sealed_at_rest_and_readable_in_session(self):
        database.set_alert_email(self.EMAIL)
        database.set_user_name(self.NAME)
        database.save_custom_categories(["Bank-HDFC", "Crypto-Wallet"])
        database.set_smtp_credentials(self.EMAIL, "app-password", self.fernet)
        for key in database.ENCRYPTED_META_KEYS:
            self.assertTrue(self._raw(key).startswith("enc1:"), key)
        self.assertEqual(database.get_alert_email(), self.EMAIL)
        self.assertEqual(database.get_user_name(), self.NAME)
        self.assertEqual(database.get_custom_categories(), ["Bank-HDFC", "Crypto-Wallet"])
        self.assertEqual(database.get_smtp_credentials(self.fernet)[0], self.EMAIL)
        raw_file = open(self.db_path, "rb").read()
        for secret_text in (self.EMAIL, self.NAME, "Crypto-Wallet", "Bank-HDFC"):
            self.assertNotIn(secret_text.encode(), raw_file)

    def test_nothing_is_readable_without_the_session_key(self):
        database.set_alert_email(self.EMAIL)
        database.set_user_name(self.NAME)
        database.unbind_session_key()
        self.assertIsNone(database.get_alert_email())
        self.assertIsNone(database.get_user_name())

    def test_older_plaintext_values_are_migrated_once(self):
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(self.db_path)) as c:
            c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('alert_email', ?)", (self.EMAIL,))
            c.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('custom_categories', ?)", (json.dumps(["Old"]),))
            c.commit()
        self.assertEqual(database.get_alert_email(), self.EMAIL)         # still readable before migration
        self.assertEqual(database.encrypt_plain_meta(self.fernet), 2)
        self.assertEqual(database.encrypt_plain_meta(self.fernet), 0)    # idempotent
        self.assertTrue(self._raw("alert_email").startswith("enc1:"))
        self.assertEqual(database.get_custom_categories(), ["Old"])
        self.assertNotIn(self.EMAIL.encode(), open(self.db_path, "rb").read())

    def test_values_survive_the_kdf_upgrade_secret_key_and_a_poisoned_value_does_not_block_rekey(self):
        database.init_verifier(self.fernet)
        database.set_alert_email(self.EMAIL)
        database.set_user_name(self.NAME)
        f2, up = upgrade_kdf_if_needed(self.master_password, self.fernet, self.db_path,
                                       database.get_kdf_params(), database.load_salt())
        self.assertTrue(up)
        database.bind_session_key(f2)
        self.assertEqual(database.get_alert_email(), self.EMAIL)
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(self.db_path)) as c:                # corrupt one sealed value
            c.execute("UPDATE meta SET v='enc1:not-a-token' WHERE k='user_display_name'")
            c.commit()
        f3 = enable_secret_key(self.master_password, f2, self.db_path, database.get_kdf_params(),
                               database.load_salt(), secretkey.generate_secret())
        database.bind_session_key(f3)
        self.assertEqual(database.get_alert_email(), self.EMAIL)         # others re-sealed under the new key
        self.assertIsNone(database.get_user_name())                      # the unreadable one was dropped, rekey went on

    def test_backups_round_trip_the_values_and_reseal_them_on_restore(self):
        database.init_verifier(self.fernet)
        database.set_alert_email(self.EMAIL)
        database.save_custom_categories(["Bank-HDFC"])
        path = backup.auto_export_backup(self.fernet, out_dir=self.temp_dir.name + "/bk")
        wrapper = json.loads(open(path, "rb").read().decode())
        payload = json.loads(self.fernet.decrypt(base64.b64decode(wrapper["token_b64"])).decode())
        exported = {k: base64.b64decode(v).decode() for k, v in payload["security_export"]["meta_table"].items() if v}
        self.assertEqual(exported["alert_email"], self.EMAIL)            # plaintext INSIDE the encrypted payload
        database.unbind_session_key()                                    # fresh device: nobody is signed in yet
        backup.restore_from_vault(self.master_password, path, clear_existing=True)
        self.assertEqual(self._raw("alert_email"), self.EMAIL)           # stored plain until the first sign-in ...
        database.bind_session_key(self.fernet)
        database.encrypt_plain_meta(self.fernet)                         # ... then sealed
        self.assertTrue(self._raw("alert_email").startswith("enc1:"))
        self.assertEqual(database.get_custom_categories(), ["Bank-HDFC"])

    def test_smtp_presence_check_needs_no_key(self):
        self.assertFalse(database.smtp_configured())
        database.set_smtp_credentials(self.EMAIL, "app-password", self.fernet)
        database.unbind_session_key()
        self.assertTrue(database.smtp_configured())

    def test_session_key_is_bound_and_unbound_in_the_right_places(self):
        main = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn("bind_session_key(fernet)", main)
        self.assertGreaterEqual(main.count("unbind_session_key()"), 2)    # logout + decoy login
        auth = (ROOT / "gui" / "auth_controller.py").read_text(encoding="utf-8")
        self.assertIn("bind_session_key(new_fernet)", auth)               # inside propagate_fernet
        self.assertIn("propagate_fernet(controller, new_f)", auth)         # password change uses it
        self.assertIn("propagate_fernet(", (ROOT / "gui" / "secret_key_ui.py").read_text(encoding="utf-8"))


# ----------------------------------------------------------------------------- M3
class CloudDetectionTests(IsolatedVaultTest):
    def test_common_sync_folders_are_detected_and_lookalikes_are_not(self):
        yes = [r"C:\Users\a\OneDrive\x", r"C:\Users\a\OneDrive - Contoso\bk", "/home/a/Dropbox/vault",
               r"C:\Users\a\Google Drive\bk", "/Users/a/iCloudDrive/bk", "/home/a/MEGA/bk", "/home/a/pCloudDrive/x"]
        no = [r"C:\Users\a\Documents\bk", "/home/a/omega/bk", "/home/a/boxing/bk", "/var/backups/vault"]
        self.assertEqual([p for p in yes if not config.is_cloud_synced_path(p)], [])
        self.assertEqual([p for p in no if config.is_cloud_synced_path(p)], [])

    def test_policy_now_covers_dropbox_and_google_drive_too(self):
        database.init_verifier(self.fernet)
        with patch.object(config, "REQUIRE_SECRET_KEY_FOR_CLOUD_BACKUP", True):
            for folder in ("Dropbox", "Google Drive"):
                out = os.path.join(self.temp_dir.name, folder, "bk")
                self.assertIsNone(backup.auto_export_backup(self.fernet, out_dir=out), folder)


# ----------------------------------------------------------------------------- M4 / L1 / L2 / L5 / L6
class HygieneTests(IsolatedVaultTest):
    def test_device_secret_falls_back_to_a_stable_value_when_it_cannot_be_saved(self):
        real_open = open
        def deny(path, mode="r", *a, **k):
            if str(path).endswith("device.secret") and "w" in mode:
                raise PermissionError("read-only profile")
            return real_open(path, mode, *a, **k)
        with patch.object(audit, "APP_DIR", self.temp_dir.name), patch("builtins.open", deny):
            first, second = audit.get_or_create_device_secret(), audit.get_or_create_device_secret()
        self.assertEqual(first, second)
        self.assertEqual(len(first), 64)

    def test_device_secret_is_persisted_normally(self):
        with patch.object(audit, "APP_DIR", self.temp_dir.name):
            first, second = audit.get_or_create_device_secret(), audit.get_or_create_device_secret()
        self.assertEqual(first, second)

    def test_no_bare_excepts_and_no_utcnow_anywhere(self):
        bare, utc = [], []
        for p in glob.glob(str(ROOT / "**" / "*.py"), recursive=True):
            rel = os.path.relpath(p, ROOT).replace("\\", "/")
            if rel.startswith(("tests/", "venv/", "build/", "dist/")):
                continue
            tree = ast.parse(open(p, encoding="utf-8").read())
            for n in ast.walk(tree):
                if isinstance(n, ast.ExceptHandler) and n.type is None:
                    bare.append(f"{rel}:{n.lineno}")
            if any(isinstance(n, ast.Attribute) and n.attr == "utcnow" for n in ast.walk(tree)):
                utc.append(rel)
        self.assertEqual(bare, [])
        self.assertEqual(utc, [])

    def test_utc_now_iso_keeps_the_old_format_and_raises_no_deprecation_warning(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            stamp = utc_now_iso()
        self.assertRegex(stamp, r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d+Z$")
        from datetime import datetime, timezone
        parsed = datetime.fromisoformat(stamp[:-1]).replace(tzinfo=timezone.utc)
        self.assertLess(abs((datetime.now(timezone.utc) - parsed).total_seconds()), 5)

    def test_every_function_that_opens_sqlite_closes_it_in_a_finally_or_with(self):
        allow = {("gui/auth_controller.py", "change_master_password")}   # explicit rollback+close on both paths
        offenders = []
        for p in glob.glob(str(ROOT / "**" / "*.py"), recursive=True):
            rel = os.path.relpath(p, ROOT).replace("\\", "/")
            if rel.startswith(("tests/", "venv/", "build/", "dist/")) or rel in ("update_smtp.py", "check_smtp.py"):
                continue
            text = open(p, encoding="utf-8").read()
            for fn in [n for n in ast.walk(ast.parse(text)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
                seg = ast.get_source_segment(text, fn) or ""
                if "sqlite3.connect" not in seg or (rel, fn.name) in allow:
                    continue
                def closes(try_node):
                    return any(isinstance(m, ast.Call) and isinstance(m.func, ast.Attribute) and m.func.attr == "close"
                               for st in try_node.finalbody for m in ast.walk(st))
                ok = any(isinstance(n, ast.With) for n in ast.walk(fn)) or \
                     any(isinstance(n, ast.Try) and closes(n) for n in ast.walk(fn))
                if not ok:
                    offenders.append(f"{rel}:{fn.lineno} {fn.name}")
        self.assertEqual(offenders, [])

    def test_background_attrib_call_cannot_flash_a_console_window(self):
        self.assertIn("CREATE_NO_WINDOW", (ROOT / "core" / "audit.py").read_text(encoding="utf-8"))

    def test_unused_random_import_is_gone_from_the_passphrase_generator(self):
        text = (ROOT / "core" / "passphrase.py").read_text(encoding="utf-8")
        self.assertNotIn("import random", text)
        self.assertIn("secrets.choice", text)

    def test_secure_delete_overwrites_then_removes_and_reports_missing_files(self):
        target = os.path.join(self.temp_dir.name, "passwords.csv")
        open(target, "wb").write(b"site,user,secret-password\n" * 5)
        seen = {}
        real_remove = os.remove
        def spy(p):
            seen["content"] = open(p, "rb").read()
            real_remove(p)
        with patch("os.remove", spy):
            self.assertTrue(utils.secure_delete(target))
        self.assertFalse(os.path.exists(target))
        self.assertTrue(seen["content"] and set(seen["content"]) == {0})
        self.assertFalse(utils.secure_delete(os.path.join(self.temp_dir.name, "nope.csv")))

    def test_csv_import_offers_to_delete_the_plaintext_file(self):
        text = (ROOT / "gui" / "backup_ui.py").read_text(encoding="utf-8")
        self.assertIn("Delete the CSV file?", text)
        self.assertIn("secure_delete(infile)", text)


class SharedDecryptHelperTests(IsolatedVaultTest):
    """decrypt_vault_entry replaced many if/else pairs; both paths must keep their exact behaviour."""

    def test_real_path_never_resets_the_decoy_vault(self):
        from core.crypto import decrypt_vault_entry
        bad = b"not-a-token"
        with patch("core.decoy.reset_fake_vault") as reset:
            with self.assertRaises(Exception):
                decrypt_vault_entry(self.fernet, bad, fake=False)
        reset.assert_not_called()

    def test_decoy_path_auto_resets_the_decoy_vault_on_a_failed_decrypt(self):
        from core.crypto import decrypt_vault_entry
        with patch("core.decoy.reset_fake_vault") as reset:
            with self.assertRaises(Exception):
                decrypt_vault_entry(self.fernet, b"not-a-token", fake=True)
        reset.assert_called_once_with(self.fernet)

    def test_both_paths_return_the_same_data_for_a_good_blob(self):
        from core.crypto import decrypt_vault_entry, encrypt_entry
        blob = encrypt_entry(self.fernet, {"service": "S", "password": "p"})
        self.assertEqual(decrypt_vault_entry(self.fernet, blob, fake=False)["password"], "p")
        self.assertEqual(decrypt_vault_entry(self.fernet, blob, fake=True)["password"], "p")

    def test_a_real_vault_blob_cannot_be_read_with_the_decoy_key(self):
        from core import decoy
        from core.crypto import decrypt_vault_entry, encrypt_entry
        blob = encrypt_entry(self.fernet, {"service": "Real", "password": "secret"})
        decoy_key = decoy.build_decoy_fernet("fake_vault", self.salt)
        with patch("core.decoy.reset_fake_vault"):
            with self.assertRaises(Exception):
                decrypt_vault_entry(decoy_key, blob, fake=True)


if __name__ == "__main__":
    unittest.main()
