"""Windows GDI monitor capture, without CAPTUREBLT for layered windows."""
import ctypes as c
from ctypes import wintypes as w

import cv2
import numpy as np


class MonitorInfo(c.Structure):
    _fields_ = [('size', w.DWORD), ('bounds', w.RECT), ('work', w.RECT), ('flags', w.DWORD)]


class BitmapHeader(c.Structure):
    _fields_ = [('size', w.DWORD), ('width', w.LONG), ('height', w.LONG),
                ('planes', w.WORD), ('bits', w.WORD), ('compression', w.DWORD),
                ('image_size', w.DWORD), ('x_resolution', w.LONG), ('y_resolution', w.LONG),
                ('colors_used', w.DWORD), ('important_colors', w.DWORD)]


def _api(dll, name, result, *arguments):
    function = getattr(dll, name)
    function.argtypes = arguments
    function.restype = result
    return function


user32 = c.WinDLL('user32')
gdi32 = c.WinDLL('gdi32')
monitor_from_point = _api(user32, 'MonitorFromPoint', w.HANDLE, w.POINT, w.DWORD)
get_monitor = _api(user32, 'GetMonitorInfoW', w.BOOL, w.HANDLE, c.POINTER(MonitorInfo))
get_dc = _api(user32, 'GetDC', w.HDC, w.HWND)
release_dc = _api(user32, 'ReleaseDC', c.c_int, w.HWND, w.HDC)
get_key_state = _api(user32, 'GetAsyncKeyState', c.c_short, c.c_int)
create_dc = _api(gdi32, 'CreateCompatibleDC', w.HDC, w.HDC)
delete_dc = _api(gdi32, 'DeleteDC', w.BOOL, w.HDC)
create_bitmap = _api(gdi32, 'CreateDIBSection', w.HBITMAP, w.HDC, c.POINTER(BitmapHeader),
                     w.UINT, c.POINTER(c.c_void_p), w.HANDLE, w.DWORD)
select_object = _api(gdi32, 'SelectObject', w.HANDLE, w.HDC, w.HANDLE)
delete_object = _api(gdi32, 'DeleteObject', w.BOOL, w.HANDLE)
bit_blt = _api(gdi32, 'BitBlt', w.BOOL, w.HDC, c.c_int, c.c_int, c.c_int, c.c_int,
               w.HDC, c.c_int, c.c_int, w.DWORD)
flush = _api(gdi32, 'GdiFlush', w.BOOL)


def left_button_down():
    return bool(get_key_state(0x01) & 0x8000)


def desktop_pixels(x, y):
    monitor = monitor_from_point(w.POINT(x + 2, y + 2), 2)
    info = MonitorInfo()
    info.size = c.sizeof(info)
    if not get_monitor(monitor, c.byref(info)):
        return None
    bounds = info.bounds
    width, height = bounds.right - bounds.left, bounds.bottom - bounds.top
    if width <= 0 or height <= 0:
        return None

    source = get_dc(None)
    if not source:
        return None
    target = bitmap = original = None
    try:
        target = create_dc(source)
        if not target:
            return None
        pixels = c.c_void_p()
        header = BitmapHeader(c.sizeof(BitmapHeader), width, -height, 1, 32)
        bitmap = create_bitmap(source, c.byref(header), 0, c.byref(pixels), None, 0)
        if not bitmap or not pixels.value:
            return None
        original = select_object(target, bitmap)
        if not original or original == c.c_void_p(-1).value:
            original = None
            return None
        # SRCCOPY alone copies the board beneath the layered arrow window.
        if not bit_blt(target, 0, 0, width, height, source, bounds.left, bounds.top, 0x00CC0020):
            return None
        flush()
        buffer = (c.c_ubyte * (width * height * 4)).from_address(pixels.value)
        return cv2.cvtColor(np.ctypeslib.as_array(buffer).reshape(height, width, 4), cv2.COLOR_BGRA2BGR)
    finally:
        if original:
            select_object(target, original)
        if bitmap:
            delete_object(bitmap)
        if target:
            delete_dc(target)
        release_dc(None, source)
