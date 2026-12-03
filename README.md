# ChessVision

A macOS chess analysis assistant that reads a visible chessboard, suggests moves with Stockfish, and draws arrows over the board. Built with Python, OpenCV, PySide6, and Stockfish.

**Current release — 1.0.10 · Apple silicon · macOS 14 Sonoma or later**

[Download the Mac app](https://github.com/jeremilie/ChessVision/releases/latest) · [Installation tutorial](docs/INSTALLATION.md) · [User guide](docs/USER_GUIDE.md) · [Development guide](docs/DEVELOPMENT.md)

## Features

- Screen capture and chessboard recognition across browser and desktop chessboards.
- Up to three ranked Stockfish recommendations, updated when the position changes.
- Transparent move arrows that let mouse clicks reach the game.
- White and Black orientations, board relocation, and macOS fullscreen overlay support.
- Promotion hints naming the recommended queen, rook, bishop, or knight.
- A draggable evaluation bar with a numeric score and light/dark advantage display.
- Independent arrow and evaluation controls, plus a demo board and manual board selection.
- Recognition of positions already in progress, with orientation, turn, and FEN overrides.

Recognition depends on the board theme and visibility. Keep a flat, axis-aligned 8×8 board fully visible on one display. When a screenshot leaves the turn or move history uncertain, use Board settings to supply those details.

## Download and play

1. Open the [latest release](https://github.com/jeremilie/ChessVision/releases/latest).
2. Under **Assets**, download `ChessVision-1.0.10-macOS-Apple-Silicon.zip`.
3. Extract it and move **ChessVision.app** into **Applications**.
4. Open the app and enable screen recording access when requested. Quit and reopen ChessVision after granting access.
5. Open a board, then select **Start analysis** for arrows or **Eval bar** for live scoring.

The app download includes its runtime and Stockfish. See the [installation tutorial](docs/INSTALLATION.md) for permission setup and first-launch help.

Use ChessVision for bot practice, analysis, and settings where engine assistance is allowed. Follow the rules of the service or event you use.

## Arrow colors

| Classification | Color |
| --- | --- |
| Best | Dark green |
| Excellent / Good | Bright green |
| Great | Dark blue |
| Brilliant | Light blue |
| Second, without another classification | Gray |
| Third, without another classification | Orange |

Great and Brilliant can override the top move's dark green. Classifications are local heuristics based on Stockfish analysis. Their definitions and thresholds are in the [user guide](docs/USER_GUIDE.md).

## Evaluation bar

Enable **Eval bar** to start scoring the visible board. **Show arrows** and **Hide arrows** control arrows while the bar is active. Turn both off to stop capture. Drag the bar to position it.

Positive scores favor White, negative scores favor Black, and M indicates mate. The light and dark sections grow with the engine's assessment. A dash indicates that the app is waiting for a current evaluation.

## Privacy and requirements

Screen frames are processed in memory on your Mac. The application uses a local Stockfish process. Its control panel and overlays are excluded from macOS capture. Diagnostic warnings can be written to `~/Library/Logs/ChessVision/chessvision.log`.

The provided app targets Apple silicon on macOS 14 or later. Source development uses Python 3.12 and the pinned dependencies in `requirements.txt`. For setup, native compilation, tests, and packaging, follow the [development guide](docs/DEVELOPMENT.md).

## License and acknowledgments

This repository includes the GNU GPL v3 license in [LICENSE](LICENSE). Third-party components retain their own licenses and attributions. Stockfish and python-chess use GPL terms. Qt for Python and Shiboken are dynamically linked under LGPL terms. See [third-party notices](THIRD_PARTY_NOTICES.md) and the notices bundled in the Mac app.

ChessVision is an independent project. The chess websites whose boards it can recognize are separate services.
