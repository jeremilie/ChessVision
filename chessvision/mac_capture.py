"""Asynchronous macOS desktop capture via the bundled ScreenCaptureKit bridge."""
import ctypes as c
import logging
from functools import lru_cache
from pathlib import Path
from threading import Lock
from time import monotonic

import cv2
import numpy as np

LOG = logging.getLogger(__name__)
PENDING = object()
CALLBACK = c.CFUNCTYPE(None, c.c_uint64, c.c_void_p, c.c_size_t, c.c_size_t, c.c_char_p)
_lock = Lock()
_token = 0
_request = None
_result = PENDING
_error = None


@lru_cache(maxsize=1)
def _native():
    directory = Path(__file__).resolve().parents[1]
    library = c.CDLL(str(directory / 'native' / 'libChessVisionCapture.dylib'))
    for name in ('cv_screen_access', 'cv_request_screen_access', 'cv_mouse_down'):
        function = getattr(library, name)
        function.restype = c.c_bool
        function.argtypes = ()
    library.cv_window_number.restype = c.c_uint32
    library.cv_window_number.argtypes = (c.c_void_p,)
    library.cv_present_overlay.restype = None
    library.cv_present_overlay.argtypes = (c.c_void_p,)
    library.cv_capture.restype = None
    library.cv_capture.argtypes = (c.c_double, c.c_double, c.c_uint32, c.c_uint64, CALLBACK)
    return library


def has_access():
    return _native().cv_screen_access()


def request_access():
    return _native().cv_request_screen_access()


def pointer_down():
    return _native().cv_mouse_down()


def window_number(widget):
    return _native().cv_window_number(int(widget.winId()))


def present_overlay(widget):
    _native().cv_present_overlay(int(widget.winId()))


@CALLBACK
def _received(token, address, width, height, message):
    global _result, _error
    with _lock:
        if token != _token or _request is None:
            return
        if not address:
            error = message.decode(errors='replace') if message else 'Screen capture failed'
            if error != _error:
                LOG.warning('ScreenCaptureKit: %s', error)
                _error = error
            _result = None
            return
        raw = (c.c_ubyte * (width * height * 4)).from_address(address)
        _result = cv2.cvtColor(np.ctypeslib.as_array(raw).reshape(height, width, 4), cv2.COLOR_BGRA2BGR)
        _error = None


def reset():
    global _token, _request, _result
    with _lock:
        _token += 1
        _request = None
        _result = PENDING


def pixels(x, y, demo_window):
    """Return an image, a failure or PENDING while the Apple callback is in flight."""
    global _token, _request, _result
    key = (x, y, demo_window)
    with _lock:
        if _request and _request[0] == key:
            if _result is not PENDING:
                result = _result
                _request, _result = None, PENDING
                return result
            if monotonic() - _request[1] < 2.5:
                return PENDING
            _token += 1
            _request = None
            return None
        _token += 1
        request_token = _token
        _request = (key, monotonic())
        _result = PENDING
    _native().cv_capture(x, y, demo_window, request_token, _received)
    return PENDING
