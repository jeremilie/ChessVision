import unittest

import chess
import chess.engine
import cv2
import numpy as np
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QImage, QPainter, QRadialGradient
from chessvision.art import piece_art
from test_core import Rect, frame, read_tiles, square_to_cell, Tracker, standard_templates
from chessvision.engine import Engine


def with_check_glow(image, rect, board, flipped=False):
    row, col = square_to_cell(board.king(board.turn), flipped)
    size = rect.size // 8
    x, y = rect.x + col * size, rect.y + row * size
    tile = image[y:y+size, x:x+size]
    canvas = QImage(size, size, QImage.Format.Format_RGB888)
    canvas.fill(QColor(*map(int, tile[0, 0, ::-1])))
    bounds = QRectF(0, 0, size, size)
    glow = QRadialGradient(bounds.center(), size * .55)
    glow.setColorAt(0, QColor('#f00f19'))
    glow.setColorAt(1, QColor(240, 15, 25, 0))
    painter = QPainter(canvas)
    painter.fillRect(bounds, glow)
    piece_art(board.piece_at(board.king(board.turn)).symbol()).render(painter, bounds)
    painter.end()
    rgb = np.frombuffer(canvas.bits(), np.uint8).reshape(size, canvas.bytesPerLine())
    tile[:] = cv2.cvtColor(rgb[:, :size*3].reshape(size, size, 3), cv2.COLOR_RGB2BGR)
    return image


class ArrowTests(unittest.TestCase):
    def test_glowing_king_does_not_skip_the_checked_turn(self):
        rect = Rect(100, 58, 400)
        for flipped in (False, True):
            board = chess.Board()
            tracker = Tracker(standard_templates())
            for san in (None, 'e4', 'd5', 'Bb5+', 'c6', 'Ba4'):
                if san:
                    board.push_san(san)
                image = frame(board, rect, flipped)
                if board.is_check():
                    with_check_glow(image, rect, board, flipped)
                position = tracker.update(read_tiles(image, rect))
                self.assertIsNotNone(position, san)
                self.assertEqual(position.board.fen(), board.fen())

    def test_colors_use_mover_scores_for_both_sides(self):
        for board in (chess.Board(), chess.Board().mirror()):
            moves = list(board.legal_moves)[:3]
            def classify(scores):
                info = [dict(pv=[m], score=chess.engine.PovScore(chess.engine.Cp(s), board.turn))
                        for m, s in zip(moves, scores)]
                return [line.grade.label for line in Engine._lines(board, info)]
            self.assertEqual(classify([40, 31, 26]), ['Best', 'Excellent', 'Excellent'])
            self.assertEqual(classify([35, 0, -300]), ['Best', 'Good', 'Third'])
            self.assertEqual(classify([90, -200, -340])[0], 'Great')

    def test_incomplete_final_report_preserves_available_recommendations(self):
        from unittest.mock import MagicMock

        board = chess.Board()
        info = [dict(pv=[move], score=chess.engine.PovScore(chess.engine.Cp(14-i), board.turn),
                     depth=10, multipv=i+1) for i, move in enumerate(list(board.legal_moves)[:3])]
        engine = Engine('unused')
        engine.process = MagicMock()
        search = engine.process.analysis.return_value.__enter__.return_value
        search.__iter__.return_value = iter(info)
        search.multipv = [{}]
        search.wait.return_value.move = info[0]['pv'][0]
        previews = []
        final = engine.analyse(board, on_preview=previews.append)
        self.assertEqual(len(previews), 1)
        self.assertEqual(final, previews[0])

    def test_top_sacrifice_overrides_great_for_both_colors(self):
        board = chess.Board('1r2k1r1/pbppnp1p/1b3P2/8/Q7/B1PB1q2/P4PPP/3R2K1 w - - 0 21')
        pv = [chess.Move.from_uci(m) for m in 'a4d7 e8d7 d3f5 d7e8 f5d7'.split()]
        for color in (chess.WHITE, chess.BLACK):
            if not color:
                board = board.mirror()
                pv = [chess.Move(chess.square_mirror(m.from_square), chess.square_mirror(m.to_square)) for m in pv]
            alt = next(m for m in board.legal_moves if m != pv[0])
            entries = [dict(pv=pv, score=chess.engine.PovScore(chess.engine.Mate(4), color)),
                       dict(pv=[alt], score=chess.engine.PovScore(chess.engine.Mate(-3), color))]
            self.assertEqual(Engine._lines(board, entries)[0].grade.label, 'Brilliant')
            self.assertEqual(Engine._lines(board, entries[:1])[0].grade.label, 'Best')

    def test_check_highlight_does_not_mask_an_unrelated_disappearing_piece(self):
        rect = Rect(100, 58, 400)
        board = chess.Board()
        tracker = Tracker(standard_templates(), fen=board.fen(), orientation=False)
        for san in (None, 'e4', 'd5'):
            if san:
                board.push_san(san)
            self.assertIsNotNone(tracker.update(read_tiles(frame(board, rect), rect)))
        board.push_san('Bb5+')
        board.remove_piece_at(chess.A2)
        image = with_check_glow(frame(board, rect), rect, board)
        self.assertIsNone(tracker.update(read_tiles(image, rect)))

    def test_final_grades_recolor_the_same_arrows_and_list(self):
        from PySide6.QtCore import QRect, Qt
        from chessvision.engine import Line
        from chessvision.grading import Grade
        from chessvision.views import ArrowOverlay, ControlWindow

        overlay, panel = ArrowOverlay(), ControlWindow()
        self.addCleanup(overlay.close)
        self.addCleanup(panel.close)
        moves = [chess.Move.from_uci(m) for m in ('e2e4', 'd2d4', 'g1f3')]
        for grades in ((Grade.BEST, Grade.GOOD, Grade.THIRD),
                       (Grade.GREAT, Grade.EXCELLENT, Grade.GOOD),
                       (Grade.BRILLIANT, Grade.SECOND, Grade.THIRD)):
            lines = [Line(m, chess.Board().san(m), '+0.20', g) for m, g in zip(moves, grades)]
            overlay.present(QRect(0, 0, 400, 400), lines, False)
            panel.display('White to move', '', lines)
            expected = tuple(g.color for g in grades)
            self.assertEqual(overlay.colors, expected)
            self.assertEqual(tuple(mark.color for mark, _ in panel.move_badges), expected)
            self.assertEqual(panel.move_badges[0][1].text(), '1. ' + grades[0].label)
            self.assertTrue(overlay.windowFlags() & Qt.WindowType.WindowTransparentForInput)
            img = overlay.grab().toImage()
            observed = {img.pixelColor(x, y).name() for x in range(0, 400, 3) for y in range(0, 400, 3)}
            self.assertTrue(set(expected) <= observed)

    def test_ordinary_recapture_does_not_count_as_a_sacrifice(self):
        from chessvision.grading import _sacrifice
        board = chess.Board('4k3/8/2p5/3n4/8/2N5/8/3RK3 w - - 0 1')
        pv = [chess.Move.from_uci(m) for m in ('c3d5', 'c6d5', 'd1d5')]
        self.assertFalse(_sacrifice(board, pv))
