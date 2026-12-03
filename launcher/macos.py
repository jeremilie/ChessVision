"""Finder entry point for the ChessVision macOS app."""
import logging
from pathlib import Path

from chessvision.app import main

log_dir = Path.home() / 'Library' / 'Logs' / 'ChessVision'
try:
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=log_dir / 'chessvision.log', encoding='utf-8', level=logging.WARNING)
except OSError:
    pass

raise SystemExit(main())
