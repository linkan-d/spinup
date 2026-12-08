"""Where spinup keeps its data."""

from __future__ import annotations

import os
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
BUILTIN_APPS_DIR = PACKAGE_DIR / "apps"
WEB_DIR = PACKAGE_DIR / "web"


def home() -> Path:
    """Root data dir. Override with SPINUP_HOME."""
    return Path(os.environ.get("SPINUP_HOME", Path.home() / ".spinup")).expanduser()


def projects_dir() -> Path:
    return home() / "projects"


def user_apps_dir() -> Path:
    """Drop your own *.yaml templates here to add them to the catalog."""
    return home() / "apps"
