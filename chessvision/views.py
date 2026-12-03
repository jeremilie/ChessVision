"""Native ChessVision panels, board picker, and transparent arrows."""
import sys
from math import tanh

import chess
from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QSizePolicy, QVBoxLayout, QWidget,
)

from .grading import RANK_GRADES
from .art import RANK_COLORS, draw_arrow, draw_moves, draw_promotion_hints, piece_art
from .capture import screen_key
from .vision import cell_to_square, square_to_cell

STYLE = """
QWidget#control, QWidget#demo { background: #f2f4ef; color: #1c251f; }
QLabel { color: #222c25; font-size: 13px; }
QLabel[role="muted"] { color: #59665e; }
QLabel[role="section"] { font-size: 15px; font-weight: 600; }
QLabel[role="title"] { color: #17271e; font-family: Georgia; font-size: 32px; }
QLabel[role="notation"] { font-family: Consolas, Menlo, monospace; font-size: 15px; }
QFrame#paper { background: #ffffff; border: 1px solid #dce2d9; border-radius: 8px; }
QFrame#rule { background: #e3e8e1; border: 0; }
QPushButton { padding: 5px 13px; min-height: 24px; color: #202e25; border-radius: 6px;
              border: 1px solid #ccd6ce; background: #ffffff; font-size: 13px; }
QPushButton:hover { background: #e8eee9; }
QPushButton:focus, QComboBox:focus, QLineEdit:focus { border: 2px solid #50846a; }
QPushButton:disabled { color: #738077; background: #edf0ed; border-color: #dce2da; }
QPushButton#primary { min-height: 35px; background: #1b2c22; color: #ffffff;
                      border-color: #1b2c22; font-size: 14px; font-weight: 600; }
QPushButton#primary:hover { background: #304a3a; }
QPushButton#primary:focus { border: 2px solid #649e7a; }
QPushButton#link { background: transparent; border-color: transparent; padding-left: 2px; padding-right: 2px; }
QPushButton#link:hover { border-color: #d5dfd6; background: #e9eee8; }
QPushButton#link:focus { border-color: #50846a; }
QPushButton#link:disabled { color: #869088; }
QComboBox, QLineEdit { background: #ffffff; color: #222c25; font-size: 13px;
    min-height: 29px; padding: 1px 7px; border: 1px solid #ccd6ce; border-radius: 5px; }
QComboBox QAbstractItemView { background: #ffffff; color: #222c25;
    selection-color: #17271e; selection-background-color: #e2eee5; }
"""


def label(text, role=''):
    widget = QLabel(text)
    widget.setProperty('role', role)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    return widget


def button(text, name=''):
    widget = QPushButton(text)
    widget.setObjectName(name)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    return widget


def rule():
    widget = QFrame()
    widget.setObjectName('rule')
    widget.setFixedHeight(1)
    return widget


def app_icon():
    graphic = QPixmap(128, 128)
    graphic.fill(Qt.GlobalColor.transparent)
    painter = QPainter(graphic)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor('#1b2c22'))
    painter.drawRoundedRect(QRectF(1, 1, 126, 126), 17, 17)
    for row in range(3):
        for col in range(3):
            color = '#47604f' if (row + col) % 2 else '#2b4032'
            painter.fillRect(19 + col * 30, 19 + row * 30, 30, 30, QColor(color))
    draw_arrow(painter, QPointF(34, 94), QPointF(95, 33), 54, '#c8f2cc')
    painter.end()
    return QIcon(graphic)


class ColorMark(QWidget):
    def __init__(self, color, arrow=False):
        super().__init__()
        self.color = color
        self.arrow = arrow
        self.setFixedSize(23 if arrow else 12, 18 if arrow else 12)

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.arrow:
            draw_arrow(painter, QPointF(2, 15), QPointF(20, 4), 21, self.color)
        else:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(self.color))
            painter.drawEllipse(QRectF(2, 2, 8, 8))


