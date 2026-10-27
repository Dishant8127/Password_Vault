"""Regression tests for the security-hardening changes (recovery codes, policy,
lockout escalation, backup allow-list, SMTP TLS, e-mail escaping)."""
import base64
import hashlib
import math
import smtplib
import sqlite3
import ssl
import unittest
from contextlib import closing
from unittest.mock import MagicMock, patch

from core import database, mailer, otp, utils
from test_security_controls import IsolatedVaultTest


class RecoveryCodeTests(IsolatedVaultTest):
    def test_codes_have_at_least_60_bits_and_no_lookalikes(self):
        codes = otp.generate_recovery_codes()
        self.assertEqual(len(codes), 5)
        self.assertEqual(len(set(codes)), 5)
        for code in codes:
            body = code.replace("-", "")
            self.assertEqual(len(body), 12)
            self.assertTrue(set(body) <= set(otp.RECOVERY_ALPHABET))
            self.assertFalse(set(body) & set("0O1I"))
        bits = 12 * math.log2(len(otp.RECOVERY_ALPHABET))
        self.assertGreaterEqual(bits, 60)

    def test_hashes_are_salted_and_not_plain_sha256(self):
        code = otp.generate_recovery_codes(1)[0]
        database.save_recovery_codes([code])
        first = self._stored()[0]
        database.save_recovery_codes([code])
        second = self._stored()[0]
        self.assertNotEqual(first, second)                     # per-code salt
        self.assertTrue(first.startswith("rc1$"))
        self.assertNotEqual(first, hashlib.sha256(code.encode()).hexdigest())

    def test_code_is_single_use_and_case_insensitive(self):
        code = otp.generate_recovery_codes(1)[0]
        database.save_recovery_codes([code])
        self.assertFalse(database.verify_and_consume_recovery_code("AAAAA-AAAAA"))
        self.assertTrue(database.verify_and_consume_recovery_code(" " + code.lower() + " "))
        self.assertFalse(database.verify_and_consume_recovery_code(code))
        self.assertEqual(database.count_recovery_codes(), 0)

    def test_legacy_sha256_hashes_still_work(self):
        legacy = hashlib.sha256(b"T7Q4-M9W2").hexdigest()
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("DELETE FROM recovery_codes")
            conn.execute("INSERT INTO recovery_codes (code_hash) VALUES (?)", (legacy,))
            conn.commit()
        self.assertTrue(database.verify_and_consume_recovery_code("T7Q4-M9W2"))
        self.assertEqual(database.count_recovery_codes(), 0)

    def test_tampered_hash_parameters_are_rejected(self):
        self.assertFalse(database.recovery_code_matches("X", "rc1$1$AAAA$AAAA"))          # too cheap
        self.assertFalse(database.recovery_code_matches("X", "rc1$999999999$AAAA$AAAA"))  # DoS size
        self.assertFalse(database.recovery_code_matches("X", "bogus"))

    def _stored(self):
        with closing(sqlite3.connect(self.db_path)) as conn:
            return [r[0] for r in conn.execute("SELECT code_hash FROM recovery_codes")]


class MasterPasswordPolicyTests(unittest.TestCase):
    def test_common_and_patterned_passwords_are_rejected(self):
        for pw in ["Password1234", "Qwerty123456", "Welcome12345", "Admin1234567",
                   "Iloveyou1234", "Abcd12345678", "Letmein12345", "Passw0rd1234",
                   "Vault1234567", "aaaaaaaaaaaa", "Ab1!Ab1!Ab1!", "short1A!"]:
            self.assertFalse(utils.is_master_password_acceptable(pw), pw)

    def test_strong_passwords_and_passphrases_are_accepted(self):
        for pw in ["T7#kLp9!vQ2z", "m4Xr!Lq8@Zd2Wn", "Blue-Horse-Mountain-Tiger-42@",
                   "tiger-plum-orbit-seven-lamp", "Quiet Maple Orbit Lantern 7731!"]:
            self.assertTrue(utils.is_master_password_acceptable(pw), pw)


