"""Every theme key referenced as colors['x'] in the GUI must exist in BOTH themes
(a missing key only fails at runtime, when that screen is first opened)."""
import glob
import os
import re
import sys
import unittest
from unittest.mock import MagicMock

for _m in ("PyQt6", "PyQt6.QtCore", "PyQt6.QtWidgets", "PyQt6.QtGui", "winreg"):
    sys.modules.setdefault(_m, MagicMock())

from gui.theme import THEMES  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATTERN = re.compile(r"""(?:\bcolors|\btheme_colors|\bself\.colors|\bself\.theme_colors)\[\s*['"](\w+)['"]\s*\]""")


class ThemeKeyTests(unittest.TestCase):
    def test_every_referenced_theme_key_exists_in_both_themes(self):
        missing = []
        for path in glob.glob(os.path.join(ROOT, "gui", "**", "*.py"), recursive=True):
            if path.replace("\\", "/").endswith("components/buttons.py"):
                continue    # uses its own local colour dict with a 'hover' key, not the theme
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            for key in set(PATTERN.findall(text)):
                for name, theme in THEMES.items():
                    if key not in theme:
                        missing.append(f"{os.path.relpath(path, ROOT)}: '{key}' missing in {name}")
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
