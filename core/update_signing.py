"""Ed25519-authenticated update manifests for the Password Vault updater."""
import base64
import hashlib
import hmac
import json
import re

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


UPDATE_PUBLIC_KEY_B64 = "eYR6kU9SBa2Hz8uW9CTTy4wjn70piXdOnVKAv8VoPQ4="
UPDATE_OWNER = "Dishant8127"
UPDATE_REPO = "Password_Vault_Releases"
UPDATE_ASSET = "Password_Vault_Setup.exe"
MANIFEST_URL = f"https://github.com/{UPDATE_OWNER}/{UPDATE_REPO}/releases/latest/download/latest.json"
MAX_MANIFEST_BYTES = 64 * 1024
MAX_INSTALLER_BYTES = 512 * 1024 * 1024


def _canonical_bytes(manifest):
    unsigned = {key: value for key, value in manifest.items() if key != "signature"}
    return json.dumps(unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def sign_update_manifest(manifest, private_key_b64):
    """Return manifest signed with a base64-encoded raw Ed25519 private key."""
    try:
        private_bytes = base64.b64decode(private_key_b64, validate=True)
        if len(private_bytes) != 32:
            raise ValueError("wrong key length")
        private_key = Ed25519PrivateKey.from_private_bytes(private_bytes)
    except Exception as exc:
        raise ValueError("UPDATE_SIGNING_PRIVATE_KEY is not a valid Ed25519 key") from exc

    signed = dict(manifest)
    signed["signature_algorithm"] = "Ed25519"
    signed["signature"] = base64.b64encode(private_key.sign(_canonical_bytes(signed))).decode("ascii")
    return signed


def verify_update_manifest(raw_or_dict, public_key_b64=UPDATE_PUBLIC_KEY_B64):
    """Parse and verify manifest signature, version, checksum, and fixed download origin."""
    if isinstance(raw_or_dict, bytes):
        if len(raw_or_dict) > MAX_MANIFEST_BYTES:
            raise ValueError("Update manifest is too large")
        try:
            manifest = json.loads(raw_or_dict.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Update manifest is not valid JSON") from exc
    elif isinstance(raw_or_dict, dict):
        manifest = dict(raw_or_dict)
    else:
        raise ValueError("Update manifest must be JSON bytes or an object")

    required = {
        "schema_version", "version", "tag", "installer", "download_url", "sha256",
        "signature_algorithm", "signature",
    }
    if set(manifest) != required:
        raise ValueError("Update manifest fields are missing or unexpected")
    if manifest["schema_version"] != 1:
        raise ValueError("Unsupported update manifest version")
    version = manifest["version"]
    if not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Update version is invalid")
    tag = f"v{version}"
    if manifest["tag"] != tag or manifest["installer"] != UPDATE_ASSET:
        raise ValueError("Update manifest identifies an unexpected release")
    expected_url = (
        f"https://github.com/{UPDATE_OWNER}/{UPDATE_REPO}/releases/download/"
        f"{tag}/{UPDATE_ASSET}"
    )
    if manifest["download_url"] != expected_url:
        raise ValueError("Update download URL is not an approved release URL")
    digest = manifest["sha256"]
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Update checksum is invalid")
    if manifest["signature_algorithm"] != "Ed25519":
        raise ValueError("Update signature algorithm is not supported")

    try:
        public_bytes = base64.b64decode(public_key_b64, validate=True)
        signature = base64.b64decode(manifest["signature"], validate=True)
        if len(public_bytes) != 32 or len(signature) != 64:
            raise ValueError("wrong key or signature length")
        public_key = Ed25519PublicKey.from_public_bytes(public_bytes)
        public_key.verify(signature, _canonical_bytes(manifest))
    except (InvalidSignature, ValueError, TypeError) as exc:
        raise ValueError("Update signature verification failed") from exc

    return manifest


def verify_installer_hash(path, expected_sha256):
    digest = hashlib.sha256()
    with open(path, "rb") as installer:
        for block in iter(lambda: installer.read(1024 * 1024), b""):
            digest.update(block)
    return hmac.compare_digest(digest.hexdigest(), expected_sha256)
