# User guide

ChessVision reads a visible 2D chessboard, analyzes it with Stockfish, and draws click-through arrows on the original board. The Apple silicon build includes Python, Qt, OpenCV, and Stockfish. It requires macOS 14 Sonoma or later.

## Start analysis

1. Unzip the download and open **ChessVision.app**. You can move it to Applications before launching it.
2. Open a flat chessboard in a browser or desktop app. For a first try, choose **Open demo board**.
3. Click **Start analysis**. If macOS asks for permission, allow ChessVision in **System Settings → Privacy & Security → Screen & System Audio Recording**, then quit and reopen ChessVision. Click **Start analysis** again.
4. The panel lists the moves in engine rank order. Dark green marks Best, bright green marks Excellent or Good, dark blue marks Great, and light blue marks Brilliant. An unclassified second move is gray and an unclassified third move is orange. ChessVision shows a quick first ranking while Stockfish finishes its search. The arrows can change as the ranking settles. They update as you move pieces, including when the chess window is in macOS full screen. **Stop analysis** clears the arrows and stops capture when the eval bar is off. For a promotion, the board and candidate list name the piece to select. Match the label color to the arrow.

5. Click **Eval bar** to show or hide the floating evaluation bar. Turning the bar on starts scoring the visible board, even with arrows off. Use **Show arrows** or **Hide arrows** independently while the bar is on. Turn both off to stop capture. Drag the bar to move it. The light and dark sections grow as White or Black gains an advantage. Positive scores favor White, negative scores favor Black, and M indicates a forced mate. The bar shows a dash while it waits for a current evaluation.

Frames are processed in memory on your Mac. ChessVision's panel and arrow overlay are excluded from its screen capture. Its demo board stays visible to the detector. If the system blocks the first launch, use **Open Anyway** under **System Settings → Privacy & Security** for this locally signed build.

## Move colors

ChessVision grades each engine line locally from the perspective of the side to move. Dark blue replaces dark green when the top move holds at least a roughly balanced position and has a clear advantage over the runner-up (18 percentage points of expected score). Light blue takes priority when a sound top or nearly equal move offers a knight, bishop, rook, or queen and the engine line shows an accepted sacrifice with a material deficit of at least two pawns through the next continuation. A forced single legal reply keeps the Best color.

Excellent and Good indicate alternatives close to the top move in both evaluation and expected score. The cutoffs are 30 centipawns and 3.5 percentage points for Excellent, or 85 centipawns and 9 percentage points for Good. Preliminary grades may change while Stockfish refines its search.

## Board settings

- **Starting position.** ChessVision can learn the piece style from the starting layout or just after White’s first move, with either color at the bottom. It follows legal moves and keeps track of the turn, castling, en passant, and promotions. If orientation is uncertain, choose which side is at the bottom.
- **Position in progress.** Start analysis with the board visible, including in an endgame. ChessVision reads the pieces, coordinates and last-move highlights when available. Without coordinates it estimates the orientation. Without a turn clue it starts with the bottom side to move and checks that assumption against the next observed move. The panel labels estimates. You can correct them in **Board settings**. A full **Position FEN** supplies exact castling and en passant rights when the move history is unavailable.
- **Select board area.** If ChessVision picks the wrong board or struggles with the square colors, drag between opposite outer corners of the board. This selection stays fixed. Choose **Use auto-detect** to resume tracking window movement.
- **If position tracking is lost.** Reveal the whole board and wait for the next stable frame. If you skipped several moves or jumped to another position, restart with its FEN or return to the initial layout.

Keep a flat, axis-aligned 8×8 board fully visible on one display. 3D boards, heavily textured themes, protected surfaces, and partial occlusion can interfere with recognition.

## Troubleshooting

| Symptom | What to try |
| --- | --- |
| macOS asks for screen recording permission | Enable ChessVision in System Settings → Privacy & Security → Screen & System Audio Recording. Quit and reopen the installed app. |
| Permission is enabled but capture fails | Keep one installed copy in Applications and reopen that copy. Check that the displayed permission entry corresponds to it. |
| Arrows or score stay blank | Keep the whole board visible. Wait for a stable position, then try Select board area. Check the status message in the control panel. |
| A midgame position has the wrong turn | Set the side to move in Board settings. Supply a full FEN when castling or en passant rights need to be exact. |
| A flipped board is misread | Set Black at bottom or White at bottom in Board settings. |
| The bar appears but has no number | Enable Eval bar to start scoring. A dash means there is no current evaluation yet. Confirm the board is detected and Stockfish can run. |
| Board moves after manual selection | Choose Use auto-detect, or select the new board area. |
| Fullscreen view fails to track | Keep the entire board visible on one display and check screen recording access. |
| A theme is difficult to recognize | Use a flat 2D board with clear piece silhouettes and square colors. |

## What the evaluation means

A positive value favors White and a negative value favors Black, regardless of which side you play. A value of +1.00 is an engine advantage of about one pawn. M indicates a forced mate. The colored split follows the score using a smooth nonlinear scale, so its position is an advantage indicator rather than a calibrated winning probability.

## Reporting a problem

Open a GitHub issue with the app version, macOS version, browser or chess app, board theme, orientation, and steps to reproduce. Include the visible status message and a position FEN if possible. Crop screenshots to the board and app before sharing them.
