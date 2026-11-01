"""Fetch and verify signed Password Vault update releases."""
import os
import re
import hashlib
import hmac
import tempfile
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from core.config import APP_VERSION
from core.update_signing import (
    MANIFEST_URL,
    MAX_INSTALLER_BYTES,
    MAX_MANIFEST_BYTES,
    verify_installer_hash,
    verify_update_manifest,
)


def _version_tuple(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d+\.\d+\.\d+", value):
        raise ValueError("Invalid semantic version")
    return tuple(int(part) for part in value.split("."))


def check_for_update(current_version=APP_VERSION, timeout=8):
    """Return a verified newer release manifest, or None when no update is available."""
    request = Request(
        MANIFEST_URL,
        headers={"Accept": "application/json", "User-Agent": "Password-Vault-Updater"},
    )
    with urlopen(request, timeout=timeout) as response:
        raw = response.read(MAX_MANIFEST_BYTES + 1)
    if len(raw) > MAX_MANIFEST_BYTES:
        raise ValueError("Update manifest is too large")
    manifest = verify_update_manifest(raw)
    if _version_tuple(manifest["version"]) <= _version_tuple(current_version):
        return None
    return manifest


def download_verified_installer(
    manifest, destination_dir=None, timeout=60, progress_callback=None
):
    """Download an authenticated update, verify its SHA-256, and atomically save it."""
    manifest = verify_update_manifest(manifest)
    destination = Path(destination_dir or Path(tempfile.gettempdir()) / "PasswordVault_Updates")
    destination.mkdir(parents=True, exist_ok=True)
    installer_path = destination / f"Password_Vault_Setup_{manifest['version']}.exe"
    if installer_path.exists() and verify_installer_hash(installer_path, manifest["sha256"]):
        if progress_callback:
            size = installer_path.stat().st_size
            progress_callback(size, size)
        return str(installer_path)

    request = Request(
        manifest["download_url"],
        headers={"User-Agent": "Password-Vault-Updater"},
    )
    temporary_path = None
    digest = hashlib.sha256()
    total = 0
    try:
        with urlopen(request, timeout=timeout) as response:
            final_url = urlparse(response.geturl())
            if final_url.scheme != "https" or not (
                final_url.hostname == "github.com"
                or (final_url.hostname and final_url.hostname.endswith(".githubusercontent.com"))
            ):
                raise ValueError("Installer download redirected to an untrusted host")
            content_length = response.headers.get("Content-Length")
            if content_length and int(content_length) > MAX_INSTALLER_BYTES:
                raise ValueError("Installer exceeds the allowed download size")
            expected_size = int(content_length) if content_length else None
            if progress_callback:
                progress_callback(0, expected_size)

            descriptor, temporary_path = tempfile.mkstemp(
                prefix=".password_vault_update_", suffix=".tmp", dir=destination
            )
            with os.fdopen(descriptor, "wb") as installer_file:
                while True:
                    block = response.read(1024 * 1024)
                    if not block:
                        break
                    total += len(block)
                    if total > MAX_INSTALLER_BYTES:
                        raise ValueError("Installer exceeds the allowed download size")
                    digest.update(block)
                    installer_file.write(block)
                    if progress_callback:
                        progress_callback(total, expected_size)
                installer_file.flush()
                os.fsync(installer_file.fileno())

        if total == 0:
            raise ValueError("Downloaded installer is empty")
        if not hmac.compare_digest(digest.hexdigest(), manifest["sha256"]):
            raise ValueError("Installer checksum does not match the signed update manifest")
        os.replace(temporary_path, installer_path)
        temporary_path = None
        return str(installer_path)
    finally:
        if temporary_path and os.path.exists(temporary_path):
            os.remove(temporary_path)
