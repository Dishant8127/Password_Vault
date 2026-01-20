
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

def setup_logger():
    """Configure application logging"""
    logger = logging.getLogger('Password_Vault')
    logger.setLevel(logging.DEBUG)

    # File Handler Removed - Logs to Console Only
    # file_handler = RotatingFileHandler(
    #     LOG_FILE, maxBytes=5*1024*1024, backupCount=2, encoding='utf-8'
    # )
    # file_formatter = logging.Formatter(
    #     '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    # )
    # file_handler.setFormatter(file_formatter)
    # logger.addHandler(file_handler)

    # Console Handler (for dev only, disable in frozen app)
    if not getattr(sys, 'frozen', False):
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(logging.Formatter('%(levelname)s: %(message)s'))
        logger.addHandler(console_handler)

    return logger

logger = setup_logger()

def log_exception(exc_type, exc_value, exc_traceback):
    """Log uncaught exceptions"""
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return

    logger.critical("Uncaught exception", exc_info=(exc_type, exc_value, exc_traceback))

# Hook global exception handler
sys.excepthook = log_exception

def get_resource_path(relative_path):
    """Get absolute path to resource, works for dev and for PyInstaller"""
    try:
        # PyInstaller creates a temp folder and stores path in _MEIPASS
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(os.path.join(os.path.dirname(os.path.dirname(__file__))))

    return os.path.join(base_path, relative_path)
