"""Main Win32 tray icon controller and message loop for TrayIconsMenu."""

from __future__ import annotations

import ctypes
import uuid
from ctypes import wintypes
from pathlib import Path

from .config import AppConfig, ensure_config_file, load_config, parse_hotkey
from .icons import create_app_icon, destroy_icon
from .popup import TrayPopupWindow
from .win32_api import (
    ERROR_ALREADY_EXISTS,
    MF_SEPARATOR,
    MF_STRING,
    NIF_GUID,
    NIF_ICON,
    NIF_MESSAGE,
    NIF_TIP,
    NIM_ADD,
    NIM_DELETE,
    NOTIFYICONDATAW,
    TPM_RETURNCMD,
    TPM_RIGHTBUTTON,
    WM_CONTEXTMENU,
    WM_DESTROY,
    WM_HOTKEY,
    WM_LBUTTONUP,
    WM_RBUTTONUP,
    WM_TRAYICON,
    WNDCLASSEXW,
    WNDPROC,
    kernel32,
    open_in_default_editor,
    promote_tray_icon,
    shell32,
    user32,
)

_HOTKEY_ID = 1
_CMD_OPEN_MENU = 1001
_CMD_OPEN_CONFIG = 1002
_CMD_RELOAD_CONFIG = 1003
_CMD_EXIT = 1004
_TRAY_GUID = uuid.UUID("{E6B42D88-4C19-4F6B-A312-9C74D15B8802}")


class TrayIconsMenuApp:
    """Manages the hidden Win32 tray window, optional hotkey, and popup menu."""

    def __init__(self) -> None:
        self._config_path: Path = ensure_config_file()
        self._config_mtime_ns: int = self._read_mtime_ns()
        self._config: AppConfig = load_config(self._config_path)
        self._hwnd: int = 0
        self._hicon: int = create_app_icon()
        self._use_guid: bool = True
        self._popup: TrayPopupWindow | None = None
        self._hotkey_registered: bool = False
        self._taskbar_created_msg = int(user32.RegisterWindowMessageW("TaskbarCreated"))
        self._wndproc_ref = WNDPROC(self._wndproc)

    def _read_mtime_ns(self) -> int:
        try:
            return self._config_path.stat().st_mtime_ns
        except OSError:
            return 0

    def _sync_hotkey(self) -> None:
        if self._hotkey_registered and self._hwnd:
            user32.UnregisterHotKey(self._hwnd, _HOTKEY_ID)
            self._hotkey_registered = False
        parsed = parse_hotkey(self._config.hotkey)
        if parsed and self._hwnd:
            mods, vk = parsed
            if user32.RegisterHotKey(self._hwnd, _HOTKEY_ID, mods, vk):
                self._hotkey_registered = True

    def _reload_config(self, force: bool = False) -> None:
        mtime_ns = self._read_mtime_ns()
        if force or mtime_ns != self._config_mtime_ns:
            self._config = load_config(self._config_path)
            self._config_mtime_ns = mtime_ns
            self._sync_hotkey()

    def _build_nid(self, flags: int) -> NOTIFYICONDATAW:
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self._hwnd
        nid.uID = 1
        nid.uFlags = flags | (NIF_GUID if self._use_guid else 0)
        nid.uCallbackMessage = WM_TRAYICON
        nid.hIcon = self._hicon
        nid.szTip = "TrayIconsMenu — Alphabetical Tray Overview"
        if self._use_guid:
            nid.guidItem = (ctypes.c_byte * 16).from_buffer_copy(_TRAY_GUID.bytes_le)
        return nid

    def _add_tray_icon(self) -> bool:
        if self._use_guid:
            stale = self._build_nid(0)
            shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(stale))
        nid = self._build_nid(NIF_MESSAGE | NIF_ICON | NIF_TIP)
        if shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid)):
            return True
        if self._use_guid:
            self._use_guid = False
            nid_fallback = self._build_nid(NIF_MESSAGE | NIF_ICON | NIF_TIP)
            return bool(shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid_fallback)))
        return False

    def _open_popup(self) -> None:
        self._reload_config()
        if self._popup is not None:
            self._popup.show_or_toggle(self._config, exclude_hwnd=self._hwnd)

    def _show_context_menu(self) -> None:
        menu = user32.CreatePopupMenu()
        user32.AppendMenuW(menu, MF_STRING, _CMD_OPEN_MENU, "Open Overview")
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_STRING, _CMD_OPEN_CONFIG, "Open config.json")
        user32.AppendMenuW(menu, MF_STRING, _CMD_RELOAD_CONFIG, "Reload Config")
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_STRING, _CMD_EXIT, "Exit")

        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        user32.SetForegroundWindow(self._hwnd)
        cmd = int(
            user32.TrackPopupMenu(
                menu, TPM_RIGHTBUTTON | TPM_RETURNCMD, pt.x, pt.y, 0, self._hwnd, None
            )
        )
        user32.DestroyMenu(menu)
        if cmd == _CMD_OPEN_MENU:
            self._open_popup()
        elif cmd == _CMD_OPEN_CONFIG:
            ensure_config_file(self._config_path)
            open_in_default_editor(self._config_path)
        elif cmd == _CMD_RELOAD_CONFIG:
            self._reload_config(force=True)
        elif cmd == _CMD_EXIT:
            user32.DestroyWindow(self._hwnd)

    def _wndproc(self, hwnd: int, msg: int, wparam: int, lparam: int) -> int:
        if msg == self._taskbar_created_msg:
            self._add_tray_icon()
            return 0
        if msg == WM_HOTKEY and wparam == _HOTKEY_ID:
            self._open_popup()
            return 0
        if msg == WM_TRAYICON:
            if lparam == WM_LBUTTONUP:
                self._open_popup()
            elif lparam in (WM_RBUTTONUP, WM_CONTEXTMENU):
                self._show_context_menu()
            return 0
        if msg == WM_DESTROY:
            if self._hotkey_registered:
                user32.UnregisterHotKey(hwnd, _HOTKEY_ID)
                self._hotkey_registered = False
            nid = self._build_nid(0)
            shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
            user32.PostQuitMessage(0)
            return 0
        return int(user32.DefWindowProcW(hwnd, msg, wparam, lparam))

    def run(self) -> int:
        """Start the Win32 message loop; returns 0 on normal exit."""
        mutex = kernel32.CreateMutexW(None, True, "Local\\TrayIconsMenu_TrayMutex")
        if kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
            existing = user32.FindWindowW("TrayIconsMenuTrayWindow", None)
            if existing:
                user32.PostMessageW(existing, WM_TRAYICON, 1, WM_LBUTTONUP)
            if mutex:
                kernel32.CloseHandle(mutex)
            return 0

        cls_name = "TrayIconsMenuTrayWindow"
        hinst = kernel32.GetModuleHandleW(None)
        wc = WNDCLASSEXW(
            cbSize=ctypes.sizeof(WNDCLASSEXW),
            lpfnWndProc=self._wndproc_ref,
            hInstance=hinst,
            lpszClassName=cls_name,
        )
        user32.RegisterClassExW(ctypes.byref(wc))
        self._hwnd = int(
            user32.CreateWindowExW(
                0, cls_name, cls_name, 0, 0, 0, 0, 0, None, None, hinst, None
            )
        )
        self._popup = TrayPopupWindow()
        self._add_tray_icon()
        if self._use_guid:
            promote_tray_icon(f"{{{_TRAY_GUID}}}")
        self._sync_hotkey()

        msg = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            if self._popup is not None:
                self._popup.destroy()
            destroy_icon(self._hicon)
            if mutex:
                kernel32.CloseHandle(mutex)
        return 0
