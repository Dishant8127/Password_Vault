
import logging
import os
import sys
import traceback
from core.config import APP_DIR

APP_DATA_DIR = str(APP_DIR)

if not os.path.exists(APP_DATA_DIR):
    try:
        os.makedirs(APP_DATA_DIR)
    except OSError:
        pass

LOG_FILE = os.path.join(APP_DATA_DIR, 'app.log')

import re
from logging.handlers import RotatingFileHandler

_REDACTIONS = (
    (re.compile(r"gAAAA[A-Za-z0-9_\-=]{16,}"), "[encrypted-token]"),
    (re.compile(r"PV1(?:-[A-Z0-9]{4}){7}", re.IGNORECASE), "[secret-key]"),
    (re.compile(r"(?i)\b(password|passwd|secret|otp|token|code)(\s*[=:]\s*)\S+"), r"\1\2[redacted]"),
)


def redact(text: str) -> str:
    """Last line of defence: secrets must never reach a log file, even by accident."""
    for pattern, replacement in _REDACTIONS:
        text = pattern.sub(replacement, text)
    return text


class RedactingFormatter(logging.Formatter):
    def format(self, record):
        return redact(super().format(record))


def setup_logger(name='Password_Vault', log_file=None, max_bytes=512 * 1024, backups=3):
    """
    Configure application logging.
    * A rotating file log (app.log in the protected app-data folder) in EVERY build, so a
      packaged, console-less release can still be supported.
    * A console log only when running from source.
    """
    log_file = LOG_FILE if log_file is None else log_file
    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG)
    for handler in list(logger.handlers):          # never stack duplicate handlers
        logger.removeHandler(handler)
        try:
            handler.close()
        except Exception:
            pass

    if not getattr(sys, 'frozen', False):
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(RedactingFormatter('%(levelname)s: %(message)s'))
        logger.addHandler(console_handler)

    try:
        file_handler = RotatingFileHandler(log_file, maxBytes=max_bytes, backupCount=backups, encoding="utf-8")
        file_handler.setLevel(logging.INFO)
        file_handler.setFormatter(RedactingFormatter('%(asctime)s %(levelname)s %(name)s: %(message)s'))
        logger.addHandler(file_handler)
    except OSError:
        pass                                          # logging must never stop the app from starting

    return logger


logger = setup_logger()

from core.config import APP_VERSION  # noqa: E402
logger.info("Password Vault %s starting", APP_VERSION)

def log_exception(exc_type, exc_value, exc_traceback):
    """Log uncaught exceptions"""
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return

    logger.critical("Uncaught exception", exc_info=(exc_type, exc_value, exc_traceback))

sys.excepthook = log_exception

def get_resource_path(relative_path):
    """Get absolute path to resource, works for dev and for PyInstaller"""
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(os.path.join(os.path.dirname(os.path.dirname(__file__))))

    return os.path.join(base_path, relative_path)
