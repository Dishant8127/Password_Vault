"""Generate an Ed25519 update-signing key outside the repository."""
import base64
import os
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def main():
    local_app_data = os.environ.get("LOCALAPPDATA")
    if not local_app_data:
        raise SystemExit("LOCALAPPDATA is unavailable; refusing to write the private key into the repo")

    key_dir = Path(local_app_data) / "PasswordVaultReleaseSigning"
    key_dir.mkdir(parents=True, exist_ok=True)
    private_path = key_dir / "update_ed25519_private.b64"
    if private_path.exists():
        raise SystemExit(f"Private key already exists; refusing to overwrite: {private_path}")

    private_key = Ed25519PrivateKey.generate()
    private_bytes = private_key.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_bytes = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    private_path.write_text(base64.b64encode(private_bytes).decode("ascii"), encoding="ascii")

    print("Public key (safe to embed in the app):")
    print(base64.b64encode(public_bytes).decode("ascii"))
    print(f"Private key saved outside the repo at: {private_path}")
    print("Add that file's one-line contents to the UPDATE_SIGNING_PRIVATE_KEY Actions secret.")
    print("Never commit or send the private key. Keep an offline backup for key rotation/recovery.")


if __name__ == "__main__":
    main()
