import os
import time
import unittest
from dataclasses import replace
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import chess
import chess.svg
import cv2
import numpy as np
from PySide6.QtCore import QByteArray, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

from chessvision.app import ChessVision
from chessvision.art import standard_templates
from chessvision.capture import Frame
from chessvision.engine import Engine
from chessvision.position import Tracker
from chessvision.vision import Rect, find_board, read_tiles, square_to_cell

APP = QApplication.instance() or QApplication([])


def frame(board, rect=Rect(173, 97, 464), flipped=False, theme=0, highlights=()):
    width = max(950, rect.x + rect.size + 30)
    height = max(700, rect.y + rect.size + 30)
    image = QImage(width, height, QImage.Format.Format_RGB888)
    image.fill(QColor('#262b32'))
    painter = QPainter(image)
    painter.fillRect(0, 0, width, 54, QColor('#393d48'))
    painter.fillRect(10, 85, 88, 340, QColor('#202128'))
    colors = (('#f0d9b5', '#b58863'), ('#f0f1cc', '#668957'), ('#c6d8e1', '#527587'))[theme]
    size = rect.size / 8
    for square in chess.SQUARES:
        r, c = square_to_cell(square, flipped)
        bounds = QRectF(rect.x + c * size, rect.y + r * size, size, size)
        painter.fillRect(bounds, QColor('#a6a336' if square in highlights else colors[(r + c) % 2]))
        piece = board.piece_at(square)
        if piece:
            svg = chess.svg.piece(piece)
            if theme == 2:
                svg = svg.replace('#ffffff', '#ffefab').replace('#000000', '#2a3144')
            QSvgRenderer(QByteArray(svg.encode())).render(painter, bounds)
    painter.end()
    pixels = np.frombuffer(image.bits(), np.uint8).reshape(height, image.bytesPerLine())
    return cv2.cvtColor(pixels[:, :width * 3].reshape(height, width, 3), cv2.COLOR_RGB2BGR)