class ControlWindow(QWidget):
    closing = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName('control')
        self.setWindowTitle('ChessVision')
        self.setWindowIcon(app_icon())
        self.setFixedWidth(418)
        self.setStyleSheet(STYLE)

        root = QVBoxLayout(self)
        root.setContentsMargins(23, 21, 23, 17)
        root.setSpacing(14)
        heading = QHBoxLayout()
        heading.setSpacing(12)
        mark = QLabel()
        mark.setPixmap(self.windowIcon().pixmap(QSize(49, 49)))
        heading.addWidget(mark)
        captions = QVBoxLayout()
        captions.setSpacing(0)
        captions.addWidget(label('ChessVision', 'title'))
        captions.addWidget(label('Live board analysis with Stockfish', 'muted'))
        heading.addLayout(captions)
        heading.addStretch()
        root.addLayout(heading)

        paper = QFrame()
        paper.setObjectName('paper')
        card = QVBoxLayout(paper)
        card.setContentsMargins(15, 13, 15, 10)
        card.setSpacing(7)
        title_line = QHBoxLayout()
        title_line.addWidget(label('Candidate moves', 'section'))
        title_line.addStretch()
        evaluation = label('White eval.', 'muted')
        evaluation.setToolTip('Evaluation in pawns from White’s perspective. M indicates mate.')
        title_line.addWidget(evaluation)
        card.addLayout(title_line)
        self.moves = []
        self.move_badges = []
        for index, color in enumerate(RANK_COLORS):
            card.addWidget(rule())
            row = QHBoxLayout()
            row.setSpacing(7)
            mark = ColorMark(color, arrow=True)
            row.addWidget(mark)
            rank = label(('Best', 'Second', 'Third')[index], 'muted')
            self.move_badges.append((mark, rank))
            rank.setFixedWidth(73)
            row.addWidget(rank)
            notation = label('—', 'notation')
            row.addWidget(notation, 1)
            score = label('—', 'notation')
            score.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            row.addWidget(score)
            self.moves.append((notation, score))
            card.addLayout(row)
            card.addSpacing(2)
        root.addWidget(paper)

        monitor = QVBoxLayout()
        monitor.setSpacing(4)
        status_row = QHBoxLayout()
        status_row.setSpacing(5)
        self.light = ColorMark('#87928a')
        self.state = label('Ready', 'section')
        status_row.addWidget(self.light)
        status_row.addWidget(self.state, 1)
        monitor.addLayout(status_row)
        self.detail = label('Open a chessboard, then start analysis.', 'muted')
        self.detail.setWordWrap(True)
        self.detail.setMinimumHeight(34)
        self.detail.setAlignment(Qt.AlignmentFlag.AlignTop)
        monitor.addWidget(self.detail)
        self.screen_settings = button('Open screen recording settings', 'link')
        self.screen_settings.hide()
        monitor.addWidget(self.screen_settings, alignment=Qt.AlignmentFlag.AlignLeft)
        root.addLayout(monitor)

        self.toggle = button('Start analysis', 'primary')
        root.addWidget(self.toggle)
        footer = QHBoxLayout()
        self.settings = button('Board settings', 'link')
        self.settings.setCheckable(True)
        self.demo = button('Open demo board', 'link')
        footer.addWidget(self.settings)
        footer.addStretch()
        self.eval_toggle = button('Eval bar', 'link')
        self.eval_toggle.setCheckable(True)
        self.eval_toggle.setToolTip('Show the floating evaluation bar')
        self.eval_toggle.setAccessibleName('Evaluation bar')
        self.eval_toggle.setStyleSheet('QPushButton:checked { background: #dcebe0; border: 1px solid #8aab94; }')
        footer.addWidget(self.eval_toggle)
        footer.addWidget(self.demo)
        root.addLayout(footer)

        self.options = QWidget()
        form = QGridLayout(self.options)
        form.setContentsMargins(0, 0, 0, 0)
        form.setHorizontalSpacing(9)
        form.setVerticalSpacing(7)
        self.orientation = QComboBox()
        for text, data in (('Auto', None), ('White at bottom', False), ('Black at bottom', True)):
            self.orientation.addItem(text, data)
        self.turn = QComboBox()
        for text, data in (('Auto', None), ('White', chess.WHITE), ('Black', chess.BLACK)):
            self.turn.addItem(text, data)
        self.fen = QLineEdit()
        self.fen.setPlaceholderText('Optional full FEN')
        self.fen.setClearButtonEnabled(True)
        self.fen.setToolTip('A full FEN includes whose turn it is, castling rights, and en passant.')
        for row, (title, control) in enumerate((('Orientation', self.orientation), ('Side to move', self.turn),
                                                ('Position FEN', self.fen))):
            field = label(title)
            field.setBuddy(control)
            control.setAccessibleName(title)
            form.addWidget(field, row, 0)
            form.addWidget(control, row, 1, 1, 2)
        self.pick = button('Select board area')
        self.clear_area = button('Use auto-detect')
        self.clear_area.setEnabled(False)
        form.addWidget(self.pick, 3, 1)
        form.addWidget(self.clear_area, 3, 2)
        self.options.hide()
        self.settings.toggled.connect(self._show_settings)
        root.addWidget(self.options)
        self.adjustSize()

    def _show_settings(self, visible):
        self.options.setVisible(visible)
        self.settings.setText('Hide board settings' if visible else 'Board settings')
        self.layout().activate()
        self.resize(self.width(), self.sizeHint().height())

    def display(self, state, detail, lines=(), color='#87928a'):
        self.state.setText(state)
        self.detail.setText(detail)
        self.light.color = color
        self.light.update()
        for index, (notation, score) in enumerate(self.moves):
            mark, rank = self.move_badges[index]
            grade = (lines[index].grade if index < len(lines) else None) or RANK_GRADES[index]
            mark.color = grade.color
            mark.update()
            rank.setText(f'{index + 1}. {grade.label}' if index < len(lines) else ('Best', 'Second', 'Third')[index])
            notation.setText(lines[index].display_notation if index < len(lines) else '—')
            score.setText(lines[index].score if index < len(lines) else '—')

    def closeEvent(self, event):
        self.closing.emit()
        event.accept()