class LockoutEscalationTests(IsolatedVaultTest):
    def test_each_lockout_round_is_longer_and_success_resets_it(self):
        rounds = []
        for _ in range(4):
            for _ in range(database.MAX_WRONG_ATTEMPTS):
                database.increment_failed_login_attempts()
            rounds.append(database.get_login_lockout_remaining())
            with closing(sqlite3.connect(self.db_path)) as conn:      # wait out the lock
                conn.execute("DELETE FROM meta WHERE k='login_lock_until'")
                conn.commit()
        self.assertTrue(all(b > a for a, b in zip(rounds, rounds[1:])), rounds)
        self.assertLessEqual(max(rounds), database.MAX_LOGIN_LOCKOUT_SECONDS)
        database.clear_failed_login_attempts()
        for _ in range(database.MAX_WRONG_ATTEMPTS):
            database.increment_failed_login_attempts()
        self.assertLessEqual(database.get_login_lockout_remaining(), 60)

    def test_lockout_is_capped(self):
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('login_lockouts', '40')")
            conn.commit()
        for _ in range(database.MAX_WRONG_ATTEMPTS):
            database.increment_failed_login_attempts()
        self.assertLessEqual(database.get_login_lockout_remaining(), database.MAX_LOGIN_LOCKOUT_SECONDS)


class BackupAllowListTests(IsolatedVaultTest):
    @staticmethod
    def _b64(text):
        return base64.b64encode(text.encode()).decode()

    def test_unknown_settings_are_rejected_in_strict_mode(self):
        evil = {"meta_table": {"login_lock_until": self._b64("0"), "force_pw_reset": self._b64("false")}}
        with closing(sqlite3.connect(self.db_path)) as conn:
            with self.assertRaises(ValueError):
                database.restore_security_import(evil, conn=conn, commit=False, strict=True, restore_files=False)
        evil_sec = {"security_table": {"evil": self._b64("x")}}
        with closing(sqlite3.connect(self.db_path)) as conn:
            with self.assertRaises(ValueError):
                database.restore_security_import(evil_sec, conn=conn, commit=False, strict=True, restore_files=False)

    def test_unknown_settings_are_skipped_in_lenient_mode_and_known_ones_restored(self):
        data = {"meta_table": {"evil_key": self._b64("x"), "alert_email": self._b64("me@example.com")}}
        with closing(sqlite3.connect(self.db_path)) as conn:
            database.restore_security_import(data, conn=conn, commit=True, strict=False, restore_files=False)
            keys = {r[0] for r in conn.execute("SELECT k FROM meta")}
        self.assertNotIn("evil_key", keys)
        self.assertEqual(database.get_alert_email(), "me@example.com")

    def test_real_export_round_trips_through_the_allow_list(self):
        database.set_alert_email("me@example.com")
        database.set_idle_lock_minutes(7)
        export = database.get_full_security_export()
        self.assertTrue(set(export["meta_table"]) <= set(database.EXPORTED_META_KEYS))
        with closing(sqlite3.connect(self.db_path)) as conn:
            database.restore_security_import(export, conn=conn, commit=True, strict=True, restore_files=False)


class MailerSecurityTests(unittest.TestCase):
    def test_alert_html_escapes_untrusted_values(self):
        html = mailer._build_security_alert_html(
            "Hi <b>x</b>,", "<script>h</script>", "<img src=x onerror=alert(1)> PC",
            "1.2.3.4<", "now", False)
        for raw in ("<img src=x", "<script>h", "<b>x</b>"):
            self.assertNotIn(raw, html)
        self.assertIn("&lt;img src=x", html)
        self.assertNotIn("<script>", mailer._build_verification_html("<script>1</script>"))

    def _send(self, smtp_ssl, smtp_plain):
        with patch.object(mailer, "get_smtp_credentials", return_value=("me@gmail.com", "app-password")), \
             patch.object(mailer, "get_alert_email", return_value="me@gmail.com"), \
             patch.object(mailer.smtplib, "SMTP_SSL", smtp_ssl), \
             patch.object(mailer.smtplib, "SMTP", smtp_plain), \
             patch("time.sleep"):
            failed = MagicMock()
            mailer._send_async("s", "<p>b</p>", True, failed_callback=failed)
        return failed

    def test_smtp_uses_a_verifying_tls_context(self):
        ssl_cls = MagicMock()
        failed = self._send(ssl_cls, MagicMock())
        ctx = ssl_cls.call_args.kwargs["context"]
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(ctx.check_hostname)
        failed.assert_not_called()

    def test_starttls_fallback_is_verified_and_never_skips_tls(self):
        ssl_cls = MagicMock(side_effect=OSError("465 blocked"))
        plain = MagicMock()
        self._send(ssl_cls, plain)
        server = plain.return_value
        ctx = server.starttls.call_args.kwargs["context"]
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        server.starttls.assert_called()

    def test_credentials_are_not_sent_if_starttls_fails(self):
        ssl_cls = MagicMock(side_effect=OSError("465 blocked"))
        plain = MagicMock()
        plain.return_value.starttls.side_effect = smtplib.SMTPNotSupportedError("no STARTTLS")
        failed = self._send(ssl_cls, plain)
        plain.return_value.login.assert_not_called()
        failed.assert_called()


if __name__ == "__main__":
    unittest.main()
