import os
from pathlib import Path

from PyInstaller.utils.hooks import copy_metadata

project = Path(SPECPATH).parent
stockfish = Path(os.environ['CHESSVISION_STOCKFISH']).resolve()
datas = [(str(project / filename), 'notices') for filename in ('LICENSE', 'README.md')]
datas.append((str(project / 'chessvision' / 'chesscom_shapes.npz'), 'chessvision'))
datas.extend((str(stockfish.parent / filename), 'notices/stockfish')
             for filename in ('Copying.txt', 'README.md', 'AUTHORS') if (stockfish.parent / filename).is_file())
for package in ('numpy', 'chess', 'opencv-python-headless', 'PySide6-Essentials', 'shiboken6'):
    datas.extend(copy_metadata(package))
if os.environ.get('CHESSVISION_LGPL'):
    datas.append((os.environ['CHESSVISION_LGPL'], 'notices'))

a = Analysis(
    [str(project / 'launcher' / 'macos.py')],
    pathex=[str(project)],
    binaries=[
        (str(project / 'native' / 'libChessVisionCapture.dylib'), 'native'),
        (str(stockfish), 'engine'),
    ],
    datas=datas,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='ChessVision',
          console=False, target_arch='arm64')
contents = COLLECT(exe, a.binaries, a.datas, name='ChessVision')
app = BUNDLE(
    contents,
    name='ChessVision.app',
    icon=str(project / 'launcher' / 'ChessVision.icns'),
    bundle_identifier='org.chessvision.desktop',
    version='1.0.10',
    info_plist={
        'CFBundleDisplayName': 'ChessVision',
        'LSMinimumSystemVersion': '14.0',
        'NSHighResolutionCapable': True,
        'NSScreenCaptureUsageDescription': 'ChessVision reads the visible chessboard to draw Stockfish move arrows.',
        'NSHumanReadableCopyright': 'ChessVision and third-party components. See bundled notices.',
    },
)
