"""Run time-bounded Stockfish MultiPV analysis."""
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

import chess
import chess.engine

from .grading import Grade, classify


@dataclass(frozen=True)
class Line:
    move: chess.Move
    san: str
    score: str
    grade: Grade | None = None
    white_centipawns: int | None = None

    @property
    def display_notation(self):
        if self.move.promotion:
            return f'{self.san} · {chess.piece_name(self.move.promotion).title()}'
        return self.san


def find_engine():
    root = Path(__file__).resolve().parents[1]
    configured = os.environ.get('STOCKFISH_PATH')
    if configured:
        return configured
    for path in sorted((root / 'engine').glob('stockfish*')):
        if path.is_file() and (path.suffix.lower() == '.exe' or os.access(path, os.X_OK)):
            return str(path)
    return shutil.which('stockfish') or ''


class Engine:
    def __init__(self, path):
        self.path = path
        self.process = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        if self.process is not None:
            self.process.close()
            self.process = None

    def analyse(self, board, root_moves=None, on_preview=None, cancelled=None):
        count = min(3, board.legal_moves.count() if root_moves is None else len(root_moves))
        if not count or (cancelled is not None and cancelled.is_set()):
            return ()
        if self.process is None:
            flags = {'creationflags': 0x08000000} if sys.platform == 'win32' else {}
            self.process = chess.engine.SimpleEngine.popen_uci(self.path, timeout=4, **flags)
            self.process.configure({'Threads': min(os.cpu_count() or 1, 2), 'Hash': 48})
        with self.process.analysis(board, chess.engine.Limit(time=.38), multipv=count, root_moves=root_moves) as search:
            batch = {}
            preview = ()
            for info in search:
                if cancelled is not None and cancelled.is_set():
                    search.stop()
                    search.wait()
                    return ()
                if on_preview is None or info.get('depth', 0) < 10 or not info.get('pv') or 'score' not in info:
                    continue
                rank = info.get('multipv', 1)
                if rank == 1:
                    batch.clear()
                batch[rank] = info
                if rank == count and all(i in batch and batch[i]['depth'] == info['depth']
                                         for i in range(1, count + 1)):
                    lines = self._lines(board, (batch[i] for i in range(1, count + 1)))
                    if len(lines) == count:
                        preview = lines
                        on_preview(lines)
                        on_preview = None
            final = self._lines(board, search.multipv)
            if len(preview) > len(final):
                return preview
            if final:
                return final
            best = search.wait().move
            if best and board.is_legal(best) and (root_moves is None or best in root_moves):
                return (Line(best, board.san(best), '—', Grade.BEST),)
            return ()

    @staticmethod
    def _lines(board, result):
        entries = []
        seen = set()
        for item in result:
            if not item.get('pv') or 'score' not in item:
                continue
            move = item['pv'][0]
            if move in seen or not board.is_legal(move):
                continue
            seen.add(move)
            entries.append(item)
        lines = []
        for item, grade in zip(entries, classify(board, entries)):
            move = item['pv'][0]
            score = item['score'].white()
            mate = score.mate()
            evaluation = (('−' if mate < 0 else '') + f'M{abs(mate)}'
                          if mate is not None else f'{score.score() / 100:+.2f}'.replace('-', '−'))
            lines.append(Line(move, board.san(move), evaluation, grade, score.score(mate_score=100000)))
        return tuple(lines)
