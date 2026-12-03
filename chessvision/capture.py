"""Capture visible desktop pixels and translate them to Qt screen coordinates."""
import sys
from dataclasses import dataclass

import cv2
import numpy as np
from PySide6.QtCore import QRect
from PySide6.QtGui import QGuiApplication, QImage

CAPTURE_PENDING = object()


@dataclass(frozen=True)
class Frame:
    screen: str
    geometry: QRect
    pixels: np.ndarray

    def logical_rect(self, rect):
        height, width = self.pixels.shape[:2]
        sx, sy = self.geometry.width() / width, self.geometry.height() / height
        left, top = round(rect.x * sx), round(rect.y * sy)
        right, bottom = round((rect.x + rect.size) * sx), round((rect.y + rect.size) * sy)
        return QRect(self.geometry.x() + left, self.geometry.y() + top, right - left, bottom - top)


def screen_key(screen):
    if sys.platform == 'darwin':
        rect = screen.geometry()
        return f'{screen.name()}@{rect.x()},{rect.y()},{rect.width()}x{rect.height()}'
    return screen.name()


def capture(screen, demo=None):
    geometry = screen.geometry()
    if sys.platform == 'win32':
        from .win_capture import desktop_pixels
        pixels = desktop_pixels(geometry.x(), geometry.y())
    elif sys.platform == 'darwin' and QGuiApplication.platformName() == 'cocoa':
        from . import mac_capture
        demo_number = mac_capture.window_number(demo) if demo is not None and demo.isVisible() else 0
        center = geometry.center()
        pixels = mac_capture.pixels(center.x(), center.y(), demo_number)
        if pixels is mac_capture.PENDING:
            return CAPTURE_PENDING
    else:
        pixmap = screen.grabWindow(0)
        if pixmap.isNull():
            return None
        image = pixmap.toImage().convertToFormat(QImage.Format.Format_RGB888)
        rows = np.frombuffer(image.bits(), np.uint8).reshape(image.height(), image.bytesPerLine())
        rgb = rows[:, :image.width() * 3].reshape(image.height(), image.width(), 3)
        pixels = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    return Frame(screen_key(screen), geometry, pixels) if pixels is not None else None


def pointer_down():
    if sys.platform == 'win32':
        from .win_capture import left_button_down
        return left_button_down()
    if sys.platform == 'darwin' and QGuiApplication.platformName() == 'cocoa':
        from .mac_capture import pointer_down as mouse_down
        return mouse_down()
    return False


def reset_capture():
    if sys.platform == 'darwin':
        from .mac_capture import reset
        reset()


def ensure_screen_access():
    if sys.platform == 'darwin' and QGuiApplication.platformName() == 'cocoa':
        from .mac_capture import has_access, request_access
        return has_access() or request_access()
    return True
