"""Coordinate capture, computer vision, Stockfish and the desktop overlay."""
import logging
import sys
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from threading import Event

import chess
import numpy as np
from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QCursor, QDesktopServices
from PySide6.QtWidgets import QApplication, QFileDialog

from .art import standard_templates
from .capture import CAPTURE_PENDING, capture, ensure_screen_access, pointer_down, reset_capture, screen_key
from .engine import Engine, find_engine
from .session import BoardSession
from .views import AreaPicker, ArrowOverlay, ControlWindow, DemoWindow, EvaluationBar

LOG = logging.getLogger(__name__)


@dataclass
class EngineJob:
    generation: int
    key: tuple
    preview: Future
    result: Future
    cancelled: Event


class ChessVision:
    def __init__(self, app):
        self.app = app
        self.window = ControlWindow()
        self.overlay = ArrowOverlay()
        self.eval_bar = EvaluationBar()
        self.eval_only = False
        self.eval_bar_placed = False
        self.window.eval_toggle.toggled.connect(self._toggle_eval_bar)
        self.app.applicationStateChanged.connect(self._raise_eval_bar)
        self.demo = None
        self.pickers = []
        self.pinned = None
        self.learned = None
        self.templates = standard_templates()
        self.vision_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='board')
        self.engine_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='stockfish')
        self.engine = Engine(find_engine())
        self.scan_job = None
        self.engine_job = None
        self.session = None
        self.confirmed = None
        self.cached = None
        self.generation = 0
        self.preferred = None
        self.pending_display = None
        self.monitor_index = 0
        self.unresolved_scans = 0
        self.last_capture = 0
        self.tick_number = 0
        self.timer = QTimer(self.window)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._tick)
        self.window.toggle.clicked.connect(self._toggle)
        self.window.demo.clicked.connect(self._demo_board)
        self.window.pick.clicked.connect(self._select_area)
        self.window.clear_area.clicked.connect(self._clear_area)
        self.window.screen_settings.clicked.connect(self._screen_settings)
        self.window.orientation.currentIndexChanged.connect(self._reconfigure)
        self.window.turn.currentIndexChanged.connect(self._reconfigure)
        self.window.fen.editingFinished.connect(self._reconfigure)
        self.window.closing.connect(self._close_window)
        self.app.aboutToQuit.connect(self._shutdown)

    def show(self):
        screen = self.app.primaryScreen()
        if screen:
            usable = screen.availableGeometry()
            self.window.move(usable.right() - self.window.width() - 28, usable.top() + 48)
        self.window.show()

    def _toggle_eval_bar(self, enabled):
        if enabled and not self.eval_bar_placed:
            screen = self.window.screen()
            if self.confirmed is not None:
                screen = self.app.screenAt(self.confirmed[2].center()) or screen
            if screen is not None:
                desktop = screen.availableGeometry()
                self.eval_bar.move(desktop.left() + 12, desktop.center().y() - self.eval_bar.height() // 2)
            self.eval_bar_placed = True
        self.eval_bar.setVisible(enabled)
        if enabled and self.confirmed is not None:
            self._present()
        elif enabled and self.session is None:
            self._begin_analysis(eval_only=True)
            if self.session is None:
                self.window.eval_toggle.setChecked(False)
        elif not enabled and self.eval_only:
            self._stop()
        self._update_analysis_button()

    def _update_analysis_button(self):
        if self.session and self.window.eval_toggle.isChecked():
            text = 'Show arrows' if self.eval_only else 'Hide arrows'
        else:
            text = 'Stop analysis' if self.session else 'Start analysis'
        self.window.toggle.setText(text)

    def _raise_eval_bar(self, _):
        self.eval_bar.keep_above_game()

    def _start(self, eval_only=False):
        fen = self.window.fen.text().strip()
        if fen:
            try:
                if len(fen.split()) != 6 or not chess.Board(fen).is_valid():
                    raise ValueError('Enter all six FEN fields for a legal standard chess position.')
            except ValueError:
                self.window.display('Check the FEN', 'Enter all six FEN fields for a legal standard chess position.',
                                    color='#bf6940')
                return
        self.generation += 1
        self.session = BoardSession(self.templates, self.window.orientation.currentData(),
                                    self.window.turn.currentData(), fen, self.pinned, self.learned)
        self.confirmed = self.cached = None
        self.preferred = None
        self.pending_display = None
        self.unresolved_scans = 0
        self.tick_number = self.last_capture = 0
        self.eval_bar.set_evaluation()
        self.eval_only = eval_only
        self._update_analysis_button()
        self.window.screen_settings.hide()
        self.window.display('Searching for a board', 'Keep the whole board visible on one display.',
                            color='#bd8537')
        self.overlay.hide()
        self.timer.start()

    def _stop(self):
        if self.engine_job:
            self.engine_job.cancelled.set()
        self.generation += 1
        self.session = None
        self.confirmed = self.cached = None
        self.timer.stop()
        self.eval_only = False
        reset_capture()
        self.pending_display = None
        self.overlay.hide()
        self.eval_bar.set_evaluation()
        self.window.toggle.setText('Start analysis')
        self.window.display('Ready', 'Open a chessboard, then start analysis.')

    def _toggle(self):
        if self.session:
            if self.eval_only or self.window.eval_toggle.isChecked():
                self.eval_only = not self.eval_only
                self._update_analysis_button()
                if self.eval_only:
                    self.overlay.hide()
                self._present()
            else:
                self._stop()
            return
        self._begin_analysis()

    def _begin_analysis(self, eval_only=False):
        try:
            if not ensure_screen_access():
                self.window.display('Screen recording permission required',
                                    'Allow ChessVision in Screen & System Audio Recording, then reopen it.',
                                    color='#bf6940')
                self.window.screen_settings.show()
                return
        except OSError:
            LOG.exception('Unable to load macOS capture bridge')
            self.window.display('Screen capture unavailable', 'Reopen ChessVision from the extracted app.',
                                color='#bf6940')
            return
        if not self.engine.path:
            path, _ = QFileDialog.getOpenFileName(self.window, 'Locate Stockfish', '', 'Programs (*.exe);;All files (*)')
            if not path:
                self.window.display('Stockfish needed', 'Place Stockfish in the engine folder or select it when starting.')
                return
            self.engine.path = path
        self._start(eval_only)

    def _screen_settings(self):
        QDesktopServices.openUrl(QUrl('x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture'))

    def _reconfigure(self):
        if self.session:
            eval_only = self.eval_only
            self._stop()
            self._start(eval_only)

    def _select_area(self):
        self._selection_eval_only = self.eval_only
        self._resume_after_selection = self.session is not None
        if self._resume_after_selection:
            self._stop()
        self.pickers = [AreaPicker(screen) for screen in self.app.screens()]
        for picker in self.pickers:
            picker.selected.connect(self._finish_selection)
            picker.cancelled.connect(self._finish_selection)
            picker.show()
        if self.pickers:
            under_pointer = self.app.screenAt(QCursor.pos())
            active = next((picker for picker in self.pickers if under_pointer and picker.name == screen_key(under_pointer)),
                          self.pickers[0])
            active.raise_()
            active.activateWindow()

    def _finish_selection(self, name=None, ratios=None):
        for picker in self.pickers:
            picker.close()
            picker.deleteLater()
        self.pickers.clear()
        if name is not None:
            self.pinned = (name, ratios)
            self.window.clear_area.setEnabled(True)
        if self._resume_after_selection:
            self._start(self._selection_eval_only)
        elif self.pinned:
            self.window.display('Board area selected', 'Start analysis with the board in the selected area.')

    def _clear_area(self):
        self.pinned = None
        self.window.clear_area.setEnabled(False)
        if self.session:
            self._reconfigure()
        else:
            self.window.display('Ready', 'Open a chessboard, then start analysis.')

    def _demo_board(self):
        if self.demo is None:
            self.demo = DemoWindow()
            screen = self.window.screen()
            usable = screen.availableGeometry()
            x = max(usable.left() + 10, self.window.x() - self.demo.width() - 20)
            y = max(usable.top() + 28, min(self.window.y(), usable.bottom() - 420))
            self.demo.resize(min(self.demo.width(), usable.width() - 26),
                             min(self.demo.height(), usable.height() - 55))
            self.demo.move(x, y)
        self.demo.show()
        self.demo.raise_()
        self.demo.activateWindow()

    def _take_frame(self):
        screens = self.app.screens()
        if not screens:
            return None
        target = self.pinned[0] if self.pinned else self.pending_display or self.preferred
        monitor = next((item for item in screens if screen_key(item) == target), None)
        if monitor is None:
            if self.pinned:
                return None
            monitor = screens[self.monitor_index % len(screens)]
            self.monitor_index += 1
        frame = capture(monitor, self.demo)
        self.pending_display = screen_key(monitor) if frame is CAPTURE_PENDING else None
        if frame is CAPTURE_PENDING:
            return CAPTURE_PENDING
        if frame is None:
            return None
        # ScreenCaptureKit already excludes this app, including windows on other Spaces.
        if (self.app.platformName() != 'cocoa' and self.window.isVisible()
                and not self.window.isMinimized()):
            intersection = self.window.frameGeometry().intersected(frame.geometry)
            if not intersection.isEmpty():
                height, width = frame.pixels.shape[:2]
                sx, sy = width / frame.geometry.width(), height / frame.geometry.height()
                x = round((intersection.x() - frame.geometry.x()) * sx)
                y = round((intersection.y() - frame.geometry.y()) * sy)
                right = round(x + intersection.width() * sx)
                bottom = round(y + intersection.height() * sy)
                frame.pixels[y:bottom, x:right] = np.uint8(38)
        return frame

    def _take_scan_result(self):
        if self.scan_job is None:
            return
        generation, task = self.scan_job
        if not task.done():
            return
        self.scan_job = None
        if generation != self.generation:
            return
        try:
            result = task.result()
        except Exception:
            LOG.exception('Screen analysis failed')
            self._stop()
            self.window.display('Screen analysis failed', 'Try restarting analysis after moving the board.', color='#bf6940')
            return
        if self.session.tracker.learned is not None:
            self.learned = self.session.tracker.learned
        if result.position or not result.found:
            self.unresolved_scans = 0
        else:
            self.unresolved_scans += 1
        self.preferred = result.screen if result.found and self.unresolved_scans < 8 else None
        if self.preferred is None:
            self.unresolved_scans = 0
        if not result.position:
            self.eval_bar.set_evaluation(flipped=self.eval_bar.flipped)
            self.confirmed = None
            self.overlay.hide()
            title = 'Board detected' if result.found else 'Searching for a board'
            self.window.display(title, result.message, color='#bd8537')
            return
        position = result.position
        key = (position.board.fen(en_passant='fen'), position.promotion_moves)
        if self.engine_job and self.engine_job.key != key:
            self.engine_job.cancelled.set()
        self.confirmed = (key, position, result.geometry)
        self._present()

    def _take_engine_result(self):
        if self.engine_job is None:
            return
        job = self.engine_job
        if not job.result.done():
            if job.preview.done() and not self.overlay.isVisible():
                self._present()
            return
        self.engine_job = None
        try:
            lines = job.result.result()
        except Exception:
            LOG.exception('Stockfish analysis failed')
            self.engine.close()
            if job.generation == self.generation:
                self._stop()
                self.window.display('Stockfish could not run', 'Check that the engine supports this computer.',
                                    color='#bf6940')
            return
        if job.generation == self.generation and not job.cancelled.is_set():
            self.cached = (job.key, lines)
            self._present()

    def _present(self):
        if self.confirmed is None:
            return
        key, position, geometry = self.confirmed
        turn = 'White to move' if position.board.turn else 'Black to move'
        hints = []
        if position.assumed_orientation:
            hints.append(('Black' if position.flipped else 'White') + ' at bottom')
        if position.assumed_turn:
            hints.append(turn)
        assumption = 'Estimated ' + ', '.join(hints) + '. Adjust in Board settings.' if hints else ''
        lines = None
        preview = False
        if self.cached is not None and self.cached[0] == key:
            lines = self.cached[1]
        elif (self.engine_job and self.engine_job.key == key and self.engine_job.generation == self.generation
              and not self.engine_job.cancelled.is_set() and self.engine_job.preview.done()):
            lines = self.engine_job.preview.result()
            preview = True
        if lines and lines[0].white_centipawns is not None:
            self.eval_bar.set_evaluation(lines[0].score, lines[0].white_centipawns, position.flipped)
        elif lines == () and not position.board.legal_moves:
            score = (-100000 if position.board.turn else 100000) if position.board.is_checkmate() else 0
            text = ('B won' if score < 0 else 'W won') if score else 'Draw'
            self.eval_bar.set_evaluation(text, score, position.flipped)
        else:
            self.eval_bar.set_evaluation(flipped=position.flipped)
        self.eval_bar.keep_above_game()
        if lines is not None:
            if not self.eval_only:
                self.overlay.present(geometry, lines, position.flipped, choices_only=bool(position.promotion_moves))
            if lines:
                detail = ('Pick the first-ranked promotion piece.' if position.promotion_moves
                          else assumption or ('Evaluation bar active.' if self.eval_only else
                                              'Arrows are shown on the detected board.'))
                if preview:
                    detail = 'Refining moves…' + (' ' + assumption if assumption else '')
                self.window.display(turn, detail, lines, '#258854')
            elif position.board.legal_moves:
                self.window.display('Waiting for engine moves', 'Stockfish returned no usable line.', color='#bd8537')
                self.cached = None
            else:
                result = 'Checkmate' if position.board.is_checkmate() else 'Stalemate'
                self.window.display(result, assumption or 'There are no legal moves.', color='#258854')
        else:
            self.overlay.hide()
            self.window.display('Analyzing position', turn + ' · Stockfish is comparing moves.', color='#bd8537')

    def _tick(self):
        if self.session is None:
            return
        self.tick_number += 1
        self._take_scan_result()
        self._take_engine_result()
        if self.session is None:
            return
        if pointer_down():
            self.confirmed = None
            self.overlay.hide()
            return
        if self.confirmed and self.engine_job is None:
            key, position, _ = self.confirmed
            if self.cached is None or self.cached[0] != key:
                preview, cancelled = Future(), Event()
                result = self.engine_pool.submit(self.engine.analyse, position.board, position.promotion_moves or None,
                                                 preview.set_result, cancelled)
                self.engine_job = EngineJob(self.generation, key, preview, result, cancelled)
        if self.scan_job is None and (self.pending_display is not None
                                      or self.tick_number >= self.last_capture + 2):
            self.last_capture = self.tick_number
            frame = self._take_frame()
            if frame is CAPTURE_PENDING:
                return
            if frame is not None:
                self.scan_job = (self.generation, self.vision_pool.submit(self.session.scan, frame))
            else:
                self.preferred = None
                self.eval_bar.set_evaluation(flipped=self.eval_bar.flipped)
                self.confirmed = None
                self.overlay.hide()
                self.window.display('Screen unavailable', 'Check the display connection or use auto-detect.',
                                    color='#bd8537')

    def _close_window(self):
        self._stop()
        if self.demo is not None:
            self.demo.close()
        for picker in self.pickers:
            picker.close()
        self.app.quit()

    def _shutdown(self):
        if self.engine_job:
            self.engine_job.cancelled.set()
        self.timer.stop()
        self.overlay.close()
        self.eval_bar.close()
        self.vision_pool.shutdown(wait=False, cancel_futures=True)
        self.engine_pool.submit(self.engine.close)
        self.engine_pool.shutdown(wait=False)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName('ChessVision')
    app.setApplicationDisplayName('ChessVision')
    controller = ChessVision(app)
    controller.show()
    return app.exec()
