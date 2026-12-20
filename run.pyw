"""Console-less entry point for TrayIconsMenu."""

from __future__ import annotations

import logging
import os
import sys
import traceback
from pathlib import Path

from tray_icons_menu.tray import TrayIconsMenuApp


def _setup_logging() -> None:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    log_dir = base / "TrayIconsMenu"
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=str(log_dir / "error.log"),
        level=logging.ERROR,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    def _excepthook(exc_type, exc_val, exc_tb) -> None:
        logging.error("Unhandled exception:\n%s", "".join(traceback.format_exception(exc_type, exc_val, exc_tb)))

    sys.excepthook = _excepthook


if __name__ == "__main__":
    _setup_logging()
    try:
        sys.exit(TrayIconsMenuApp().run())
    except Exception:
        logging.exception("Fatal error in TrayIconsMenu")
        sys.exit(1)
