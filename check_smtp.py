"""Report whether SMTP credentials are stored; never prints or sends them."""
from core.database import smtp_configured


def check_smtp():
    if smtp_configured():
        print("SMTP credentials are present in the vault.")
        return 0
    print("SMTP credentials are not configured.")
    return 1


if __name__ == "__main__":
    raise SystemExit(check_smtp())
