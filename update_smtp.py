"""Interactively update SMTP credentials without keeping them in source code."""
import getpass

from core.crypto import build_fernet, derive_key
from core import secretkey
from core.database import (
    get_kdf_params,
    has_master_password_verifier,
    load_salt,
    set_smtp_credentials,
    verify_master_password,
)


def update_smtp_credentials():
    if not has_master_password_verifier():
        print("Open the vault and sign in once before updating SMTP credentials.")
        return 1

    user = input("SMTP account email: ").strip()
    smtp_password = getpass.getpass("SMTP app password: ")
    master_password = getpass.getpass("Vault master password: ")
    if not user or not smtp_password or not master_password:
        print("All fields are required.")
        return 1

    try:
        fernet = build_fernet(
            derive_key(master_password, load_salt(), params=get_kdf_params(),
                       secret=secretkey.load_local_secret() if get_kdf_params().get("sk") else None)
        )
        if not verify_master_password(fernet):
            print("Master password verification failed; credentials were not changed.")
            return 1
        set_smtp_credentials(user, smtp_password, fernet)
    except Exception as exc:
        print(f"Could not update SMTP credentials ({type(exc).__name__}).")
        return 1

    print("SMTP credentials saved encrypted in the vault.")
    return 0


if __name__ == "__main__":
    raise SystemExit(update_smtp_credentials())