class VisionTests(unittest.TestCase):
    def test_localizes_board_moved_resized_and_flipped(self):
        for rect, flipped, theme in [(Rect(173, 97, 464), False, 0),
                                     (Rect(320, 182, 295), True, 1),
                                     (Rect(188, 58, 596), False, 2)]:
            with self.subTest(rect=rect):
                image = frame(chess.Board(), rect, flipped, theme, (chess.D2, chess.D4))
                found = find_board(image)
                self.assertIsNotNone(found)
                self.assertLessEqual(max(abs(a-b) for a, b in zip(found.values, rect.values)), 5)
        self.assertIsNone(find_board(np.zeros((400, 800, 3), dtype=np.uint8)))

    def test_tracks_opening_with_highlights_and_rotation(self):
        location = Rect(173, 97, 464)
        tracker = Tracker()
        board = chess.Board()
        for uci in (None, 'e2e4', 'e7e5', 'g1f3', 'b8c6', 'f1b5'):
            move = chess.Move.from_uci(uci) if uci else None
            if move:
                board.push(move)
            squares = (move.from_square, move.to_square) if move else ()
            observed = read_tiles(frame(board, location, True, 2, squares), location)
            state = tracker.update(observed)
            self.assertIsNotNone(state)
            self.assertTrue(state.flipped)
            self.assertEqual(state.board.fen(), board.fen())

    def test_explicit_midgame_fen_preserves_special_moves(self):
        location = Rect(173, 97, 464)
        for fen, move in [('r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1', 'e1g1'),
                          ('4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 2', 'e5d6'),
                          ('7k/P7/8/8/8/8/8/7K w - - 0 1', 'a7a8n')]:
            with self.subTest(move=move):
                board = chess.Board(fen)
                tracker = Tracker(default_templates=standard_templates(), fen=fen, orientation=False)
                state = tracker.update(read_tiles(frame(board, location), location))
                self.assertEqual(state.board.fen(), board.fen())
                board.push_uci(move)
                state = tracker.update(read_tiles(frame(board, location), location))
                self.assertIsNotNone(state)
                self.assertEqual(state.board.fen(), board.fen())

    def test_recognizes_known_midgame_with_side_to_move(self):
        location = Rect(173, 97, 464)
        board = chess.Board()
        for move in ('e2e4', 'c7c5', 'g1f3', 'd7d6', 'd2d4'):
            board.push_uci(move)
        tracker = Tracker(default_templates=standard_templates(), orientation=True, turn=chess.BLACK)
        state = tracker.update(read_tiles(frame(board, location, True, 1), location))
        self.assertIsNotNone(state)
        self.assertEqual(state.board.board_fen(), board.board_fen())
        self.assertEqual(state.board.turn, chess.BLACK)
        self.assertEqual(state.board.castling_rights, 0)

    def test_rejects_wrong_fen_and_ambiguous_side(self):
        location = Rect(173, 97, 464)
        board = chess.Board()
        board.push_uci('d2d4')
        observed = read_tiles(frame(board, location), location)
        self.assertIsNone(Tracker(fen=chess.STARTING_FEN, orientation=False).update(observed))
        board.push_uci('c7c5')
        self.assertIsNone(Tracker().update(read_tiles(frame(board, location), location)))

    def test_start_after_white_moves_with_black_at_bottom(self):
        location = Rect(173, 97, 464)
        for move in chess.Board().legal_moves:
            with self.subTest(move=move):
                tracker = Tracker()
                board = chess.Board()
                board.push(move)
                observed = frame(board, location, True, 1, (move.from_square, move.to_square))
                position = tracker.update(read_tiles(observed, location))
                self.assertIsNotNone(position)
                self.assertTrue(position.flipped)
                self.assertEqual(position.board.fen(en_passant='fen'), board.fen(en_passant='fen'))
                board.push_uci('c7c5')
                position = tracker.update(read_tiles(frame(board, location, True, 1), location))
                self.assertEqual(position.board.fen(), board.fen())

    def test_new_black_game_after_switching_to_a_fullscreen_board(self):
        location = Rect(173, 97, 464)
        tracker = Tracker()
        old = chess.Board()
        for move in (None, 'd2d4', 'd7d5'):
            if move:
                old.push_uci(move)
            tracker.update(read_tiles(frame(old, location), location))
        new = chess.Board()
        new.push_uci('g1f3')
        result = tracker.update(read_tiles(frame(new, location, True, 1), location))
        self.assertIsNotNone(result)
        self.assertTrue(result.flipped)
        self.assertEqual(result.board.fen(), new.fen())

    def test_rejects_different_piece_types_on_the_same_occupied_squares(self):
        location = Rect(173, 97, 464)
        board = chess.Board()
        wrong = board.fen().replace('RNBQKBNR', 'RNBQKNBR')
        observed = read_tiles(frame(board, location), location)
        tracker = Tracker(default_templates=standard_templates(), orientation=False, fen=wrong)
        self.assertIsNone(tracker.update(observed))
        obscured = (replace(observed[0], shape=np.ones_like(observed[0].shape)), *observed[1:])
        self.assertIsNone(tracker.update(obscured))

    def test_flip_and_two_moves_during_occlusion_preserve_game_state(self):
        location = Rect(173, 97, 464)
        tracker = Tracker()
        board = chess.Board()
        tracker.update(read_tiles(frame(board, location), location))
        board.push_uci('e2e4')
        board.push_uci('c7c5')
        state = tracker.update(read_tiles(frame(board, location), location))
        self.assertEqual(state.board.fen(), board.fen())
        state = tracker.update(read_tiles(frame(board, location, flipped=True), location))
        self.assertTrue(state.flipped)
        self.assertEqual(state.board.fen(), board.fen())
        board.pop()
        state = tracker.update(read_tiles(frame(board, location, flipped=True), location))
        self.assertEqual(state.board.fen(), board.fen())

    def test_monitor_origin_and_scaled_pixel_geometry(self):
        shot = Frame('secondary', QRect(-1440, 20, 1440, 900),
                     np.zeros((1350, 2160, 3), dtype=np.uint8))
        self.assertEqual(shot.logical_rect(Rect(300, 150, 600)), QRect(-1240, 120, 400, 400))

    def test_screen_permission_denial_keeps_analysis_stopped(self):
        controller = ChessVision(APP)
        self.addCleanup(controller._shutdown)
        self.addCleanup(APP.aboutToQuit.disconnect, controller._shutdown)
        with patch('chessvision.app.ensure_screen_access', return_value=False):
            controller.window.toggle.click()
        self.assertFalse(controller.timer.isActive())
        self.assertFalse(controller.window.screen_settings.isHidden())
        self.assertIn('permission', controller.window.state.text())


