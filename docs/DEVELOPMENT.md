# Development

## Requirements

Use Python 3.12, macOS 14 or later, the Xcode Command Line Tools, and a compatible Stockfish executable. The current downloadable app targets Apple silicon. The source includes Windows capture code, while this release provides a macOS app bundle.

Install Xcode Command Line Tools with `xcode-select --install` if needed. Download Stockfish from its official download page and extract it.

```sh
git clone https://github.com/jeremilie/ChessVision.git
cd ChessVision
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
export STOCKFISH_PATH="/absolute/path/to/stockfish"
chmod +x "$STOCKFISH_PATH"
MACOSX_DEPLOYMENT_TARGET=14.0 xcrun clang -fobjc-arc -dynamiclib -O2 \
  -framework AppKit -framework ScreenCaptureKit -framework CoreGraphics \
  native/macos_capture.m -o native/libChessVisionCapture.dylib
.venv/bin/python -m chessvision
```

When running from source, macOS may associate screen recording access with the terminal or Python host. Check System Settings if capture is unavailable.

## Tests

```sh
QT_QPA_PLATFORM=offscreen CHESSVISION_TEST_ENGINE="$STOCKFISH_PATH" \
  .venv/bin/python -m unittest discover -s tests -v
```

The tests cover position tracking, black orientation, midgame detection, promotion hints, recommendation grades, capture coordination, and the evaluation bar. Stockfish integration tests require `CHESSVISION_TEST_ENGINE`. Offscreen tests should be supplemented with live capture checks when changing native overlay behavior.

## Build a macOS app

Compile the native library with the command above, then install PyInstaller and build on Apple silicon.

```sh
.venv/bin/python -m pip install pyinstaller
CHESSVISION_STOCKFISH="$STOCKFISH_PATH" \
  .venv/bin/python -m PyInstaller --noconfirm launcher/ChessVision.spec
codesign --verify --deep --strict dist/ChessVision.app
ditto -c -k --norsrc --keepParent dist/ChessVision.app ChessVision-macOS-Apple-Silicon.zip
```

The app includes Python dependencies and the selected Stockfish binary. Include the engine license and corresponding source information when distributing a build. The spec collects Stockfish notices from the directory containing the engine. It can also bundle an LGPL text using the `CHESSVISION_LGPL` environment variable.

## How it works

1. The capture layer obtains screen pixels and maps physical pixels to Qt screen coordinates. On macOS, a native ScreenCaptureKit bridge excludes ChessVision windows from capture.
2. OpenCV locates a board and extracts square and piece features. BoardSession waits for stable observations.
3. The position tracker reconstructs pieces and follows legal moves, using board settings and optional FEN input to resolve missing information.
4. Stockfish runs a time-bounded MultiPV search for up to three legal candidate moves. Early results can appear before the search finishes.
5. Qt paints move arrows in a transparent window that passes mouse input through to the game. A separate draggable window displays the evaluation.

| Path | Responsibility |
| --- | --- |
| `chessvision/app.py` | Capture, recognition, analysis, and UI coordination |
| `chessvision/views.py` | Control panel, arrows, evaluation bar, demo board, and area selection |
| `chessvision/vision.py` | Board location and square recognition |
| `chessvision/position.py` | Chess state reconstruction and legal move tracking |
| `chessvision/session.py` | Stable frame handling |
| `chessvision/engine.py` | Stockfish process and MultiPV results |
| `chessvision/grading.py` | Local move classification heuristics |
| `native/macos_capture.m` | macOS capture and native overlay behavior |
| `tests/` | Regression tests and recognition fixture |

## Contributing

Describe a reproducible problem in an issue or explain the intended change in a pull request. Keep changes focused, include relevant verification, and test capture or overlay changes on a real display. Follow the existing Python style and preserve supported board settings.
