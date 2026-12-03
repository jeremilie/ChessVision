"""Reconstruct a standard chess position from a sequence of observed tiles."""
from dataclasses import dataclass

import chess
import numpy as np

from .vision import cell_to_square, labeled_orientation, square_to_cell


@dataclass(frozen=True)
class Position:
    board: chess.Board
    flipped: bool
    promotion_moves: tuple[chess.Move, ...] = ()
    assumed_turn: bool = False
    assumed_orientation: bool = False


def _index(square, flipped):
    row, col = square_to_cell(square, flipped)
    return row * 8 + col


def _piece_map(board, flipped):
    return {_index(square, flipped): piece.symbol() for square, piece in board.piece_map().items()}


def _occupancy(tiles):
    return {index for index, tile in enumerate(tiles) if tile.occupied}


def _match(tile, references):
    return min((tile.distance(reference) for reference in references), default=1.0)


def _learn(tiles, pieces):
    references = {}
    for index, symbol in pieces.items():
        references.setdefault(symbol, []).append(tiles[index])
    return references


def _identify(tiles, occupied, templates):
    if len(templates) < 2:
        return {}
    pieces = {}
    for index in occupied:
        costs = sorted((_match(tiles[index], refs), symbol) for symbol, refs in templates.items())
        if costs[0][0] <= .30 and costs[1][0] - costs[0][0] >= .028:
            pieces[index] = costs[0][1]
    return pieces


