"""Puts web/ on the import path, so that a test can import the app's driver."""
import sys
from pathlib import Path

WEB = str(Path(__file__).resolve().parents[1] / "web")
if WEB not in sys.path:
    sys.path.insert(0, WEB)
