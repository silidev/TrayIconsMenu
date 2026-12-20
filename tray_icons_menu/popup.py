"""Searchable, alphabetically sorted Win32 popup window for tray icons."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from typing import Literal

from .config import AppConfig
from .models import TrayIconEntry, sort_and_filter_entries
from .tray_reader import destroy_entries, forward_tray_click, read_tray_icons
from .win32_api import (
    DI_NORMAL,
    DRAWITEMSTRUCT,
    DT_CALCRECT,
    DT_END_ELLIPSIS,
    DT_LEFT,
    DT_SINGLELINE,
    DT_VCENTER,
    EM_SETCUEBANNER,
    EN_CHANGE,
    ES_AUTOHSCROLL,
    GWLP_WNDPROC,
    LB_ADDSTRING,
    LB_GETCOUNT,
    LB_GETCURSEL,
    LB_ITEMFROMPOINT,
    LB_RESETCONTENT,
    LB_SETCURSEL,
    LBS_NOINTEGRALHEIGHT,
    LBS_NOTIFY,
    LBS_OWNERDRAWFIXED,
    MK_CONTROL,
    MONITOR_DEFAULTTONEAREST,
    MONITORINFO,
    ODS_SELECTED,
    SM_CXVSCROLL,
    SW_HIDE,
    SW_SHOW,
    TRANSPARENT,
    VK_APPS,
    VK_DOWN,
    VK_ESCAPE,
    VK_RETURN,
    VK_UP,
    WA_INACTIVE,
    WM_ACTIVATE,
    WM_COMMAND,
    WM_CTLCOLOREDIT,
    WM_CTLCOLORLISTBOX,
    WM_DRAWITEM,
    WM_KEYDOWN,
    WM_LBUTTONUP,
    WM_MBUTTONUP,
    WM_MEASUREITEM,
    WM_RBUTTONUP,
    WM_SETFONT,
    WNDCLASSEXW,
    WNDPROC,
    WS_BORDER,
    WS_CHILD,
    WS_EX_TOOLWINDOW,
    WS_EX_TOPMOST,
    WS_POPUP,
    WS_VISIBLE,
    WS_VSCROLL,
    gdi32,
    is_dark_theme,
    kernel32,
    user32,
)

_IDC_SEARCH = 101
_IDC_LIST = 102
_ROW_HEIGHT = 28
_SEARCH_HEIGHT = 28
_PAD = 6


class _MEASUREITEMSTRUCT(ctypes.Structure):
    _fields_ = [
        ("CtlType", wintypes.UINT),
        ("CtlID", wintypes.UINT),
        ("itemID", wintypes.UINT),
        ("itemWidth", wintypes.UINT),
        ("itemHeight", wintypes.UINT),
        ("itemData", ctypes.c_size_t),
    ]


class TrayPopupWindow:
    """Owner-drawn Win32 popup listing all active tray icons with live search."""

    def __init__(self) -> None:
        self._hwnd: int = 0
        self._edit_hwnd: int = 0
        self._list_hwnd: int = 0
        self._font: int = 0
        self._bg_brush: int = 0
        self._edit_brush: int = 0
        self._dark: bool = False
        self._config = AppConfig()
        self._all_entries: list[TrayIconEntry] = []
        self._filtered: list[TrayIconEntry] = []
        self._visible = False
        self._suppress_deactivate = False

        self._wndproc_ref = WNDPROC(self._wndproc)
        self._edit_proc_ref = WNDPROC(self._edit_wndproc)
        self._list_proc_ref = WNDPROC(self._list_wndproc)
        self._orig_edit_proc: int = 0
        self._orig_list_proc: int = 0
        self._create_window()

    def _create_window(self) -> None:
        hinst = kernel32.GetModuleHandleW(None)
        cls = "TrayIconsMenuPopup"
        wc = WNDCLASSEXW(
            cbSize=ctypes.sizeof(WNDCLASSEXW),
            lpfnWndProc=self._wndproc_ref,
            hInstance=hinst,
            lpszClassName=cls,
        )
        user32.RegisterClassExW(ctypes.byref(wc))
        self._hwnd = int(
            user32.CreateWindowExW(
                WS_EX_TOPMOST | WS_EX_TOOLWINDOW,
                cls,
                "TrayIconsMenuPopup",
                WS_POPUP | WS_BORDER,
                0, 0, 340, 300,
                None, None, hinst, None,
            )
        )
        self._font = int(
            gdi32.CreateFontW(-13, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")
        )
        self._edit_hwnd = int(
            user32.CreateWindowExW(
                0, "EDIT", "",
                WS_CHILD | WS_VISIBLE | WS_BORDER | ES_AUTOHSCROLL,
                _PAD, _PAD, 320, _SEARCH_HEIGHT,
                self._hwnd, _IDC_SEARCH, hinst, None,
            )
        )
        self._list_hwnd = int(
            user32.CreateWindowExW(
                0, "LISTBOX", "",
                WS_CHILD | WS_VISIBLE | LBS_OWNERDRAWFIXED | LBS_NOTIFY | WS_VSCROLL | LBS_NOINTEGRALHEIGHT,
                _PAD, _PAD + _SEARCH_HEIGHT + _PAD, 320, 240,
                self._hwnd, _IDC_LIST, hinst, None,
            )
        )
        user32.SendMessageW(self._edit_hwnd, WM_SETFONT, self._font, 1)
        user32.SendMessageW(self._list_hwnd, WM_SETFONT, self._font, 1)
        cue = ctypes.create_unicode_buffer("Search...")
        user32.SendMessageW(self._edit_hwnd, EM_SETCUEBANNER, 1, ctypes.addressof(cue))

        self._orig_edit_proc = int(
            user32.SetWindowLongPtrW(
                self._edit_hwnd, GWLP_WNDPROC, ctypes.cast(self._edit_proc_ref, ctypes.c_void_p)
            )
        )
        self._orig_list_proc = int(
            user32.SetWindowLongPtrW(
                self._list_hwnd, GWLP_WNDPROC, ctypes.cast(self._list_proc_ref, ctypes.c_void_p)
            )
        )

    def _refresh_theme(self) -> None:
        self._dark = is_dark_theme()
        for brush in (self._bg_brush, self._edit_brush):
            if brush:
                gdi32.DeleteObject(brush)
        bg = 0x00242424 if self._dark else 0x00FFFFFF
        edit_bg = 0x00323232 if self._dark else 0x00F5F5F5
        self._bg_brush = int(gdi32.CreateSolidBrush(bg))
        self._edit_brush = int(gdi32.CreateSolidBrush(edit_bg))

    def _apply_filter(self) -> None:
        buf = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(self._edit_hwnd, buf, 256)
        self._filtered = sort_and_filter_entries(self._all_entries, buf.value)
        user32.SendMessageW(self._list_hwnd, LB_RESETCONTENT, 0, 0)
        for idx, entry in enumerate(self._filtered):
            user32.SendMessageW(self._list_hwnd, LB_ADDSTRING, 0, idx)
        if self._filtered:
            user32.SendMessageW(self._list_hwnd, LB_SETCURSEL, 0, 0)

    def _move_selection(self, delta: int) -> None:
        count = int(user32.SendMessageW(self._list_hwnd, LB_GETCOUNT, 0, 0))
        if count <= 0:
            return
        cur = int(user32.SendMessageW(self._list_hwnd, LB_GETCURSEL, 0, 0))
        nxt = max(0, min(count - 1, (0 if cur < 0 else cur + delta)))
        user32.SendMessageW(self._list_hwnd, LB_SETCURSEL, nxt, 0)

    def _activate_index(
        self, idx: int, action: Literal["left", "double", "right"]
    ) -> None:
        if idx < 0 or idx >= len(self._filtered):
            return
        entry = self._filtered[idx]
        self.hide()
        forward_tray_click(entry, action)

    def _activate_selected(self, action: Literal["left", "double", "right"]) -> None:
        cur = int(user32.SendMessageW(self._list_hwnd, LB_GETCURSEL, 0, 0))
        self._activate_index(cur, action)

    def _proc_tag(self, entry: TrayIconEntry) -> str:
        if not self._config.show_process_name or not entry.process_name:
            return ""
        short = (
            entry.process_name[:-4]
            if entry.process_name.lower().endswith(".exe")
            else entry.process_name
        )
        return "" if short.casefold() in entry.display_name.casefold() else short

    def _measure_required_width(self, hdc: int) -> int:
        max_w = 0
        old_font = gdi32.SelectObject(hdc, self._font)
        try:
            for entry in self._all_entries:
                rc = wintypes.RECT(0, 0, 0, 0)
                user32.DrawTextW(
                    hdc, entry.display_name, -1, ctypes.byref(rc), DT_CALCRECT | DT_SINGLELINE
                )
                row_w = 28 + (rc.right - rc.left) + 12
                tag = self._proc_tag(entry)
                if tag:
                    tag_rc = wintypes.RECT(0, 0, 0, 0)
                    user32.DrawTextW(
                        hdc, tag, -1, ctypes.byref(tag_rc), DT_CALCRECT | DT_SINGLELINE
                    )
                    row_w += 16 + min(140, tag_rc.right - tag_rc.left)
                if row_w > max_w:
                    max_w = row_w
        finally:
            gdi32.SelectObject(hdc, old_font)
        return max_w

    def _layout_and_position(self) -> None:
        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        hmon = user32.MonitorFromPoint(pt, MONITOR_DEFAULTTONEAREST)
        mi = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
        user32.GetMonitorInfoW(hmon, ctypes.byref(mi))
        rc = mi.rcWork

        max_win_w = max(240, rc.right - rc.left - 8)
        max_win_h = max(120, rc.bottom - rc.top - 8)
        chrome_h = _PAD + _SEARCH_HEIGHT + _PAD + _PAD + 6

        total_rows = max(1, len(self._all_entries))
        if self._config.max_visible_items > 0:
            cap_rows = min(total_rows, self._config.max_visible_items)
        else:
            cap_rows = total_rows

        desired_list_h = cap_rows * _ROW_HEIGHT + 4
        max_list_h = max(_ROW_HEIGHT + 4, max_win_h - chrome_h)
        needs_vscroll = (total_rows * _ROW_HEIGHT + 4) > max_list_h or desired_list_h > max_list_h
        list_h = min(desired_list_h, max_list_h)

        hdc = user32.GetDC(self._hwnd)
        try:
            content_w = self._measure_required_width(hdc)
        finally:
            user32.ReleaseDC(self._hwnd, hdc)
        vscroll_w = int(user32.GetSystemMetrics(SM_CXVSCROLL)) if needs_vscroll else 0
        width = max(self._config.popup_width, content_w + vscroll_w + 2 * _PAD + 4)
        width = min(width, max_win_w)
        height = min(chrome_h + list_h, max_win_h)
        inner_w = width - 2 * _PAD

        user32.MoveWindow(self._edit_hwnd, _PAD, _PAD, inner_w, _SEARCH_HEIGHT, True)
        user32.MoveWindow(
            self._list_hwnd, _PAD, _PAD + _SEARCH_HEIGHT + _PAD, inner_w, list_h, True
        )

        x = max(rc.left + 4, min(pt.x - width // 2, rc.right - width - 4))
        y = max(rc.top + 4, min(pt.y - height - 8, rc.bottom - height - 4))
        user32.MoveWindow(self._hwnd, x, y, width, height, True)

    def show_or_toggle(self, config: AppConfig, exclude_hwnd: int) -> None:
        """Toggle popup visibility; when opening, refresh tray entries and focus search."""
        if self._visible:
            self.hide()
            return
        self._config = config
        self._refresh_theme()
        destroy_entries(self._all_entries)
        self._all_entries = read_tray_icons(exclude_hwnd=exclude_hwnd)

        self._suppress_deactivate = True
        try:
            user32.SetWindowTextW(self._edit_hwnd, "")
            self._apply_filter()
            self._layout_and_position()
            self._visible = True
            user32.ShowWindow(self._hwnd, SW_SHOW)
            user32.SetForegroundWindow(self._hwnd)
            user32.SetFocus(self._edit_hwnd)
        finally:
            self._suppress_deactivate = False

    def hide(self) -> None:
        """Hide the popup and release icon handles."""
        if not self._visible:
            return
        self._visible = False
        user32.ShowWindow(self._hwnd, SW_HIDE)
        destroy_entries(self._all_entries)
        self._all_entries = []
        self._filtered = []

    def destroy(self) -> None:
        """Destroy popup window and GDI resources."""
        self.hide()
        for brush in (self._bg_brush, self._edit_brush, self._font):
            if brush:
                gdi32.DeleteObject(brush)
        if self._hwnd:
            user32.DestroyWindow(self._hwnd)
            self._hwnd = 0

    def _draw_item(self, lparam: int) -> None:
        dis = DRAWITEMSTRUCT.from_address(lparam)
        if dis.itemID >= len(self._filtered):
            return
        entry = self._filtered[dis.itemID]
        selected = bool(dis.itemState & ODS_SELECTED)

        if selected:
            bg = 0x00784510 if self._dark else 0x00E8D4C0
            fg = 0x00FFFFFF if self._dark else 0x00101010
            sub_fg = 0x00D8D8D8 if self._dark else 0x00505050
        else:
            bg = 0x00242424 if self._dark else 0x00FFFFFF
            fg = 0x00F0F0F0 if self._dark else 0x00181818
            sub_fg = 0x00999999 if self._dark else 0x00707070

        brush = gdi32.CreateSolidBrush(bg)
        user32.FillRect(dis.hDC, ctypes.byref(dis.rcItem), brush)
        gdi32.DeleteObject(brush)

        rc = dis.rcItem
        if entry.hicon:
            user32.DrawIconEx(
                dis.hDC, rc.left + 6, rc.top + (_ROW_HEIGHT - 16) // 2,
                entry.hicon, 16, 16, 0, None, DI_NORMAL,
            )

        gdi32.SetBkMode(dis.hDC, TRANSPARENT)
        old_font = gdi32.SelectObject(dis.hDC, self._font)

        proc_tag = self._proc_tag(entry)
        right_pad = 148 if proc_tag else 8
        text_rc = wintypes.RECT(rc.left + 28, rc.top, rc.right - right_pad, rc.bottom)
        gdi32.SetTextColor(dis.hDC, fg)
        user32.DrawTextW(
            dis.hDC, entry.display_name, -1, ctypes.byref(text_rc),
            DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS,
        )

        if proc_tag:
            tag_rc = wintypes.RECT(rc.right - 140, rc.top, rc.right - 8, rc.bottom)
            gdi32.SetTextColor(dis.hDC, sub_fg)
            user32.DrawTextW(
                dis.hDC, proc_tag, -1, ctypes.byref(tag_rc),
                DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS,
            )
        gdi32.SelectObject(dis.hDC, old_font)

    def _edit_wndproc(self, hwnd: int, msg: int, wparam: int, lparam: int) -> int:
        if msg == WM_KEYDOWN:
            if wparam == VK_ESCAPE:
                self.hide()
                return 0
            if wparam == VK_DOWN:
                self._move_selection(1)
                return 0
            if wparam == VK_UP:
                self._move_selection(-1)
                return 0
            if wparam == VK_RETURN:
                ctrl = bool(user32.GetKeyState(0x11) & 0x8000)
                self._activate_selected("double" if ctrl else "left")
                return 0
            if wparam == VK_APPS:
                self._activate_selected("right")
                return 0
        return int(user32.CallWindowProcW(self._orig_edit_proc, hwnd, msg, wparam, lparam))

    def _list_wndproc(self, hwnd: int, msg: int, wparam: int, lparam: int) -> int:
        if msg in (WM_LBUTTONUP, WM_MBUTTONUP, WM_RBUTTONUP):
            res = int(user32.SendMessageW(hwnd, LB_ITEMFROMPOINT, 0, lparam))
            idx = res & 0xFFFF
            outside = (res >> 16) & 0xFFFF
            if not outside and idx < len(self._filtered):
                user32.SendMessageW(hwnd, LB_SETCURSEL, idx, 0)
                if msg == WM_RBUTTONUP:
                    self._activate_index(idx, "right")
                elif msg == WM_MBUTTONUP or (wparam & MK_CONTROL):
                    self._activate_index(idx, "double")
                else:
                    self._activate_index(idx, "left")
                return 0
        if msg == WM_KEYDOWN:
            if wparam == VK_ESCAPE:
                self.hide()
                return 0
            if wparam == VK_RETURN:
                self._activate_selected("left")
                return 0
            if wparam == VK_APPS:
                self._activate_selected("right")
                return 0
        return int(user32.CallWindowProcW(self._orig_list_proc, hwnd, msg, wparam, lparam))

    def _wndproc(self, hwnd: int, msg: int, wparam: int, lparam: int) -> int:
        if msg == WM_ACTIVATE and (wparam & 0xFFFF) == WA_INACTIVE and not self._suppress_deactivate:
            self.hide()
            return 0
        if msg == WM_COMMAND and ((wparam >> 16) & 0xFFFF) == EN_CHANGE and (wparam & 0xFFFF) == _IDC_SEARCH:
            self._apply_filter()
            return 0
        if msg == WM_MEASUREITEM:
            mis = _MEASUREITEMSTRUCT.from_address(lparam)
            mis.itemHeight = _ROW_HEIGHT
            return 1
        if msg == WM_DRAWITEM:
            self._draw_item(lparam)
            return 1
        if msg == WM_CTLCOLOREDIT:
            gdi32.SetTextColor(wparam, 0x00F0F0F0 if self._dark else 0x00181818)
            gdi32.SetBkColor(wparam, 0x00323232 if self._dark else 0x00F5F5F5)
            return self._edit_brush
        if msg == WM_CTLCOLORLISTBOX:
            return self._bg_brush
        return int(user32.DefWindowProcW(hwnd, msg, wparam, lparam))
