"""Pure data models, normalization, sorting, and filtering for tray entries."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Sequence


@dataclass(frozen=True)
class TrayIconEntry:
    """Snapshot of a single active Windows notification-area icon."""

    hwnd: int
    uid: int
    callback_message: int
    pid: int
    process_name: str
    tooltip: str
    display_name: str
    location: Literal["visible", "overflow"]
    hicon: int
    exe_path: str


def normalize_display_name(tooltip: str, process_name: str) -> str:
    """Derive a clean single-line label from tooltip, falling back to process name."""
    for raw_line in tooltip.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = " ".join(raw_line.split()).strip()
        if line:
            return line
    proc = process_name.strip()
    if proc.lower().endswith(".exe"):
        proc = proc[:-4]
    return proc or "Unknown"


def sort_and_filter_entries(
    entries: Sequence[TrayIconEntry], query: str
) -> list[TrayIconEntry]:
    """Filter entries by case-insensitive substring and sort alphabetically."""
    needle = query.strip().casefold()
    if not needle:
        filtered = list(entries)
    else:
        filtered = [
            entry
            for entry in entries
            if needle in entry.display_name.casefold()
            or needle in entry.tooltip.casefold()
            or needle in entry.process_name.casefold()
        ]
    filtered.sort(
        key=lambda e: (e.display_name.casefold(), e.process_name.casefold(), e.uid)
    )
    return filtered
