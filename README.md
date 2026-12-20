# TrayIconsMenu

Windows system tray utility that displays all active notification-area icons (both visible and hidden in the overflow area) in one clean, alphabetically sorted, searchable popup menu.

![TrayIconsMenu alphabetically sorted, searchable Windows 10 system tray popup](assets/screenshot.png)

## Motivation

With many background tools running, finding a specific icon in Windows' unsorted system tray and overflow flyout becomes tedious. I built TrayIconsMenu because Windows has no built-in alphabetical tray overview — clicking one tray icon opens an alphabetical list with real app icons, instant type-to-search, and direct click forwarding to the original icon.

## Features

- Alphabetically sorted list of all active visible and overflow tray icons, including their real icons.
- Popup automatically resizes in width and height to fit your entries, limited only by the monitor's work area.
- Auto-focused search box for instant type-to-filter across tooltip names and process names.
- Direct click forwarding (`left`, `right`, and `double` click).
- Light and dark Windows theme support.
- Zero third-party dependencies (standard Python 3.11+ `ctypes` only).

## Tested Environment

- Tested on **Windows 10** with **Python 3.11**.

## Usage

Run without a console window:

```powershell
pythonw.exe run.pyw
```

- **Left-click the TrayIconsMenu tray icon** to open the popup (the search box is focused automatically — start typing to filter, use `Up`/`Down` to navigate, `Esc` to close).
- **Left-click** an entry (or press `Enter`) to send a left-click to the original tray icon.
- **Right-click** an entry (or press the Menu key) to open the original tray icon's context menu.
- **Middle-click** or **Ctrl+Left-click** (or `Ctrl+Enter`) to send a double-click to the original tray icon.
- **Right-click the TrayIconsMenu tray icon** to open `config.json`, reload configuration, or exit.

## Configuration

Settings are stored in `%LOCALAPPDATA%\TrayIconsMenu\config.json` (created automatically on first run):

```json
{
  "hotkey": "",
  "maxVisibleItems": 0,
  "popupWidth": 340,
  "showProcessName": true
}
```

- `hotkey`: Optional global hotkey (default `""`, disabled). Example: `"Win+Alt+T"` or `"Ctrl+Shift+F9"`.
- `maxVisibleItems`: `0` (default) sizes the popup dynamically to fit all entries up to the monitor's work area; set a positive number to cap visible rows.
- `popupWidth`: Minimum popup width in pixels (expands automatically for long labels up to the monitor width).
- `showProcessName`: Show the process name on the right when it differs from the tooltip title.

## More Tools
- Browse all my open-source Windows & Antigravity tools at [silidev.github.io](https://silidev.github.io/).
