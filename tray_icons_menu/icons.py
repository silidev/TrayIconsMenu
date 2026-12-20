"""In-memory 16x16 ARGB Win32 HICON and multi-size .ico generator for TrayIconsMenu."""

from __future__ import annotations

import ctypes
import struct
from pathlib import Path

from .win32_api import BITMAPV5HEADER, ICONINFO, gdi32, user32

_SIZE = 16


def _render_badge_pixels(size: int) -> bytes:
    """Render a size x size bottom-up BGRA icon: rounded blue badge with 3 white list bars."""
    buf = bytearray(size * size * 4)
    scale = size / 16.0
    for y in range(size):
        sy = y / scale
        for x in range(size):
            sx = x / scale
            in_box = 1.0 <= sx < 15.0 and 1.0 <= sy < 15.0
            is_corner = (
                (sx < 2.0 or sx >= 14.0) and (sy < 2.0 or sy >= 14.0)
            )
            if not in_box or is_corner:
                continue

            row_hit = any(abs(sy - (r + 0.5)) < 0.55 for r in (4, 8, 12))
            is_bullet = row_hit and (3.0 <= sx < 5.0)
            is_line = row_hit and (6.0 <= sx < 13.0)
            is_border = sx < 2.0 or sx >= 14.0 or sy < 2.0 or sy >= 14.0

            if is_bullet or is_line:
                b, g, r, a = 255, 255, 255, 255
            elif is_border:
                b, g, r, a = 190, 110, 30, 255
            else:
                b, g, r, a = 225, 132, 38, 255

            idx = ((size - 1 - y) * size + x) * 4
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

    pixels = _render_badge_pixels(_SIZE)
    ctypes.memmove(bits, pixels, len(pixels))

    info = ICONINFO(fIcon=True, hbmMask=mask_bmp, hbmColor=color_bmp)
    hicon = int(user32.CreateIconIndirect(ctypes.byref(info)))
    gdi32.DeleteObject(color_bmp)
    gdi32.DeleteObject(mask_bmp)
    return hicon


def write_app_ico(path: Path) -> None:
    """Write a 16x16 + 32x32 Windows .ico file for shortcuts."""
    sizes = (16, 32)
    images: list[bytes] = []
    for sz in sizes:
        pixels = _render_badge_pixels(sz)
        mask_stride = ((sz + 31) // 32) * 4
        and_mask = bytes(mask_stride * sz)
        bih = struct.pack(
            "<IIIHHIIIIII",
            40, sz, sz * 2, 1, 32, 0, len(pixels) + len(and_mask), 0, 0, 0, 0,
        )
        images.append(bih + pixels + and_mask)

    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    entries = bytearray()
    for sz, img in zip(sizes, images):
        entries.extend(struct.pack("<BBBBHHII", sz, sz, 0, 0, 1, 32, len(img), offset))
        offset += len(img)

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(header + bytes(entries) + b"".join(images))


def destroy_icon(hicon: int) -> None:
    """Destroy an owned HICON if non-zero."""
    if hicon:
        user32.DestroyIcon(hicon)
