"""Unit tests for tray_icons_menu.models."""

from __future__ import annotations

import unittest

from tray_icons_menu.models import (
    TrayIconEntry,
    normalize_display_name,
    sort_and_filter_entries,
)


def _make_entry(
    display_name: str,
    tooltip: str = "",
    process_name: str = "app.exe",
    uid: int = 1,
) -> TrayIconEntry:
    return TrayIconEntry(
        hwnd=100,
        uid=uid,
        callback_message=0x8000,
        pid=1234,
        process_name=process_name,
        tooltip=tooltip or display_name,
        display_name=display_name,
        location="visible",
        hicon=0,
        exe_path="",
    )


class TestModels(unittest.TestCase):
    def test_normalize_display_name_multiline_and_fallback(self) -> None:
        self.assertEqual(
            normalize_display_name("Dropbox 283.4\r\nUp to date", "Dropbox.exe"),
            "Dropbox 283.4",
        )
        self.assertEqual(
            normalize_display_name("   \r\n\t  ", "VeraCrypt.exe"),
            "VeraCrypt",
        )
        self.assertEqual(normalize_display_name("", ""), "Unknown")

    def test_sort_alphabetically_case_insensitive(self) -> None:
        entries = [
            _make_entry("VeraCrypt", uid=3),
            _make_entry("agySleepPC", uid=1),
            _make_entry("Dropbox", uid=2),
        ]
        sorted_names = [e.display_name for e in sort_and_filter_entries(entries, "")]
        self.assertEqual(sorted_names, ["agySleepPC", "Dropbox", "VeraCrypt"])

    def test_filter_matches_display_tooltip_or_process(self) -> None:
        entries = [
            _make_entry("Speaker: 25%", tooltip="Speaker: 25%", process_name="sndvol.exe"),
            _make_entry("Handy v0.10", tooltip="Handy ASR", process_name="handy.exe"),
            _make_entry("VeraCrypt", tooltip="VeraCrypt", process_name="VeraCrypt.exe"),
        ]
        by_proc = [e.display_name for e in sort_and_filter_entries(entries, "sndvol")]
        self.assertEqual(by_proc, ["Speaker: 25%"])

        by_tip = [e.display_name for e in sort_and_filter_entries(entries, "asr")]
        self.assertEqual(by_tip, ["Handy v0.10"])


if __name__ == "__main__":
    unittest.main()
