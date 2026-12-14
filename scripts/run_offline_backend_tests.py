"""Run backend tests with isolated bootstrap storage and no local .env/real services.

Usage: code/backend/.venv/bin/python scripts/run_offline_backend_tests.py -q -rs
Individual tests may still explicitly load their own temporary .env fixtures.
"""

import os
import sys
import tempfile
from pathlib import Path


def main():
    backend = Path(__file__).resolve().parents[1] / "code" / "backend"
    os.chdir(backend)
    sys.path.insert(0, str(backend))
    for key in list(os.environ):
        if key.startswith(("OWL_", "MONGODB_", "RAG_", "DEEPSEEK_", "COMPANION_")):
            os.environ.pop(key)
    os.environ.pop("DATABASE_URL", None)

    from app.core.config import Settings

    Settings.model_config["env_file"] = None
    with tempfile.TemporaryDirectory(prefix="owl-quality-") as temporary:
        # Importing app.main constructs the default application. Isolate only that
        # bootstrap; remove overrides before fixtures test environment precedence.
        os.environ["OWL_ACCOUNT_FILE"] = str(Path(temporary) / "accounts.json")
        os.environ["OWL_LOG_FILE"] = str(Path(temporary) / "app.log")
        import app.main  # noqa: F401

        os.environ.pop("OWL_ACCOUNT_FILE")
        os.environ.pop("OWL_LOG_FILE")
        import pytest

        return pytest.main(sys.argv[1:] or ["-q", "-rs"])


if __name__ == "__main__":
    raise SystemExit(main())
