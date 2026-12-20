"""In-memory 16x16 ARGB Win32 HICON generator for TrayIconsMenu."""

from __future__ import annotations

import ctypes
from ctypes import wintypes

from .win32_api import BITMAPV5HEADER, ICONINFO, gdi32, user32

_SIZE = 16


def _draw_icon_pixels() -> bytes:
    """Render a 16x16 BGRA icon: rounded blue badge with 3 crisp white list lines."""
    buf = bytearray(_SIZE * _SIZE * 4)
    for y in range(_SIZE):
        for x in range(_SIZE):
            # Rounded 14x14 badge centered in 16x16
            in_x = 1 <= x <= 14
            in_y = 1 <= y <= 14
            is_corner = (x in (1, 14) and y in (1, 14))
            if not (in_x and in_y) or is_corner:
                continue

            # White list bars (3 horizontal rows with small bullet dot)
            is_bar_row = y in (4, 8, 12)
            is_bullet = is_bar_row and x in (3, 4)
            is_line = is_bar_row and (6 <= x <= 12)
            if is_bullet or is_line:
                b, g, r, a = 255, 255, 255, 255
            elif x in (1, 14) or y in (1, 14):
                # Subtle border
                b, g, r, a = 190, 110, 30, 255
            else:
                # Deep Windows-blue gradient
                b, g, r, a = 225, 132, 38, 255

            idx = ((_SIZE - 1 - y) * _SIZE + x) * 4
            buf[idx : idx + 4] = bytes((b, g, r, a))
    return bytes(buf)


def create_app_icon() -> int:
    """Create and return a 16x16 HICON for the TrayIconsMenu tray icon."""
    bmi = BITMAPV5HEADER()
    bmi.bV5Size = ctypes.sizeof(BITMAPV5HEADER)
    bmi.bV5Width = _SIZE
    bmi.bV5Height = _SIZE
    bmi.bV5Planes = 1
    bmi.bV5BitCount = 32
    bmi.bV5Compression = 3  # BI_BITFIELDS
    bmi.bV5RedMask = 0x00FF0000
    bmi.bV5GreenMask = 0x0000FF00
    bmi.bV5BlueMask = 0x000000FF
    bmi.bV5AlphaMask = 0xFF000000

    bits = ctypes.c_void_p()
    hdc = user32.GetDC(None)
    color_bmp = gdi32.CreateDIBSection(
        hdc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0
    )
    user32.ReleaseDC(None, hdc)
    mask_bmp = gdi32.CreateBitmap(_SIZE, _SIZE, 1, 1, None)

    pixels = _draw_icon_pixels()
    ctypes.memmove(bits, pixels, len(pixels))

    info = ICONINFO(fIcon=True, hbmMask=mask_bmp, hbmColor=color_bmp)
    hicon = int(user32.CreateIconIndirect(ctypes.byref(info)))
    gdi32.DeleteObject(color_bmp)
    gdi32.DeleteObject(mask_bmp)
    return hicon


def destroy_icon(hicon: int) -> None:
    """Destroy an owned HICON if non-zero."""
    if hicon:
        user32.DestroyIcon(hicon)
