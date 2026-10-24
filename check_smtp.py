"""Report whether SMTP credentials are stored; never prints or sends them."""
from core.database import get_smtp_credentials


def check_smtp():
    user, password = get_smtp_credentials()
    if user and password:
        print("SMTP credentials are present in the vault.")
        return 0
    print("SMTP credentials are not configured.")
    return 1


if __name__ == "__main__":
    raise SystemExit(check_smtp())
