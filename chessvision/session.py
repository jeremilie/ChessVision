"""Debounce board observations and hand confirmed positions to the controller."""
from dataclasses import dataclass

import numpy as np

from .position import Position, Tracker
from .vision import Rect, find_board, read_tiles


@dataclass(frozen=True)
class Scan:
    screen: str
    geometry: object | None
    position: Position | None
    message: str
    found: bool


class BoardSession:
    def __init__(self, templates, orientation, turn, fen, pinned, learned=None):
        self.tracker = Tracker(templates, orientation, turn, fen)
        self.tracker.learned = learned
        self.pinned = pinned
        self.rect = None
        self.screen = None
        self.shape = None
        self.last = None
        self.stable_position = None
        self.confirmed_pixels = None

    def scan(self, frame):
        image = frame.pixels
        previous = self.rect if frame.screen == self.screen and image.shape == self.shape else None
        if previous and self.stable_position is not None and self.confirmed_pixels is not None:
            x, y, size = previous.values
            if np.array_equal(image[y:y + size, x:x + size], self.confirmed_pixels):
                return Scan(frame.screen, frame.logical_rect(previous), self.stable_position, '', True)
        self.confirmed_pixels = None
        if self.pinned:
            screen, ratios = self.pinned
            height, width = image.shape[:2]
            rect = Rect(round(ratios[0] * width), round(ratios[1] * height),
                        round(ratios[2] * width)) if frame.screen == screen else None
        else:
            rect = find_board(image, previous)
        if rect is None or not rect.fits(image):
            self.last = None
            self.rect = None
            self.stable_position = None
            return Scan(frame.screen, None, None, 'Searching for a visible chessboard.', False)

        tiles = read_tiles(image, rect)
        # Keep the confirmed chess state even if the app window moved to another display.
        if self.last is None or any(a.distance(b) > .22 for a, b in zip(self.last, tiles)):
            self.last = tiles
            self.stable_position = None
        else:
            self.stable_position = self.tracker.update(tiles)
            if self.stable_position is not None:
                x, y, size = rect.values
                self.confirmed_pixels = image[y:y + size, x:x + size].copy()
        self.rect, self.screen, self.shape = rect, frame.screen, image.shape
        message = self.tracker.message
        if self.stable_position is None and self.last is tiles:
            message = 'Checking the board position.'
        return Scan(frame.screen, frame.logical_rect(rect), self.stable_position, message, True)
