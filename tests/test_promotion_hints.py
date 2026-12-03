import os
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import chess
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from chessvision.art import draw_moves
from chessvision.engine import Line
from chessvision.views import ControlWindow

APP = QApplication.instance() or QApplication([])


class RecordingPainter(QPainter):
    def __init__(self, surface):
        super().__init__(surface)
        self.labels = []

    def drawText(self, rect, flags, text):
        self.labels.append((rect, text))
        return super().drawText(rect, flags, text)


class PromotionHintTests(unittest.TestCase):
    def test_ranked_promotions_name_each_piece_in_panel_and_on_board(self):
        panel = ControlWindow()
        for route in ('a7a8', 'b7a8', 'a2a1', 'b2a1'):
            for pieces in ('qrn', 'bqr'):
                moves = [chess.Move.from_uci(route + p) for p in pieces]
                names = [chess.piece_name(m.promotion).title() for m in moves]
                lines = [Line(m, route[2:] + '=' + p.upper(), '+0.60') for m,p in zip(moves,pieces)]
                panel.display('Analysis', '', lines)
                for (notation, _), name in zip(panel.moves, names):
                    self.assertIn(name, notation.text())
                for flipped in (False, True):
                    for size in (200, 480):
                        surface = QImage(size, size, QImage.Format.Format_ARGB32)
                        painter = RecordingPainter(surface)
                        try:
                            draw_moves(painter, moves, size, size, flipped)
                        finally:
                            painter.end()
                        self.assertEqual([label for _, label in painter.labels],
                                         [f'{route[:2]} → {route[2:]} · {n}' for n in names])
                        rects = [rect for rect, _ in painter.labels]
                        for index, rect in enumerate(rects):
                            self.assertTrue(surface.rect().contains(rect.toAlignedRect()))
                            self.assertFalse(any(rect.intersects(other) for other in rects[index+1:]))
        ordinary = Line(chess.Move.from_uci('e2e4'), 'e4', '+0.25')
        panel.display('Analysis', '', [ordinary])
        self.assertEqual(panel.moves[0][0].text(), 'e4')
        self.assertEqual(panel.moves[1][0].text(), '—')

    @unittest.skipUnless(os.environ.get('CHESSVISION_TEST_ENGINE'), 'Stockfish path required')
    def test_vertical_chooser_and_selected_piece_for_each_color(self):
        from test_core import Rect, frame, read_tiles
        from chessvision.art import standard_templates
        from chessvision.engine import Engine
        from chessvision.position import Tracker

        location = Rect(173, 97, 464)
        templates = standard_templates()
        with Engine(os.environ['CHESSVISION_TEST_ENGINE']) as engine:
            for white in (False, True):
                board = chess.Board('7k/P7/8/8/8/8/8/7K w - - 0 1')
                if not white:
                    board = board.mirror()
                flipped = not white
                def observe(position):
                    return read_tiles(frame(position, location, flipped), location)
                tracker = Tracker(templates, orientation=flipped, fen=board.fen())
                self.assertIsNotNone(tracker.update(observe(board)))
                menu = board.copy()
                target = chess.A8 if white else chess.A1
                for index, piece in enumerate((chess.QUEEN, chess.KNIGHT, chess.ROOK, chess.BISHOP)):
                    menu.set_piece_at(target + index * (-8 if white else 8), chess.Piece(piece, white))
                pending = tracker.update(observe(menu))
                self.assertIsNotNone(pending)
                self.assertEqual(len(pending.promotion_moves), 4)
                self.assertEqual(pending.board.fen(), board.fen())
                lines = engine.analyse(pending.board, pending.promotion_moves)
                self.assertEqual(len(lines), 3)
                self.assertTrue(all(line.move in pending.promotion_moves for line in lines))
                self.assertFalse(tracker.update(observe(board)).promotion_moves)
                board.push(next(m for m in pending.promotion_moves if m.promotion == chess.KNIGHT))
                completed = tracker.update(observe(board))
                self.assertFalse(completed.promotion_moves)
                self.assertEqual(completed.board.fen(), board.fen())
