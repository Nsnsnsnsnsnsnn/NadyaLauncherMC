from __future__ import annotations

import os
import sys
from pathlib import Path


APP_NAME = "NadyaLauncher"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def get_base_dir() -> Path:
    """Where bundled resources live (frontend)."""
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent


def get_data_dir() -> Path:
    """Persistent user data dir: %USERPROFILE%/Documents/NadyaLauncher."""
    user_profile = os.environ.get("USERPROFILE")
    if user_profile:
        docs = Path(user_profile) / "Documents" / APP_NAME
    else:
        docs = Path.home() / "Documents" / APP_NAME
    return docs


def get_minecraft_dir() -> Path:
    return get_data_dir() / "minecraft"


def get_logs_dir() -> Path:
    return get_data_dir()


def get_log_file() -> Path:
    return get_data_dir() / f"{APP_NAME}.log"


def get_config_file() -> Path:
    return get_data_dir() / "config.json"


def get_cache_dir() -> Path:
    return get_data_dir() / "cache"


def get_skins_dir() -> Path:
    return get_data_dir() / "skins"


def get_frontend_dir() -> Path:
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "frontend"  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent / "frontend"


def ensure_dirs() -> None:
    """Create every directory the launcher needs on startup."""
    for folder in (
        get_data_dir(),
        get_minecraft_dir(),
        get_minecraft_dir() / "mods",
        get_cache_dir(),
        get_skins_dir(),
    ):
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass