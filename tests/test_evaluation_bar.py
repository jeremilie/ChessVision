import unittest
from unittest.mock import patch

import chess
import chess.engine
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtTest import QTest

from test_core import APP, ChessVision
from chessvision.engine import Engine
from chessvision.position import Position
from chessvision.views import EvaluationBar


class EvaluationBarTests(unittest.TestCase):
    def test_bar_drag_and_white_score_with_both_orientations(self):
        bar = EvaluationBar()
        self.addCleanup(bar.close)
        bar.move(80, 80)
        bar.show()
        original = bar.pos()
        QTest.mousePress(bar, Qt.MouseButton.LeftButton, pos=QPoint(20, 20))
        QTest.mouseMove(bar, QPoint(37, 44))
        QTest.mouseRelease(bar, Qt.MouseButton.LeftButton, pos=QPoint(20, 20))
        self.assertEqual(bar.pos(), original + QPoint(17, 24))
        bar.set_evaluation('+2.00', 200, False)
        self.assertGreater(bar.white_fraction, .5)
        bar.set_evaluation('−2.00', -200, True)
        self.assertLess(bar.white_fraction, .5)
        bar.set_evaluation('M2', 100000, True)
        self.assertEqual(bar.white_fraction, 1)
        self.assertFalse(bar.grab().isNull())

    def test_toggle_is_independent_and_new_position_clears_old_score(self):
        controller = ChessVision(APP)
        self.addCleanup(controller._shutdown)
        self.addCleanup(APP.aboutToQuit.disconnect, controller._shutdown)
        controller.engine.path = 'stockfish'
        with patch('chessvision.app.ensure_screen_access', return_value=True):
            controller.window.eval_toggle.click()
        self.assertTrue(controller.eval_bar.isVisible())
        self.assertTrue(controller.timer.isActive())
        self.assertTrue(controller.eval_only)
        board = chess.Board()
        key = (board.fen(en_passant='fen'), ())
        info = {'pv': [chess.Move.from_uci('e2e4')], 'score': chess.engine.PovScore(chess.engine.Cp(28), chess.WHITE)}
        controller.confirmed = (key, Position(board, False), QRect(100, 100, 400, 400))
        controller.cached = (key, Engine._lines(board, [info]))
        controller._present()
        self.assertEqual(controller.eval_bar.score_text, '+0.28')
        self.assertFalse(controller.overlay.isVisible())
        controller.window.toggle.click()
        self.assertTrue(controller.overlay.isVisible())
        controller.window.eval_toggle.click()
        self.assertFalse(controller.eval_bar.isVisible())
        self.assertTrue(controller.overlay.isVisible())
        controller.window.eval_toggle.click()
        self.assertEqual(controller.eval_bar.score_text, '+0.28')
        board.push_uci('e2e4')
        controller.confirmed = ((board.fen(), ()), Position(board, True), QRect(100, 100, 400, 400))
        controller._present()
        self.assertEqual(controller.eval_bar.score_text, '—')
        controller._stop()
        self.assertTrue(controller.eval_bar.isVisible())

    def test_color_fill_covers_bar_and_follows_advantage_and_orientation(self):
        bar = EvaluationBar()
        self.addCleanup(bar.close)
        for flipped in (False, True):
            for score in (-250, 250):
                bar.set_evaluation(str(score), score, flipped)
                image = bar.grab().toImage()
                light_pixels = sum(image.pixelColor(4, y).name() == '#f2efe5' for y in range(5, bar.height()-5))
                self.assertEqual(light_pixels > bar.height() / 2, score > 0)
                self.assertEqual(image.pixelColor(4, 30).name() == '#f2efe5', flipped)
                self.assertEqual(image.pixelColor(4, bar.height()-30).name() == '#f2efe5', not flipped)
                self.assertEqual((bar.width(), bar.height()), (60, 302))
