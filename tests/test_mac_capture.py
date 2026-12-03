import ctypes
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from PySide6.QtCore import QRect

from chessvision import mac_capture
from chessvision.capture import screen_key


class CaptureTests(unittest.TestCase):
    def test_stopping_discards_an_in_flight_capture(self):
        requests = []
        receiver = SimpleNamespace(cv_capture=lambda *args: requests.append(args))
        mac_capture.reset()
        self.addCleanup(mac_capture.reset)
        with patch.object(mac_capture, '_native', return_value=receiver):
            self.assertIs(mac_capture.pixels(10, 10, 0), mac_capture.PENDING)
            mac_capture.reset()
            self.assertIs(mac_capture.pixels(20, 20, 0), mac_capture.PENDING)
            _, _, _, first, callback = requests[0]
            _, _, _, second, _ = requests[1]
            bgra = (ctypes.c_ubyte * 4)(13, 22, 90, 255)
            callback(first, ctypes.addressof(bgra), 1, 1, None)
            self.assertIs(mac_capture.pixels(20, 20, 0), mac_capture.PENDING)
            callback(second, ctypes.addressof(bgra), 1, 1, None)
            self.assertEqual(mac_capture.pixels(20, 20, 0).tolist(), [[[13, 22, 90]]])

    @unittest.skipUnless(sys.platform == 'darwin', 'macOS monitor labels')
    def test_display_keys_distinguish_identical_monitors(self):
        one = SimpleNamespace(name=lambda: 'Display', geometry=lambda: QRect(0, 0, 1920, 1080))
        two = SimpleNamespace(name=lambda: 'Display', geometry=lambda: QRect(-1920, 0, 1920, 1080))
        self.assertNotEqual(screen_key(one), screen_key(two))
