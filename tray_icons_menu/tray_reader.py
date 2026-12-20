"""Read Windows 10 system tray toolbars and forward clicks to target icons."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from pathlib import Path
from typing import Literal, Sequence

from .models import TrayIconEntry, normalize_display_name
from .win32_api import (
    ASFW_ANY,
    ICON_SMALL,
    ICON_SMALL2,
    MEM_COMMIT,
    MEM_RELEASE,
    MEM_RESERVE,
    PAGE_READWRITE,
    PROCESS_QUERY_LIMITED_INFORMATION,
    PROCESS_VM_OPERATION,
    PROCESS_VM_READ,
    SHFILEINFOW,
    SHGFI_ICON,
    SHGFI_SMALLICON,
    SMTO_ABORTIFHUNG,
    TB_BUTTONCOUNT,
    TB_GETBUTTON,
    TBBUTTON64,
    TBSTATE_HIDDEN,
    TRAYDATA,
    WM_GETICON,
    WM_LBUTTONDBLCLK,
    WM_LBUTTONDOWN,
    WM_LBUTTONUP,
    WM_RBUTTONDOWN,
    WM_RBUTTONUP,
    kernel32,
    shell32,
    user32,
)


def _find_tray_toolbars() -> list[tuple[Literal["visible", "overflow"], int]]:
    """Return handles to the visible and overflow ToolbarWindow32 controls."""
    toolbars: list[tuple[Literal["visible", "overflow"], int]] = []
    tray = user32.FindWindowW("Shell_TrayWnd", None)
    if tray:
        notify = user32.FindWindowExW(tray, None, "TrayNotifyWnd", None)
        syspager = user32.FindWindowExW(notify, None, "SysPager", None)
        tb_vis = user32.FindWindowExW(syspager, None, "ToolbarWindow32", None)
        if tb_vis:
            toolbars.append(("visible", int(tb_vis)))

    ovf = user32.FindWindowW("NotifyIconOverflowWindow", None)
    if ovf:
        tb_ovf = user32.FindWindowExW(ovf, None, "ToolbarWindow32", None)
        if tb_ovf:
            toolbars.append(("overflow", int(tb_ovf)))
    return toolbars


def _get_process_info(hwnd: int) -> tuple[int, str, str]:
    """Return (pid, process_name, exe_path) for a window handle."""
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    pid_val = int(pid.value)
    if not pid_val:
        return 0, "", ""

    exe_path = ""
    hproc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid_val)
    if hproc:
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(len(buf))
            if kernel32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(size)):
                exe_path = buf.value
        finally:
            kernel32.CloseHandle(hproc)
    proc_name = Path(exe_path).name if exe_path else ""
    return pid_val, proc_name, exe_path


def _extract_icon(tray_hicon: int, hwnd: int, exe_path: str) -> int:
    """Acquire an owned 16x16 HICON via CopyIcon, WM_GETICON, or SHGetFileInfoW."""
    if tray_hicon:
        copied = user32.CopyIcon(tray_hicon)
        if copied:
            return int(copied)

    for icon_type in (ICON_SMALL2, ICON_SMALL):
        res = ctypes.c_size_t()
        if user32.SendMessageTimeoutW(
            hwnd, WM_GETICON, icon_type, 0, SMTO_ABORTIFHUNG, 100, ctypes.byref(res)
        ) and res.value:
            copied = user32.CopyIcon(int(res.value))
            if copied:
                return int(copied)

    if exe_path:
        sfi = SHFILEINFOW()
        if shell32.SHGetFileInfoW(
            exe_path, 0, ctypes.byref(sfi), ctypes.sizeof(sfi), SHGFI_ICON | SHGFI_SMALLICON
        ):
            if sfi.hIcon:
                return int(sfi.hIcon)
    return 0


def _read_toolbar(
    tb_hwnd: int, location: Literal["visible", "overflow"], exclude_hwnd: int
) -> list[TrayIconEntry]:
    """Read non-hidden tray buttons from a single ToolbarWindow32."""
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(tb_hwnd, ctypes.byref(pid))
    if not pid.value:
        return []

    hproc = kernel32.OpenProcess(PROCESS_VM_OPERATION | PROCESS_VM_READ, False, pid.value)
    if not hproc:
        return []

    entries: list[TrayIconEntry] = []
    remote_buf = kernel32.VirtualAllocEx(hproc, None, 1024, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)
    if not remote_buf:
        kernel32.CloseHandle(hproc)
        return []

    try:
        count = int(user32.SendMessageW(tb_hwnd, TB_BUTTONCOUNT, 0, 0))
        read_bytes = ctypes.c_size_t()
        for idx in range(count):
            if not user32.SendMessageW(tb_hwnd, TB_GETBUTTON, idx, remote_buf):
                continue
            tbb = TBBUTTON64()
            if not kernel32.ReadProcessMemory(
                hproc, remote_buf, ctypes.byref(tbb), ctypes.sizeof(tbb), ctypes.byref(read_bytes)
            ):
                continue
            if tbb.fsState & TBSTATE_HIDDEN or not tbb.dwData:
                continue

            td = TRAYDATA()
            if not kernel32.ReadProcessMemory(
                hproc, ctypes.c_void_p(tbb.dwData), ctypes.byref(td), ctypes.sizeof(td), ctypes.byref(read_bytes)
            ):
                continue
            if not td.hwnd or td.hwnd == exclude_hwnd or not user32.IsWindow(td.hwnd):
                continue

            tooltip = ""
            if tbb.iString > 0:
                tip_buf = ctypes.create_unicode_buffer(256)
                if kernel32.ReadProcessMemory(
                    hproc, ctypes.c_void_p(tbb.iString), tip_buf, 512, ctypes.byref(read_bytes)
                ):
                    tooltip = tip_buf.value

            icon_pid, proc_name, exe_path = _get_process_info(int(td.hwnd))
            display_name = normalize_display_name(tooltip, proc_name)
            hicon = _extract_icon(int(td.hIcon), int(td.hwnd), exe_path)

            entries.append(
                TrayIconEntry(
                    hwnd=int(td.hwnd),
                    uid=int(td.uID),
                    callback_message=int(td.uCallbackMessage),
                    pid=icon_pid,
                    process_name=proc_name,
                    tooltip=tooltip,
                    display_name=display_name,
                    location=location,
                    hicon=hicon,
                    exe_path=exe_path,
                )
            )
    finally:
        kernel32.VirtualFreeEx(hproc, remote_buf, 0, MEM_RELEASE)
        kernel32.CloseHandle(hproc)
    return entries


def read_tray_icons(exclude_hwnd: int = 0) -> list[TrayIconEntry]:
    """Read all active visible and overflow tray icons (unsorted)."""
    result: list[TrayIconEntry] = []
    for location, tb_hwnd in _find_tray_toolbars():
        result.extend(_read_toolbar(tb_hwnd, location, exclude_hwnd))
    return result


def destroy_entries(entries: Sequence[TrayIconEntry]) -> None:
    """Destroy all owned HICONs held by a list of TrayIconEntry."""
    for entry in entries:
        if entry.hicon:
            user32.DestroyIcon(entry.hicon)


def forward_tray_click(
    entry: TrayIconEntry, action: Literal["left", "double", "right"]
) -> None:
    """Forward a left, double, or right click to the target tray icon's window."""
    if not user32.IsWindow(entry.hwnd) or not entry.callback_message:
        return

    user32.AllowSetForegroundWindow(entry.pid or ASFW_ANY)
    if action == "left":
        msgs = (WM_LBUTTONDOWN, WM_LBUTTONUP)
    elif action == "double":
        msgs = (WM_LBUTTONDBLCLK, WM_LBUTTONUP)
    else:
        msgs = (WM_RBUTTONDOWN, WM_RBUTTONUP)

    for msg in msgs:
        user32.PostMessageW(entry.hwnd, entry.callback_message, entry.uid, msg)
