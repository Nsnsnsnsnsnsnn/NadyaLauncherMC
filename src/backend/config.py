from __future__ import annotations

import json
import threading
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict

DEFAULT_CONFIG: Dict[str, Any] = {
    "version": 1,
    "nickname": "Nadya",
    "auth_mode": "offline",  # offline | microsoft | elyby
    "microsoft": {
        "refresh_token": "",
        "username": "",
        "uuid": "",
        "xuid": "",
    },
    "elyby": {
        "access_token": "",
        "username": "",
        "uuid": "",
        "client_token": "",
        "email": "",
    },
    "ram_mb": 2048,
    "ram_auto": True,
    "resolution": {"width": 1280, "height": 720, "fullscreen": False},
    "java_path": "",
    "jvm_extra_args": "",
    "last_version": "",
    "last_loader": "vanilla",  # vanilla | fabric | forge
    "last_server": "",
    "theme": "dark",  # dark | light
    "seed_color": "#6750A4",
    "auto_optimize": True,
    "optimization_profile": "auto",  # auto | low | medium | high
    "hardware_cache": {},
    "servers": [],
    "mods_enabled": {},
    "skin": {
        "path": "",
        "mode": "local",  # local | mojang | elyby
    },
    "onboarding_done": False,
}


class ConfigManager:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        self.data: Dict[str, Any] = deepcopy(DEFAULT_CONFIG)
        self.load()

    def load(self) -> Dict[str, Any]:
        with self._lock:
            if self.path.exists():
                try:
                    raw = json.loads(self.path.read_text(encoding="utf-8"))
                    if isinstance(raw, dict):
                        merged = deepcopy(DEFAULT_CONFIG)
                        self._deep_update(merged, raw)
                        self.data = merged
                    else:
                        self.data = deepcopy(DEFAULT_CONFIG)
                except Exception:
                    self.data = deepcopy(DEFAULT_CONFIG)
            else:
                self.data = deepcopy(DEFAULT_CONFIG)
                self._save_unlocked()
            return deepcopy(self.data)

    def save(self) -> None:
        with self._lock:
            self._save_unlocked()

    def _save_unlocked(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def get(self) -> Dict[str, Any]:
        with self._lock:
            return deepcopy(self.data)

    def update(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            self._deep_update(self.data, patch)
            self._save_unlocked()
            return deepcopy(self.data)

    def set(self, key: str, value: Any) -> Dict[str, Any]:
        with self._lock:
            self.data[key] = value
            self._save_unlocked()
            return deepcopy(self.data)

    @staticmethod
    def _deep_update(dst: Dict[str, Any], src: Dict[str, Any]) -> None:
        for k, v in src.items():
            if isinstance(v, dict) and isinstance(dst.get(k), dict):
                ConfigManager._deep_update(dst[k], v)
            else:
                dst[k] = v