import os
from pathlib import Path
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import chess
import cv2
import numpy as np
from PySide6.QtWidgets import QApplication

from chessvision.art import standard_templates
from chessvision.position import Tracker
from chessvision.vision import Rect, read_tiles, square_to_cell

APP = QApplication.instance() or QApplication([])
FIXTURE = Path(__file__).with_name('fixtures') / 'black_selection.png'


class BlackBoardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = cv2.imread(str(FIXTURE))
        cls.tiles = read_tiles(cls.image, Rect(0, 0, cls.image.shape[0]))
        cls.board = chess.Board()
        for san in 'e4 e5 Qh5 Nc6 Bc4 Qe7 c3 Nf6 Qf3 d6 d4 exd4 cxd4 Bg4'.split():
            cls.board.push_san(san)

    def tile(self, square):
        r, c = square_to_cell(square, True)
        return self.tiles[r * 8 + c]

    def test_marked_squares_have_the_correct_occupancy(self):
        actual = {s for s in chess.SQUARES if self.tile(s).occupied}
        self.assertEqual(actual, set(self.board.piece_map()))

    def test_corner_labels_preserve_the_black_rook(self):
        self.assertLess(self.tile(chess.H8).distance(self.tile(chess.A8)), .20)

    def test_detects_in_progress_board_and_last_mover_with_piece_selected(self):
        state = Tracker(standard_templates()).update(self.tiles)
        self.assertIsNotNone(state)
        self.assertTrue(state.flipped)
        self.assertEqual(state.board.board_fen(), self.board.board_fen())
        self.assertEqual(state.board.turn, self.board.turn)

    def next_black_frame(self):
        # Replay Bc4-b5 using the captured bishop and two same-color interior squares.
        next_frame = self.image.copy()
        cell = next_frame.shape[0] // 8
        def square(sq):
            row, col = square_to_cell(sq, True)
            return next_frame[row*cell:(row+1)*cell, col*cell:(col+1)*cell]

        for sq in (chess.C6, chess.C8, chess.G4):
            row, col = square_to_cell(sq, True)
            ordinary = self.tile(chess.E6 if (row+col)%2 == 0 else chess.B4).background
            tile = square(sq)
            background = self.tile(sq).background
            tile[np.max(abs(tile.astype(float) - background), axis=2) < 12] = ordinary
        src, dest = square(chess.C4), square(chess.B5)
        src[:], dest[:] = dest.copy(), src.copy()
        for tile in (src, dest):
            bg = self.tile(chess.C4).background
            tile[np.max(abs(tile.astype(float)-bg), axis=2) < 12] = self.tile(chess.G4).background

        return next_frame

    def test_start_and_follow_the_next_black_turn(self):
        next_frame = self.next_black_frame()
        expected = self.board.copy()
        expected.push_uci('c4b5')
        tiles = read_tiles(next_frame, Rect(0, 0, next_frame.shape[0]))
        for already_tracking in (False, True):
            tracker = Tracker(standard_templates())
            if already_tracking:
                tracker.update(self.tiles)
            result = tracker.update(tiles)
            self.assertIsNotNone(result)
            self.assertTrue(result.flipped)
            self.assertEqual(result.board.turn, chess.BLACK)
            self.assertEqual(result.board.board_fen(), expected.board_fen())
