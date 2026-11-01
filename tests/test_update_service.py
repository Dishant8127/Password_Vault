"""Offline coverage for update selection and installer integrity checks."""
import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import update_service


class FakeResponse(io.BytesIO):
    def __init__(self, data, url="https://github.com/Dishant8127/Password_Vault_Releases/releases/download/v2.1.0/Password_Vault_Setup.exe"):
        super().__init__(data)
        self.headers = {}
        self.url = url

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()

    def geturl(self):
        return self.url


class UpdateServiceTests(unittest.TestCase):
    def setUp(self):
        self.payload = b"verified installer bytes"
        self.manifest = {
            "schema_version": 1,
            "version": "2.1.0",
            "tag": "v2.1.0",
            "installer": "Password_Vault_Setup.exe",
            "download_url": "https://github.com/Dishant8127/Password_Vault_Releases/releases/download/v2.1.0/Password_Vault_Setup.exe",
            "sha256": hashlib.sha256(self.payload).hexdigest(),
            "signature_algorithm": "Ed25519",
            "signature": "test-signature",
        }

    def test_check_returns_only_newer_verified_release(self):
        with patch.object(update_service, "urlopen", side_effect=lambda *_args, **_kwargs: FakeResponse(b"signed manifest")), \
             patch.object(update_service, "verify_update_manifest", return_value=self.manifest):
            self.assertEqual(update_service.check_for_update("2.0.0"), self.manifest)
            self.assertIsNone(update_service.check_for_update("2.1.0"))

    def test_download_verifies_checksum_and_saves_installer(self):
        with tempfile.TemporaryDirectory() as temp_dir, \
             patch.object(update_service, "verify_update_manifest", return_value=self.manifest), \
             patch.object(update_service, "urlopen", return_value=FakeResponse(self.payload)):
            result = Path(update_service.download_verified_installer(self.manifest, temp_dir))
            self.assertEqual(result.read_bytes(), self.payload)
            self.assertEqual(result.name, "Password_Vault_Setup_2.1.0.exe")

    def test_download_reports_byte_progress_when_content_length_is_available(self):
        response = FakeResponse(self.payload)
        response.headers["Content-Length"] = str(len(self.payload))
        progress = []

        with tempfile.TemporaryDirectory() as temp_dir, \
             patch.object(update_service, "verify_update_manifest", return_value=self.manifest), \
             patch.object(update_service, "urlopen", return_value=response):
            update_service.download_verified_installer(
                self.manifest,
                temp_dir,
                progress_callback=lambda downloaded, total: progress.append((downloaded, total)),
            )

        self.assertEqual(progress[0], (0, len(self.payload)))
        self.assertEqual(progress[-1], (len(self.payload), len(self.payload)))

    def test_download_rejects_checksum_mismatch_and_cleans_temporary_file(self):
        bad_manifest = dict(self.manifest, sha256="0" * 64)
        with tempfile.TemporaryDirectory() as temp_dir, \
             patch.object(update_service, "verify_update_manifest", return_value=bad_manifest), \
             patch.object(update_service, "urlopen", return_value=FakeResponse(self.payload)):
            with self.assertRaisesRegex(ValueError, "checksum"):
                update_service.download_verified_installer(bad_manifest, temp_dir)
            self.assertEqual(list(Path(temp_dir).iterdir()), [])

    def test_download_rejects_untrusted_redirect(self):
        response = FakeResponse(self.payload, "https://example.com/malware.exe")
        with tempfile.TemporaryDirectory() as temp_dir, \
             patch.object(update_service, "verify_update_manifest", return_value=self.manifest), \
             patch.object(update_service, "urlopen", return_value=response):
            with self.assertRaisesRegex(ValueError, "untrusted host"):
                update_service.download_verified_installer(self.manifest, temp_dir)


if __name__ == "__main__":
    unittest.main()
