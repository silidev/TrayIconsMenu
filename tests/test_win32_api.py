"""Regression tests ensuring every Win32 call has explicit 64-bit argtypes."""

from __future__ import annotations

import pathlib
import re
import unittest

import tray_icons_menu.win32_api as win32_api


class TestWin32Bindings(unittest.TestCase):
    def test_all_win32_calls_have_explicit_argtypes(self) -> None:
        pkg_dir = pathlib.Path(win32_api.__file__).parent
        dll_map = {
            "user32": win32_api.user32,
            "gdi32": win32_api.gdi32,
            "kernel32": win32_api.kernel32,
            "shell32": win32_api.shell32,
        }
        missing: list[str] = []
        called: set[tuple[str, str]] = set()
        for py_file in pkg_dir.glob("*.py"):
            text = py_file.read_text(encoding="utf-8")
            for match in re.finditer(r"\b(user32|gdi32|kernel32|shell32)\.([A-Za-z0-9_]+)\b", text):
                called.add((match.group(1), match.group(2)))

        for dll_name, fn_name in sorted(called):
            fn = getattr(dll_map[dll_name], fn_name)
            if fn.argtypes is None:
                missing.append(f"{dll_name}.{fn_name}")

        self.assertEqual([], missing, f"Missing 64-bit argtypes for: {missing}")


if __name__ == "__main__":
    unittest.main()
