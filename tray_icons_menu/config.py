"""Configuration loading, saving, and hotkey parsing for TrayIconsMenu."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

_MOD_MAP: dict[str, int] = {
    "alt": MOD_ALT,
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "shift": MOD_SHIFT,
    "win": MOD_WIN,
    "windows": MOD_WIN,
}

_SPECIAL_VKS: dict[str, int] = {
    "space": 0x20,
    "tab": 0x09,
    "enter": 0x0D,
    "return": 0x0D,
    "esc": 0x1B,
    "escape": 0x1B,
    "insert": 0x2D,
    "delete": 0x2E,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pagedown": 0x22,
    "up": 0x26,
    "down": 0x28,
    "left": 0x25,
    "right": 0x27,
    **{f"f{n}": 0x6F + n for n in range(1, 25)},
}


@dataclass(frozen=True)
class AppConfig:
    """User configuration persisted in %LOCALAPPDATA%\\TrayIconsMenu\\config.json."""

    hotkey: str = ""
    max_visible_items: int = 0
    popup_width: int = 340
    show_process_name: bool = True


def get_config_path() -> Path:
    """Return the path to config.json in LOCALAPPDATA."""
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    return base / "TrayIconsMenu" / "config.json"


def ensure_config_file(path: Path | None = None) -> Path:
    """Create config.json with defaults if missing and return its path."""
    target = path or get_config_path()
    if not target.exists():
        save_config(AppConfig(), target)
    return target


def load_config(path: Path | None = None) -> AppConfig:
    """Load AppConfig from JSON, falling back to defaults for missing/invalid fields."""
    target = path or get_config_path()
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return AppConfig()
    except (OSError, json.JSONDecodeError):
        return AppConfig()

    hotkey = raw.get("hotkey", "")
    max_items = raw.get("maxVisibleItems", 0)
    width = raw.get("popupWidth", 340)
    show_proc = raw.get("showProcessName", True)

    return AppConfig(
        hotkey=hotkey.strip() if isinstance(hotkey, str) else "",
        max_visible_items=max(0, min(200, int(max_items))) if isinstance(max_items, int) else 0,
        popup_width=max(240, min(1200, int(width))) if isinstance(width, int) else 340,
        show_process_name=bool(show_proc) if isinstance(show_proc, bool) else True,
    )


def save_config(config: AppConfig, path: Path | None = None) -> None:
    """Persist AppConfig to JSON with readable formatting."""
    target = path or get_config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "hotkey": config.hotkey,
        "maxVisibleItems": config.max_visible_items,
        "popupWidth": config.popup_width,
        "showProcessName": config.show_process_name,
    }
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def parse_hotkey(spec: str) -> tuple[int, int] | None:
    """Parse a hotkey string like 'Win+Alt+T' into (modifiers, vk), or None if empty/invalid."""
    cleaned = spec.strip()
    if not cleaned:
        return None
    parts = [p.strip().lower() for p in cleaned.split("+") if p.strip()]
    if len(parts) < 2:
        return None

    modifiers = 0
    for mod in parts[:-1]:
        flag = _MOD_MAP.get(mod)
        if flag is None:
            return None
        modifiers |= flag

    key = parts[-1]
    if key in _SPECIAL_VKS:
        vk = _SPECIAL_VKS[key]
    elif len(key) == 1 and ("a" <= key <= "z" or "0" <= key <= "9"):
        vk = ord(key.upper())
    else:
        return None

    return (modifiers | MOD_NOREPEAT, vk)