@unittest.skipUnless(os.environ.get('CHESSVISION_TEST_ENGINE'), 'Stockfish path required')
class EngineTests(unittest.TestCase):
    def test_stockfish_returns_three_distinct_ranked_legal_moves(self):
        board = chess.Board()
        with Engine(os.environ['CHESSVISION_TEST_ENGINE']) as engine:
            lines = engine.analyse(board)
        self.assertEqual(len(lines), 3)
        self.assertEqual(len({line.move for line in lines}), 3)
        self.assertTrue(all(board.is_legal(line.move) for line in lines))
        self.assertTrue(all(line.san == board.san(line.move) for line in lines))

    def test_start_follow_move_relocate_and_stop(self):
        controller = ChessVision(APP)
        controller.engine.path = os.environ['CHESSVISION_TEST_ENGINE']
        self.addCleanup(controller._shutdown)
        self.addCleanup(APP.aboutToQuit.disconnect, controller._shutdown)
        self.addCleanup(controller.window.hide)
        board = chess.Board()
        rect = Rect(100, 58, 400)
        image = frame(board, rect)
        current = Frame('test', QRect(0, 0, image.shape[1], image.shape[0]), image)

        def wait_until(condition):
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                APP.processEvents()
                if condition():
                    return
                time.sleep(.012)
            self.fail(controller.window.state.text() + ' · ' + controller.window.detail.text())

        with patch.object(controller, '_take_frame', side_effect=lambda: current):
            controller.window.toggle.click()
            wait_until(lambda: controller.window.state.text() == 'White to move'
                       and controller.overlay.isVisible())
            self.assertEqual(len(controller.overlay.moves), 3)
            self.assertTrue(controller.overlay.windowFlags() & Qt.WindowType.WindowTransparentForInput)
            arrows = controller.overlay.grab().toImage()
            self.assertEqual(arrows.pixelColor(4, 4).alpha(), 0)
            observed = {arrows.pixelColor(x, y).name() for x in range(0, arrows.width(), 3)
                        for y in range(0, arrows.height(), 3) if arrows.pixelColor(x, y).alpha() == 255}
            self.assertTrue(set(controller.overlay.colors) <= observed)

            board.push_uci('e2e4')
            moved = Rect(306, 148, 352)
            image = frame(board, moved, highlights=(chess.E2, chess.E4))
            current = Frame('test', current.geometry, image)
            wait_until(lambda: controller.window.state.text() == 'Black to move'
                       and controller.overlay.isVisible())
            self.assertTrue(all(move in board.legal_moves for move in controller.overlay.moves))
            self.assertEqual(controller.overlay.geometry(), current.logical_rect(moved))
            current = Frame('test', current.geometry, np.zeros_like(image))
            wait_until(lambda: not controller.overlay.isVisible())
            controller.window.toggle.click()
            self.assertFalse(controller.timer.isActive())
            self.assertEqual(controller.window.toggle.text(), 'Start analysis')


if __name__ == '__main__':
    unittest.main()
