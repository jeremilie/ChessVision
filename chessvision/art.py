"""Render the reference 2D set and the app's board and arrow graphics."""
from functools import lru_cache
from math import hypot
from pathlib import Path

import chess
import chess.svg
import cv2
import numpy as np
from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QPainter, QPen, QPolygonF
from PySide6.QtSvg import QSvgRenderer

from .grading import RANK_GRADES
from .vision import TILE_SIZE, Tile, read_tile, square_to_cell

RANK_COLORS = tuple(grade.color for grade in RANK_GRADES)


@lru_cache(maxsize=12)
def piece_art(symbol):
    svg = chess.svg.piece(chess.Piece.from_symbol(symbol))
    return QSvgRenderer(QByteArray(svg.encode()))


def standard_templates():
    background_colors = ('#f0d9b5', '#b58863', '#f0f1cc', '#668957', '#e6e9ee', '#8a9cb4')
    templates = {}
    size = TILE_SIZE
    for symbol in 'PNBRQKpnbrqk':
        templates[symbol] = []
        for color in background_colors:
            image = QImage(size, size, QImage.Format.Format_RGB888)
            image.fill(QColor(color))
            painter = QPainter(image)
            piece_art(symbol).render(painter, QRectF(0, 0, size, size))
            painter.end()
            raw = np.frombuffer(image.bits(), np.uint8).reshape(size, image.bytesPerLine())
            rgb = raw[:, :size * 3].reshape(size, size, 3)
            templates[symbol].append(read_tile(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)))
    with np.load(Path(__file__).with_name('chesscom_shapes.npz'), allow_pickle=False) as samples:
        masks = np.unpackbits(samples['masks'], axis=-1, count=TILE_SIZE - 6)
        for symbol, mask, (light, texture) in zip(samples['symbols'], masks, samples['tones']):
            templates[str(symbol)].append(Tile(mask, float(light), float(texture)))
    return templates


def draw_arrow(painter, source, target, cell, color, offset=0):
    dx, dy = target.x() - source.x(), target.y() - source.y()
    length = hypot(dx, dy)
    if length == 0:
        return
    unit = QPointF(dx / length, dy / length)
    normal = QPointF(-unit.y(), unit.x())
    start = source + unit * (cell * .13) + normal * (cell * offset)
    tip = target + normal * (cell * offset)
    shaft = tip - unit * min(cell * .38, length * .35)
    head = shaft - unit * (cell * .045)
    points = QPolygonF([tip, head + normal * (cell * .17), head - normal * (cell * .17)])
    painter.setPen(QPen(QColor('#202622'), cell * .168, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    painter.drawLine(start, shaft)
    painter.setPen(QPen(QColor(color), cell * .116, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    painter.drawLine(start, shaft)
    painter.setPen(QPen(QColor('#202622'), max(1, cell * .035)))
    painter.setBrush(QColor(color))
    painter.drawPolygon(points)


def draw_moves(painter, moves, width, height, flipped, colors=RANK_COLORS):
    cell = min(width, height) / 8

    def center(square):
        row, col = square_to_cell(square, flipped)
        return QPointF((col + .5) * width / 8, (row + .5) * height / 8)

    rendered = set()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    for rank in range(len(moves) - 1, -1, -1):
        move = moves[rank]
        route = (move.from_square, move.to_square)
        offset = .13 if route in rendered else 0
        rendered.add(route)
        draw_arrow(painter, center(move.from_square), center(move.to_square), cell, colors[rank], offset)

    promotions = [(rank, move) for rank, move in enumerate(moves) if move.promotion]
    if promotions:
        draw_promotion_hints(painter, promotions, width, height, flipped, colors)


def draw_promotion_hints(painter, promotions, width, height, flipped, colors=RANK_COLORS):
    """Keep ranked choices together, clear of the leading promotion's file."""
    painter.save()
    cell = min(width, height) / 8
    font = painter.font()
    font.setBold(True)
    font.setPixelSize(max(6, min(20, round(cell * .30))))
    painter.setFont(font)
    metrics = QFontMetricsF(font)
    padding = max(2, round(cell * .09))
    row_height = metrics.height() + padding
    labels = [(rank, f'{chess.square_name(move.from_square)} → {chess.square_name(move.to_square)}'
                     f' · {chess.piece_name(move.promotion).title()}') for rank, move in promotions]
    box_width = min(width - 2 * padding, max(metrics.horizontalAdvance(s) for _, s in labels) + 4 * padding)
    row, col = square_to_cell(promotions[0][1].to_square, flipped)
    x = width - padding - box_width if col < 4 else padding
    block_height = len(labels) * row_height
    y = padding if row == 0 else height - padding - block_height
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor('#17231d'))
    painter.drawRoundedRect(QRectF(x, y, box_width, block_height), padding, padding)
    for rank, text in labels:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(colors[rank]))
        painter.drawEllipse(QPointF(x + 1.5 * padding, y + row_height / 2), padding * .8, padding * .8)
        painter.setPen(QColor('#ffffff'))
        painter.drawText(QRectF(x + 3 * padding, y, box_width - 4 * padding, row_height),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
        y += row_height
    painter.restore()
