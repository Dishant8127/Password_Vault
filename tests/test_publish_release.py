"""Offline tests for publishing release metadata without contacting GitHub."""
import base64
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts import publish_release


class PublishReleaseTests(unittest.TestCase):
    def test_publisher_script_imports_project_modules_when_run_standalone(self):
        script = Path(publish_release.__file__).resolve()
        result = subprocess.run(
            [sys.executable, str(script)],
            cwd=Path(tempfile.gettempdir()),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotIn("No module named 'core'", result.stderr)
        self.assertIn("Usage: python scripts/publish_release.py", result.stderr)

    def test_uploads_installer_and_hash_manifest_to_the_release(self):
        installer_bytes = b"synthetic installer bytes"
        calls = []

        class FakeResponse(io.BytesIO):
            status = 201

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                self.close()

        def fake_urlopen(request, timeout):
            calls.append(request)
            if request.method == "POST" and request.full_url.endswith("/releases"):
                body = json.dumps({
                    "upload_url": "https://uploads.github.com/repos/Dishant8127/Password_Vault_Releases/releases/42/assets{?name,label}",
                    "id": 42,
                }).encode()
                return FakeResponse(body)
            return FakeResponse(b"{}")

        with tempfile.TemporaryDirectory() as temp_dir:
            installer = Path(temp_dir) / publish_release.ASSET_NAME
            installer.write_bytes(installer_bytes)
            private_key = Ed25519PrivateKey.generate()
            private_key_b64 = base64.b64encode(private_key.private_bytes(
                serialization.Encoding.Raw,
                serialization.PrivateFormat.Raw,
                serialization.NoEncryption(),
            )).decode("ascii")
            public_key_b64 = base64.b64encode(private_key.public_key().public_bytes(
                serialization.Encoding.Raw,
                serialization.PublicFormat.Raw,
            )).decode("ascii")
            with patch.object(publish_release, "urlopen", side_effect=fake_urlopen):
                publish_release.publish("2.0.0", installer, "test-token", private_key_b64)

        self.assertEqual(len(calls), 4)
        self.assertEqual(calls[0].method, "POST")
        self.assertIn("/releases", calls[0].full_url)
        self.assertTrue(json.loads(calls[0].data)["draft"])
        self.assertIn("name=Password_Vault_Setup.exe", calls[1].full_url)
        self.assertEqual(calls[1].data, installer_bytes)
        manifest = json.loads(calls[2].data)
        self.assertEqual(manifest["version"], "2.0.0")
        self.assertEqual(manifest["tag"], "v2.0.0")
        self.assertEqual(manifest["sha256"], hashlib.sha256(installer_bytes).hexdigest())
        self.assertEqual(manifest["installer"], publish_release.ASSET_NAME)
        from core.update_signing import verify_update_manifest
        self.assertEqual(verify_update_manifest(manifest, public_key_b64), manifest)
        self.assertEqual(calls[3].method, "PATCH")
        self.assertEqual(calls[3].full_url, "https://api.github.com/repos/Dishant8127/Password_Vault_Releases/releases/42")
        self.assertFalse(json.loads(calls[3].data)["draft"])

    def test_rejects_non_semver_version_before_network_access(self):
        with self.assertRaisesRegex(ValueError, "MAJOR.MINOR.PATCH"):
            publish_release.publish("latest", Path("not-needed.exe"), "test-token", "invalid")


if __name__ == "__main__":
    unittest.main()