class Tracker:
    """Use a supplied FEN, an opening position or a recognized 2D set to start."""

    def __init__(self, default_templates=None, orientation=None, turn=None, fen=None):
        self.default_templates = default_templates or {}
        self.orientation = orientation
        self.turn = turn
        self.seed = chess.Board(fen) if fen else None
        self.current = None
        self.reference = None
        self.templates = {}
        self.learned = None
        self.message = 'Show a board in the starting position, or enter its position settings.'

    def _accept(self, board, flipped, tiles, learn=False, assumed_turn=False, assumed_orientation=None):
        if assumed_orientation is None:
            assumed_orientation = bool(not learn and self.current and self.current.assumed_orientation)
        self.current = Position(board, flipped, assumed_turn=assumed_turn, assumed_orientation=assumed_orientation)
        self.reference = tiles
        if learn:
            self.templates = _learn(tiles, _piece_map(board, flipped))
            if len(self.templates) == 12:
                self.learned = self.templates
        self.message = ''
        return self.current

    def _initialize(self, tiles):
        occupied = _occupancy(tiles)
        orientations = [self.orientation] if self.orientation is not None else [False, True]
        if self.seed:
            recognized = max((_identify(tiles, occupied, templates)
                              for templates in (self.learned or {}, self.default_templates)), key=len)
            theme_recognized = len(recognized) >= max(2, .75 * len(occupied))
            matches = []
            for flipped in orientations:
                pieces = _piece_map(self.seed, flipped)
                if occupied == pieces.keys() and (not theme_recognized or recognized.items() <= pieces.items()):
                    cost = np.mean([_match(tiles[i], self.default_templates.get(p, ())) for i, p in pieces.items()])
                    matches.append((cost, flipped))
            if matches:
                matches.sort()
                if len(matches) == 1 or matches[0][0] + .045 < matches[1][0]:
                    _, flipped = matches[0]
                    return self._accept(self.seed.copy(), flipped, tiles, learn=True)
                self.message = 'Set which side is at the bottom in Board settings.'
            else:
                self.message = 'The FEN or orientation differs from the visible board.'
            return None

        opening = self._opening(tiles, occupied)
        if opening:
            return self._accept(opening.board, opening.flipped, tiles, learn=True)

        orientation = self.orientation if self.orientation is not None else labeled_orientation(tiles)
        orientations = (False, True) if orientation is None else (orientation,)
        for templates in (self.learned, self.default_templates):
            pieces = _identify(tiles, occupied, templates or {})
            if not occupied or len(pieces) != len(occupied):
                continue
            candidates = []
            for flipped in orientations:
                candidate = self._snapshot(pieces, tiles, flipped)
                if candidate:
                    candidates.append(candidate)
            if candidates:
                _, pos = max(candidates, key=lambda entry: entry[0])
                return self._accept(pos.board, pos.flipped, tiles, learn=True, assumed_turn=pos.assumed_turn,
                                    assumed_orientation=orientation is None and len(candidates) > 1)
        self.message = 'Piece style is uncertain. Show the starting position or paste the current FEN.'
        return None

    def _snapshot(self, pieces, tiles, flipped):
        board = chess.Board.empty()
        for index, symbol in pieces.items():
            square = cell_to_square(*divmod(index, 8), flipped)
            board.set_piece_at(square, chess.Piece.from_symbol(symbol))
        last_move = self._highlighted_turn(board, tiles, flipped)
        turn = self.turn
        if turn is None and last_move is not None:
            turn = last_move[0]
        if turn is None:
            for color in (chess.WHITE, chess.BLACK):
                king = board.king(color)
                if king is not None and board.is_attacked_by(not color, king):
                    turn = color
                    break
        board.turn = not flipped if turn is None else turn
        if last_move and board.turn == last_move[0]:
            board.ep_square = last_move[1]
        if not board.is_valid():
            return None
        # A legal highlighted move outranks the tendency to keep pieces near home.
        placement = 0
        if len(pieces) >= 8 or board.pawns.bit_count() >= 2:
            placement = sum((3.5 - chess.square_rank(sq)) * (1 if pc.color else -1)
                            for sq, pc in board.piece_map().items())
        return (last_move is not None, placement), Position(board, flipped, assumed_turn=turn is None)

    @staticmethod
    def _highlighted_turn(board, tiles, flipped):
        """Infer the last mover only from a plausible source-to-destination highlight."""
        backgrounds = np.array([tile.background for tile in tiles])
        if backgrounds.shape != (64, 3):
            return None
        parity = np.indices((8, 8)).sum(axis=0).ravel() % 2
        palette = np.stack([np.median(backgrounds[parity == group], axis=0) for group in (0, 1)])
        different = np.max(abs(backgrounds - palette[parity]), axis=1) > 36
        marks = [cell_to_square(*divmod(int(i), 8), flipped) for i in np.flatnonzero(different)]
        if not 2 <= len(marks) <= 3:
            return None
        sources = [sq for sq in marks if board.piece_at(sq) is None]
        if len(sources) != 1:
            return None
        source = sources[0]
        possible = set()
        for target in marks:
            piece = board.piece_at(target)
            if piece is None:
                continue
            before = board.copy(stack=False)
            before.remove_piece_at(target)
            before.set_piece_at(source, piece)
            before.turn = piece.color
            if piece.piece_type == chess.PAWN and chess.square_file(source) != chess.square_file(target):
                before.set_piece_at(target, chess.Piece(chess.KNIGHT, not piece.color))
            move = chess.Move(source, target)
            if before.is_valid() and before.is_legal(move):
                before.push(move)
                possible.add((before.turn, before.ep_square))
        return possible.pop() if len(possible) == 1 else None

    def _opening(self, tiles, occupied):
        board = chess.Board()
        initial = _piece_map(board, False).keys()
        missing, extra = initial - occupied, occupied - initial
        if len(missing) != len(extra) or len(extra) > 1:
            return None

        flipped = self.orientation
        if flipped is None:
            pawn_rows = [[tiles[i].light for i in range(row, row + 8) if i in occupied]
                         for row in (8, 48)]
            top, bottom = (float(np.median(row)) for row in pawn_rows)
            if abs(top - bottom) <= .095:
                return None
            flipped = top > bottom
        if missing:
            source, target = next(iter(missing)), next(iter(extra))
            move = next((m for m in board.legal_moves
                         if _index(m.from_square, flipped) == source
                         and _index(m.to_square, flipped) == target), None)
            if move is None or self.turn == chess.WHITE:
                return None
            board.push(move)

        groups = _learn(tiles, _piece_map(board, flipped))
        if any(tile.distance(group[0]) >= .32 for group in groups.values() for tile in group[1:]):
            return None
        return Position(board, flipped)

    def _check_highlight(self, board, flipped, changed, tiles):
        if board.is_check():
            index = _index(board.king(board.turn), flipped)
            if index in changed and tiles[index].same_artwork(self.reference[index]):
                return changed - {index}
        return changed

    def _candidate(self, before, successor, flipped, tiles, changed):
        after = _piece_map(successor, flipped)
        expected = {index for index in before.keys() | after.keys()
                    if before.get(index) != after.get(index)}
        extra = changed - expected
        if not expected or (extra and self._check_highlight(successor, flipped, extra, tiles)):
            return None
        costs = []
        for index in expected:
            symbol = after.get(index)
            tile = tiles[index]
            if tile.occupied != (symbol is not None):
                return None
            if symbol is None:
                continue
            samples = self.templates.get(symbol, ())
            if samples:
                distance = _match(tile, samples)
            else:
                distance = _match(tile, self.default_templates.get(symbol, ()))
            if distance > .37:
                return None
            costs.append(distance)
        return float(np.mean(costs)) if costs else 0.0

    def _promotion_menu(self, position, tiles, changed):
        board, flipped = position.board, position.flipped
        pawn_rank = chess.BB_RANK_7 if board.turn else chess.BB_RANK_2
        pawns = board.pawns & board.occupied_co[board.turn] & pawn_rank
        if not pawns or not 2 <= len(changed) <= 5:
            return None
        legal = [move for move in board.generate_legal_moves(from_mask=pawns) if move.promotion]
        step = -8 if board.turn else 8
        for target in {move.to_square for move in legal}:
            cells = [_index(target + step * row, flipped) for row in range(4)]
            if not all(tiles[i].occupied for i in cells):
                continue
            # A vertical chooser replaces four board cells with same-color piece icons.
            if len(changed.intersection(cells)) < 2:
                continue
            sources = set()
            for square in {move.from_square for move in legal if move.to_square == target}:
                source = _index(square, flipped)
                if changed.difference(cells, (source,)):
                    continue
                if source in cells or not tiles[source].occupied:
                    sources.add(square)
            if len(sources) != 1:
                continue
            symbols = 'QRBN' if board.turn else 'qrbn'
            refs = {s: self.templates.get(s, []) + self.default_templates.get(s, []) for s in symbols}
            icons = _identify(tiles, cells, refs)
            if set(icons.values()) == set(symbols):
                moves = tuple(m for m in legal if m.from_square in sources and m.to_square == target)
                return Position(board, flipped, moves)
        return None

    def update(self, tiles):
        """Return a confirmed position, or withhold arrows while the view is uncertain."""
        if self.current is None:
            return self._initialize(tiles)

        position = self.current
        board, flipped = position.board, position.flipped
        before = _piece_map(board, flipped)
        changed = {index for index, (old, new) in enumerate(zip(self.reference, tiles))
                   if old.distance(new) > .22}
        if changed:
            changed = self._check_highlight(board, flipped, changed, tiles)
        if not changed:
            self.message = ''
            return position
        if self.orientation is None:
            if all(old.distance(new) <= .22 for old, new in zip(reversed(self.reference), tiles)):
                return self._accept(board, not flipped, tiles, assumed_turn=position.assumed_turn)

        menu = self._promotion_menu(position, tiles, changed)
        if menu:
            return menu

        occupied = _occupancy(tiles)
        candidates = []
        if len(changed) <= 5:
            candidates = self._one_move(board, flipped, tiles, changed, occupied, position.assumed_turn)
            if not candidates and position.assumed_orientation:
                # The direction of a pawn move can resolve an unlabeled, sparse board.
                rotated = board.transform(lambda mask: chess.flip_horizontal(chess.flip_vertical(mask)))
                rotated.ep_square = None
                rotated.castling_rights = chess.BB_EMPTY
                opposite = self._one_move(rotated, not flipped, tiles, changed, occupied, position.assumed_turn)
                if len(opposite) == 1:
                    return self._accept(opposite[0][1], not flipped, tiles, assumed_orientation=False)
        if not candidates and 2 <= len(changed) <= 8:
            candidates = self._two_moves(board, before, tiles, changed, occupied, flipped)
        candidates.sort(key=lambda pair: pair[0])
        if candidates and (len(candidates) == 1 or candidates[1][0] - candidates[0][0] > .025):
            return self._accept(candidates[0][1], flipped, tiles)
        if board.move_stack:
            previous = board.copy()
            previous.pop()
            if self._candidate(before, previous, flipped, tiles, changed) is not None:
                return self._accept(previous, flipped, tiles)
        if not self.seed and len(occupied) == 32:
            opening = self._opening(tiles, occupied)
            if opening:
                return self._accept(opening.board, opening.flipped, tiles, learn=True)
        if not self.seed and len(changed) >= 4:
            recovered = self._initialize(tiles)
            if recovered:
                return recovered
        self.message = 'Position changed. Waiting for a clear legal move.'
        return None

    def _one_move(self, board, flipped, tiles, changed, occupied, assumed_turn):
        before = _piece_map(board, flipped)
        origins = [board]
        if assumed_turn:
            other = board.copy(stack=False)
            other.turn = not board.turn
            origins.append(other)
        candidates = []
        for origin in origins:
            if not origin.is_valid():
                continue
            for move in origin.legal_moves:
                if _index(move.from_square, flipped) in occupied:
                    continue
                successor = origin.copy()
                successor.push(move)
                score = self._candidate(before, successor, flipped, tiles, changed)
                if score is not None:
                    candidates.append((score, successor))
        return candidates

    def _two_moves(self, board, before, tiles, changed, occupied, flipped):
        candidates = {}
        for first in board.legal_moves:
            source = _index(first.from_square, flipped)
            if source not in changed:
                continue
            middle = board.copy()
            middle.push(first)
            for second in middle.legal_moves:
                source = _index(second.from_square, flipped)
                if source not in changed or source in occupied:
                    continue
                after = middle.copy()
                after.push(second)
                score = self._candidate(before, after, flipped, tiles, changed)
                if score is not None:
                    candidates.setdefault(after.fen(), (score, after))
        return list(candidates.values())
