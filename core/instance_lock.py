"""
Single-instance guard.

Two copies of the app unlocked at the same time are dangerous: one can re-key the vault
(password change, Secret Key, KDF upgrade) while the other keeps writing with the OLD key,
which makes everything it saves unreadable. An operating-system file lock (released
automatically if the process dies) makes a second copy refuse to start.
"""
import os


class SingleInstance:
    def __init__(self, path, mutex_name="PasswordVaultSingleInstance"):
        self.path = path
        self.mutex_name = mutex_name
        self._fh = None
        self._mutex = None
        self.active = False          # True when a real OS lock is held

    def acquire(self) -> bool:
        """True = this is the only instance (or locking is unavailable: fail open, never brick the app)."""
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            fh = open(self.path, "a+b")
        except OSError:
            return True
        try:
            fh.seek(0, os.SEEK_END)
            if fh.tell() == 0:
                fh.write(b"0")
                fh.flush()
            fh.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fh.close()
            return False                      # somebody else holds the lock
        except Exception:
            fh.close()
            return True
        self._fh = fh
        self.active = True
        if os.name == "nt":                   # lets the installer (Inno Setup AppMutex) see the app
            try:
                import ctypes
                self._mutex = ctypes.windll.kernel32.CreateMutexW(None, False, self.mutex_name)
            except Exception:
                self._mutex = None
        return True

    def release(self):
        fh, self._fh = self._fh, None
        self.active = False
        if fh is None:
            return
        try:
            if os.name == "nt":
                import msvcrt
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        except Exception:
            pass
        try:
            fh.close()
        except Exception:
            pass
