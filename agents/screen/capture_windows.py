"""Active window, screenshot and global shortcut on Windows (ctypes only)."""

from __future__ import annotations

import os
import sys
import threading

from images import bgra_to_rgb
from window import Window

import ctypes
from ctypes import wintypes

user32, gdi32, kernel32 = ctypes.windll.user32, ctypes.windll.gdi32, ctypes.windll.kernel32
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)   # real coordinates with display scaling
except Exception:
    user32.SetProcessDPIAware()

class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biAndPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                ("biClrImportant", wintypes.DWORD)]

def active_window() -> Window:
    # Locked desktop (Win+L or UAC): there is no input desktop to look at.
    desktop = user32.OpenInputDesktop(0, False, 0x0100)
    if not desktop:
        return Window(locked=True)
    user32.CloseDesktop(desktop)
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return Window(locked=True)
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    process = ""
    h = kernel32.OpenProcess(0x1000, False, pid.value)      # PROCESS_QUERY_LIMITED_INFORMATION
    if h:
        path = ctypes.create_unicode_buffer(520)
        size = wintypes.DWORD(520)
        if kernel32.QueryFullProcessImageNameW(h, 0, path, ctypes.byref(size)):
            process = os.path.basename(path.value)
        kernel32.CloseHandle(h)
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return Window(buf.value, process, (r.left, r.top, r.right, r.bottom))

def grab(v: Window) -> tuple[int, int, bytes] | None:
    x0, y0 = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)        # virtual screen (all monitors)
    x1, y1 = x0 + user32.GetSystemMetrics(78), y0 + user32.GetSystemMetrics(79)
    l, t, r, b = v.rect
    l, t, r, b = max(l, x0), max(t, y0), min(r, x1), min(b, y1)
    w, h = r - l, b - t
    if w < 50 or h < 50:
        return None
    dc = user32.GetDC(0)
    mem = gdi32.CreateCompatibleDC(dc)
    bmp = gdi32.CreateCompatibleBitmap(dc, w, h)
    old = gdi32.SelectObject(mem, bmp)
    try:
        gdi32.BitBlt(mem, 0, 0, w, h, dc, l, t, 0x00CC0020)               # SRCCOPY
        header = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        buf = ctypes.create_string_buffer(w * h * 4)
        gdi32.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(header), 0)
        return w, h, bgra_to_rgb(buf.raw)
    finally:
        gdi32.SelectObject(mem, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mem)
        user32.ReleaseDC(0, dc)

def listen_to_shortcut(on_press) -> None:
    """Global Ctrl+Alt+P (RegisterHotKey is tied to the thread that registers it)."""
    def loop():
        if not user32.RegisterHotKey(None, 1, 0x0002 | 0x0001 | 0x4000, ord("P")):   # CTRL|ALT|NOREPEAT
            print("warning: another program uses Ctrl+Alt+P; click the indicator instead", file=sys.stderr)
            return
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
            if msg.message == 0x0312:      # WM_HOTKEY
                on_press()
    threading.Thread(target=loop, daemon=True).start()
