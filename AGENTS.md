# AGENTS.md — TrayIconsMenu (`TIM`)

- **Project code:** `TIM`
- **Platform:** Windows 10 (Python 3.11+, dependency-free `ctypes` only)

## Architecture

- `tray_icons_menu/config.py`: Persists `AppConfig` (`hotkey` default `""`, `maxVisibleItems` default `0` = fit screen, `popupWidth` default `340`, `showProcessName`) in `%LOCALAPPDATA%\TrayIconsMenu\config.json` and parses optional global hotkeys (`parse_hotkey`).
- `tray_icons_menu/models.py`: `TrayIconEntry` dataclass, `normalize_display_name`, and `sort_and_filter_entries`.
- `tray_icons_menu/win32_api.py`: 64-bit-safe Win32 `ctypes` bindings, structs (`TBBUTTON64`, `TRAYDATA`, `NOTIFYICONDATAW`), theme detection, and `NotifyIconSettings` promotion.
- `tray_icons_menu/icons.py`: In-memory 16x16 ARGB `HICON` generator (`CreateDIBSection` + `CreateIconIndirect`).
- `tray_icons_menu/tray_reader.py`: Reads `Shell_TrayWnd` and `NotifyIconOverflowWindow` `ToolbarWindow32` buttons via `OpenProcess` + `VirtualAllocEx` + `ReadProcessMemory`, extracts owned icons (`CopyIcon` -> `WM_GETICON` -> `SHGetFileInfoW`), and forwards clicks (`left`, `double`, `right`) via `PostMessageW`.
- `tray_icons_menu/popup.py`: Owner-drawn Win32 popup (`EDIT` live search + `LISTBOX` with icons and alphabetical list); dynamically sizes width and height to fit entries clamped to `rcWork`; auto-hides on focus loss and destroys copied `HICON`s.
- `tray_icons_menu/tray.py`: Hidden Win32 message window (`Shell_NotifyIconW` with `NIF_GUID`, `TaskbarCreated` recovery, `Local\TrayIconsMenu_TrayMutex`, optional `RegisterHotKey`).
- `run.pyw`: Console-less launcher (`pythonw.exe`).

## Testing

```powershell
python -m unittest discover -s tests -v
```
