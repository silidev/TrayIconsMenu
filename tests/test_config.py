"""Unit tests for tray_icons_menu.config."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tray_icons_menu.config import (
    MOD_ALT,
    MOD_CONTROL,
    MOD_NOREPEAT,
    MOD_SHIFT,
    MOD_WIN,
    AppConfig,
    ensure_config_file,
    load_config,
    parse_hotkey,
    save_config,
)


class TestConfig(unittest.TestCase):
    def test_default_hotkey_is_empty(self) -> None:
        cfg = AppConfig()
        self.assertEqual(cfg.hotkey, "")
        self.assertIsNone(parse_hotkey(cfg.hotkey))

    def test_save_and_load_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "TrayIconsMenu" / "config.json"
            ensure_config_file(path)
            self.assertEqual(load_config(path), AppConfig())

            custom = AppConfig(
                hotkey="Win+Alt+T",
                max_visible_items=20,
                popup_width=400,
                show_process_name=False,
            )
            save_config(custom, path)
            self.assertEqual(load_config(path), custom)

    def test_parse_hotkey_valid_and_invalid(self) -> None:
        self.assertEqual(
            parse_hotkey("Win+Alt+T"),
            (MOD_WIN | MOD_ALT | MOD_NOREPEAT, ord("T")),
        )
        self.assertEqual(
            parse_hotkey("Ctrl + Shift + F9"),
            (MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, 0x78),
        )
        self.assertIsNone(parse_hotkey(""))
        self.assertIsNone(parse_hotkey("   "))
        self.assertIsNone(parse_hotkey("T"))
        self.assertIsNone(parse_hotkey("Win+UnknownKey"))


if __name__ == "__main__":
    unittest.main()