class EvaluationBar(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setWindowTitle('ChessVision Evaluation')
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        if sys.platform == 'darwin':
            self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.resize(60, 302)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip('Drag to move. Positive scores favor White. M indicates mate.')
        self.score_text = '—'
        self.white_fraction = .5
        self.flipped = False
        self.drag_offset = None

    def set_evaluation(self, text='—', centipawns=None, flipped=False):
        fraction = .5 if centipawns is None else .5 + .5 * tanh(centipawns / 450)
        if (text, fraction, flipped) != (self.score_text, self.white_fraction, self.flipped):
            self.score_text, self.white_fraction, self.flipped = text, fraction, flipped
            self.setAccessibleName(f'Evaluation from White’s perspective: {text}')
            self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self.keep_above_game()

    def keep_above_game(self):
        if self.isVisible() and sys.platform == 'darwin' and QGuiApplication.platformName() == 'cocoa':
            from .mac_capture import present_overlay
            present_overlay(self)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_offset = event.globalPosition().toPoint() - self.pos()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.drag_offset is not None:
            self.move(event.globalPosition().toPoint() - self.drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_offset = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            event.accept()

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width, height = self.width(), self.height()
        meter = QRectF(1, 1, width - 2, height - 2)
        light, dark = QColor('#f2efe5'), QColor('#38383b')
        split = meter.top() + meter.height() * (self.white_fraction if self.flipped else 1 - self.white_fraction)
        outline = QPainterPath()
        outline.addRoundedRect(meter, 10, 10)
        painter.fillPath(outline, light if self.flipped else dark)
        painter.save()
        painter.setClipPath(outline)
        painter.fillRect(QRectF(meter.left(), split, meter.width(), meter.bottom() - split),
                         dark if self.flipped else light)
        painter.restore()
        painter.strokePath(outline, QPen(QColor('#626266'), 1))

        top, bottom = ('W', 'B') if self.flipped else ('B', 'W')
        for side, y in ((top, 12), (bottom, height - 12)):
            on_white = y < split if self.flipped else y >= split
            painter.setPen(dark if on_white else light)
            painter.drawText(QRectF(0, y - 8, width, 16), Qt.AlignmentFlag.AlignCenter, side)

        score_y = max(33, min(height - 33, split))
        pill = QRectF(6, score_y - 10, width - 12, 20)
        painter.setPen(QPen(QColor('#79797b'), 1))
        painter.setBrush(QColor('#252527'))
        painter.drawRoundedRect(pill, 7, 7)
        painter.setPen(light)
        painter.drawText(pill, Qt.AlignmentFlag.AlignCenter, self.score_text)


class ArrowOverlay(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        if sys.platform == 'darwin':
            self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.moves = ()
        self.flipped = False
        self.choices_only = False
        self.colors = ()

    def present(self, geometry, lines, flipped, choices_only=False):
        if not lines:
            self.hide()
            return
        moves = tuple(line.move for line in lines)
        colors = tuple((line.grade or RANK_GRADES[i]).color for i, line in enumerate(lines))
        requires_repaint = (self.moves != moves or self.flipped != flipped
                            or self.choices_only != choices_only or self.colors != colors)
        self.colors = colors
        self.choices_only = choices_only
        self.moves, self.flipped = moves, flipped
        screen = QGuiApplication.screenAt(geometry.center())
        if screen is not None and screen != self.screen():
            self.setScreen(screen)
        if self.geometry() != geometry:
            self.setGeometry(geometry)
            requires_repaint = True
        if not self.isVisible():
            self.show()
        if sys.platform == 'darwin' and QGuiApplication.platformName() == 'cocoa':
            from .mac_capture import present_overlay
            present_overlay(self)
        if requires_repaint:
            self.update()

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        if self.choices_only:
            draw_promotion_hints(painter, list(enumerate(self.moves)), self.width(), self.height(), self.flipped, self.colors)
        else:
            draw_moves(painter, self.moves, self.width(), self.height(), self.flipped, self.colors)


class AreaPicker(QWidget):
    selected = Signal(str, object)
    cancelled = Signal()

    def __init__(self, screen):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.name = screen_key(screen)
        self.setScreen(screen)
        self.setGeometry(screen.geometry())
        self.start = None
        self.end = None

    def _selection(self):
        if self.start is None:
            return QRect()
        dx, dy = self.end.x() - self.start.x(), self.end.y() - self.start.y()
        side = min(abs(dx), abs(dy))
        x = self.start.x() - side if dx < 0 else self.start.x()
        y = self.start.y() - side if dy < 0 else self.start.y()
        return QRect(x, y, side, side)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            self.cancelled.emit()
        elif event.button() == Qt.MouseButton.LeftButton:
            self.start = self.end = event.position().toPoint()
            self.update()

    def mouseMoveEvent(self, event):
        if self.start is not None:
            self.end = event.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, event):
        if self.start is None:
            return
        self.end = event.position().toPoint()
        rect = self._selection().intersected(self.rect())
        if rect.width() >= 100 and rect.isValid():
            self.selected.emit(self.name, (rect.x() / self.width(), rect.y() / self.height(),
                                           rect.width() / self.width()))
        else:
            self.start = None
            self.update()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(15, 26, 20, 60))
        rect = self._selection()
        if not rect.isNull():
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            painter.fillRect(rect, Qt.GlobalColor.transparent)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            painter.setPen(QPen(QColor('#cafcd4'), 2))
            painter.drawRect(rect.adjusted(0, 0, -1, -1))
        message = QRect(20, 22, min(502, self.width() - 40), 48)
        painter.fillRect(message, QColor('#1b2c22'))
        painter.setPen(QColor('#ffffff'))
        painter.drawText(message, Qt.AlignmentFlag.AlignCenter, 'Drag across the board’s outer corners  •  Esc to cancel')


class DemoBoard(QWidget):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.board = chess.Board()
        self.flipped = False
        self.selected = None
        self.setMinimumSize(220, 220)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAccessibleName('Interactive chess demo board')

    def board_rect(self):
        side = min(self.width(), self.height())
        return QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)

    def paintEvent(self, _):
        area = self.board_rect()
        side = area.width() / 8
        painter = QPainter(self)
        for square in chess.SQUARES:
            row, col = square_to_cell(square, self.flipped)
            cell = QRectF(area.x() + col * side, area.y() + row * side, side, side)
            shade = '#ede9cc' if (row + col) % 2 == 0 else '#73906c'
            if square == self.selected:
                shade = '#a3a742'
            painter.fillRect(cell, QColor(shade))
            piece = self.board.piece_at(square)
            if piece:
                piece_art(piece.symbol()).render(painter, cell)

    def mousePressEvent(self, event):
        area = self.board_rect()
        if event.button() != Qt.MouseButton.LeftButton or not area.contains(event.position()):
            return
        square = cell_to_square(min(7, int((event.position().y() - area.y()) * 8 / area.height())),
                                min(7, int((event.position().x() - area.x()) * 8 / area.width())), self.flipped)
        piece = self.board.piece_at(square)
        if piece is not None and piece.color == self.board.turn:
            self.selected = None if self.selected == square else square
        elif self.selected is not None:
            move = chess.Move(self.selected, square)
            if move not in self.board.legal_moves:
                move = chess.Move(self.selected, square, promotion=chess.QUEEN)
            if move in self.board.legal_moves:
                self.board.push(move)
                self.changed.emit()
            self.selected = None
        self.update()


class DemoWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName('demo')
        self.setWindowTitle('ChessVision · Demo board')
        self.setWindowIcon(app_icon())
        self.setStyleSheet(STYLE)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 14)
        self.board = DemoBoard()
        bar = QHBoxLayout()
        self.turn = label('White to move', 'section')
        bar.addWidget(self.turn, 1)
        flip = button('Flip')
        reset = button('Reset')
        flip.clicked.connect(self.flip)
        reset.clicked.connect(self.reset)
        bar.addWidget(flip)
        bar.addWidget(reset)
        layout.addLayout(bar)
        layout.addWidget(self.board, 1)
        self.board.changed.connect(self._update_turn)
        self.resize(526, 572)

    def _update_turn(self):
        self.turn.setText('White to move' if self.board.board.turn else 'Black to move')

    def flip(self):
        self.board.flipped = not self.board.flipped
        self.board.update()

    def reset(self):
        self.board.board.reset()
        self.board.selected = None
        self._update_turn()
        self.board.update()
