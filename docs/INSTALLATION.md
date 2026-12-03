# Download and installation tutorial

## 1. Check your Mac

Open Apple menu → About This Mac. The downloadable app supports Apple silicon chips such as M1, M2, M3, and later, running macOS 14 Sonoma or later. Source build instructions are available in the development guide.

## 2. Download the application

Open [Releases](https://github.com/jeremilie/ChessVision/releases/latest). Expand **Assets** if needed and choose `ChessVision-1.0.10-macOS-Apple-Silicon.zip`.

The application ZIP contains the ready-to-run Mac app. For development, clone the repository or download the source archive.

## 3. Install

Double-click the ZIP in Finder. Drag the extracted **ChessVision.app** into **Applications**, then open it from Applications. For an update, quit the running app before replacing the installed copy.

This build is locally signed. If macOS blocks launch, open System Settings → Privacy & Security and use **Open Anyway** for the ChessVision download you intended to open. Administrator or organization restrictions can affect this option.

## 4. Allow screen recording

Start analysis or enable the evaluation bar. If prompted, open System Settings → Privacy & Security → Screen & System Audio Recording and enable ChessVision. Quit the app completely and reopen it from Applications.

This access lets the app read the chessboard on your display. Keep the installed copy in a consistent location so you can identify the correct entry in System Settings.

## 5. Try the demo

Select **Open demo board**, then **Start analysis**. Recommendations should appear over the board once a position is recognized. Move a piece and wait for the next stable position and analysis.

## 6. Use a website or another chess app

Open a supported flat 2D board and keep it fully visible on one display. Start ChessVision analysis, then switch back to the board. Use **Select board area** if auto-detection chooses the wrong area. Choose **Use auto-detect** when you want automatic relocation again.

For Black at the bottom or a game already in progress, check Board settings if the displayed orientation or side to move is incorrect. A complete FEN resolves move-history information that the image cannot supply.

## 7. Enable the evaluation bar

Select **Eval bar**. It starts scoring even with arrows hidden. Drag it to a convenient location. With the bar enabled, **Show arrows** and **Hide arrows** control the recommendations independently. Turn the bar and arrows off to stop analysis.

See the [user guide](USER_GUIDE.md) for score meanings, promotion hints, colors, and troubleshooting.

## Verify the download

The release includes `SHA256SUMS.txt`. In Terminal, change to the folder containing the downloaded app ZIP and checksum file, then run the following command.

```sh
shasum -a 256 -c SHA256SUMS.txt
```

Keep both release ZIP files in that folder when checking all entries, or compare the reported app ZIP hash with its matching line in the checksum file.
