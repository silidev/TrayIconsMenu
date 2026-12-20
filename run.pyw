"""Console-less entry point for TrayIconsMenu."""

from __future__ import annotations

import sys

from tray_icons_menu.tray import TrayIconsMenuApp


if __name__ == "__main__":
    sys.exit(TrayIconsMenuApp().run())
