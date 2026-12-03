"""ChessVision's local recommendation grades for one Stockfish MultiPV result."""
from enum import Enum

import chess


class Grade(Enum):
    BEST = ('Best', '#197643')
    EXCELLENT = ('Excellent', '#34cf67')
    GOOD = ('Good', '#34cf67')
    GREAT = ('Great', '#2456af')
    BRILLIANT = ('Brilliant', '#68caff')
    SECOND = ('Second', '#a8aeb3')
    THIRD = ('Third', '#ff9e3e')

    def __init__(self, label, color):
        self.label = label
        self.color = color


RANK_GRADES = (Grade.BEST, Grade.SECOND, Grade.THIRD)
PIECE_VALUES = (0, 1, 3, 3, 5, 9, 0)


def _material(board, color):
    return sum(value * (len(board.pieces(kind, color)) - len(board.pieces(kind, not color)))
               for kind, value in enumerate(PIECE_VALUES) if value)


def _sacrifice(board, pv):
    # Require the engine's best reply to take the offered piece. A forcing
    # exchange that immediately regains the material is an ordinary trade.
    if len(pv) < 3 or board.piece_type_at(pv[0].from_square) not in (
            chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
        return False
    if pv[1].to_square != pv[0].to_square:
        return False
    mover = board.turn
    baseline = _material(board, mover)
    line = board.copy(stack=False)
    for ply, move in enumerate(pv[:5]):
        if not line.is_legal(move):
            return False
        line.push(move)
        if ply >= 1 and baseline - _material(line, mover) < 2:
            return False
    return True


def classify(board, entries):
    scores = [entry['score'].pov(board.turn) for entry in entries]
    chances = [s.wdl(model='sf16.1', ply=board.ply()).expectation() for s in scores]
    grades = []
    for rank, (score, chance) in enumerate(zip(scores, chances)):
        grade = RANK_GRADES[rank]
        loss = chances[0] - chance
        if rank == 0:
            if len(scores) > 1 and chance >= .45 and chance - chances[1] >= .18:
                grade = Grade.GREAT
        elif scores[0].is_mate() == score.is_mate():
            gap = scores[0].score(mate_score=100000) - score.score(mate_score=100000)
            if gap <= 30 and loss <= .035:
                grade = Grade.EXCELLENT
            elif gap <= 85 and loss <= .09:
                grade = Grade.GOOD
        if (len(scores) > 1 and chance >= .45 and (rank == 0 or grade == Grade.EXCELLENT)
                and _sacrifice(board, entries[rank]['pv'])):
            grade = Grade.BRILLIANT
        grades.append(grade)
    return grades
