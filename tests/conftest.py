"""Cross-system tests: add backend package root for `app` imports."""

import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "code" / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))