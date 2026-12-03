import chess
from test_core import Rect, frame, read_tiles, standard_templates
from chessvision.position import Tracker
import unittest


class MidgameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.templates = standard_templates()

    def observe(self, tracker, board, flipped=False, highlights=()):
        rect = Rect(100, 58, 400)
        return tracker.update(read_tiles(frame(board, rect, flipped, 1, highlights), rect))

    def test_midgame_without_coordinates_either_orientation(self):
        board = chess.Board()
        for san in 'e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6'.split():
            board.push_san(san)
        for flipped in (False, True):
            result = self.observe(Tracker(self.templates), board, flipped, (chess.A7, chess.A6))
            self.assertIsNotNone(result)
            self.assertEqual(result.flipped, flipped)
            self.assertEqual(result.board.board_fen(), board.board_fen())
            self.assertEqual(result.board.turn, board.turn)
            self.assertFalse(result.assumed_turn)

    def test_endgame_without_highlights_corrects_turn_after_first_observed_move(self):
        board = chess.Board('7k/7p/8/8/8/8/PP6/6K1 b - - 0 1')
        tracker = Tracker(self.templates)
        result = self.observe(tracker, board)
        self.assertIsNotNone(result)
        self.assertTrue(result.assumed_turn)
        self.assertEqual(result.board.turn, chess.WHITE)
        board.push_uci('h7h5')
        result = self.observe(tracker, board)
        self.assertEqual(result.board.board_fen(), board.board_fen())
        self.assertEqual(result.board.turn, chess.WHITE)
        self.assertFalse(result.assumed_turn)
        self.assertEqual(result.board.ep_square, chess.H6)

    def test_checked_side_on_unmarked_endgame(self):
        board = chess.Board('7k/7R/8/8/8/8/8/6K1 b - - 0 1')
        state = self.observe(Tracker(self.templates, orientation=False), board)
        self.assertIsNotNone(state)
        self.assertEqual(state.board.turn, chess.BLACK)
        self.assertFalse(state.assumed_turn)

    def test_resume_new_midgame_while_tracking(self):
        tracker = Tracker(self.templates)
        self.observe(tracker, chess.Board())
        board = chess.Board()
        for san in 'e4 e5 Nf3 Nc6 Bc4 Bc5 d3 d6'.split():
            board.push_san(san)
        state = self.observe(tracker, board, False, (chess.D7, chess.D6))
        self.assertIsNotNone(state)
        self.assertEqual(state.board.board_fen(), board.board_fen())

    def test_unlabeled_coordinates_with_a_pawn_moving_against_the_estimated_orientation(self):
        board = chess.Board('7k/7p/8/8/8/8/8/6K1 b - - 0 1')
        tracker = Tracker(self.templates)
        initial = self.observe(tracker, board, flipped=True)
        self.assertTrue(initial.assumed_orientation)
        board.push_uci('h7h6')
        result = self.observe(tracker, board, flipped=True)
        self.assertIsNotNone(result)
        self.assertTrue(result.flipped)
        self.assertEqual(result.board.board_fen(), board.board_fen())
        self.assertEqual(result.board.turn, chess.WHITE)
