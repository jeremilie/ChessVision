import os
from concurrent.futures import Future
from threading import Event
import unittest

import chess

from chessvision.engine import Engine


@unittest.skipUnless(os.environ.get('CHESSVISION_TEST_ENGINE'), 'Stockfish path required')
class FastArrowTests(unittest.TestCase):
    def test_complete_preview_before_final_for_regular_and_promotion_moves(self):
        promotion = chess.Board('8/2P5/8/8/3r4/8/2K5/k7 w - - 0 1')
        with Engine(os.environ['CHESSVISION_TEST_ENGINE']) as engine:
            for board, roots in ((chess.Board(), None), (promotion, tuple(
                    m for m in promotion.legal_moves if m.promotion))):
                preview = Future()
                final = engine.analyse(board, roots, preview.set_result)
                self.assertTrue(preview.done())
                for lines in (preview.result(), final):
                    self.assertEqual(len({line.move for line in lines}), 3)
                    self.assertTrue(all(board.is_legal(line.move) for line in lines))
                    if roots:
                        self.assertTrue(all(line.move in roots for line in lines))

    def test_cancelling_after_preview_discards_interrupted_search(self):
        cancel = Event()
        with Engine(os.environ['CHESSVISION_TEST_ENGINE']) as engine:
            result = engine.analyse(chess.Board(), on_preview=lambda _: cancel.set(), cancelled=cancel)
            self.assertTrue(cancel.is_set())
            self.assertFalse(result)
            self.assertEqual(len(engine.analyse(chess.Board())), 3)

class StableCaptureTests(unittest.TestCase):
    def test_identical_board_skips_rescan_and_a_move_invalidates_it(self):
        from unittest.mock import patch
        from test_core import frame, Rect, Frame, QRect
        from chessvision.session import BoardSession

        session = BoardSession({}, None, None, None, None)
        board = chess.Board()
        rect = Rect(100, 58, 400)
        def capture():
            pixels = frame(board, rect)
            return Frame('test', QRect(0, 0, pixels.shape[1], pixels.shape[0]), pixels)
        shot = capture()
        self.assertIsNone(session.scan(shot).position)
        self.assertIsNotNone(session.scan(shot).position)
        with patch('chessvision.session.find_board', side_effect=AssertionError('redundant rescan')):
            self.assertEqual(session.scan(shot).position.board.fen(), board.fen())
        board.push_uci('e2e4')
        moved = capture()
        self.assertIsNone(session.scan(moved).position)
        self.assertEqual(session.scan(moved).position.board.fen(), board.fen())

class PreviewDisplayTests(unittest.TestCase):
    def test_only_matching_active_search_can_publish_and_final_replaces_preview(self):
        from test_core import APP, QRect
        from chessvision.app import ChessVision, EngineJob
        from chessvision.position import Position
        from chessvision.engine import Line

        controller = ChessVision(APP)
        self.addCleanup(controller._shutdown)
        self.addCleanup(APP.aboutToQuit.disconnect, controller._shutdown)
        board = chess.Board()
        key = (board.fen(en_passant='fen'), ())
        controller.confirmed = (key, Position(board, False), QRect(0, 0, 320, 320))
        early = (Line(chess.Move.from_uci('d2d4'), 'd4', '+0.19'),)
        final = (Line(chess.Move.from_uci('e2e4'), 'e4', '+0.21'),)
        def job(generation, position_key):
            preview = Future()
            preview.set_result(early)
            return EngineJob(generation, position_key, preview, Future(), Event())
        for generation, position_key in ((-1, key), (0, ('another position', ()))):
            controller.engine_job = job(generation, position_key)
            controller._take_engine_result()
            self.assertFalse(controller.overlay.isVisible())
        cancelled = job(0, key)
        cancelled.cancelled.set()
        controller.engine_job = cancelled
        controller._take_engine_result()
        self.assertFalse(controller.overlay.isVisible())
        current = job(0, key)
        controller.engine_job = current
        controller._take_engine_result()
        self.assertEqual(controller.overlay.moves, (early[0].move,))
        current.result.set_result(final)
        controller._take_engine_result()
        self.assertEqual(controller.overlay.moves, (final[0].move,))
        self.assertEqual(controller.cached, (key, final))
