from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List

log = logging.getLogger("NadyaLauncher.optimizer")


@dataclass
class Profile:
    name: str
    ram_mb: int
    jvm_args: List[str]
    options: Dict[str, str]
    description: str


def _jvm_common(ram_mb: int) -> List[str]:
    xms = max(512, min(ram_mb // 2, 2048))
    return [
        f"-Xms{xms}M",
        f"-Xmx{ram_mb}M",
        "-XX:+UseG1GC",
        "-XX:+UnlockExperimentalVMOptions",
        "-XX:G1NewSizePercent=20",
        "-XX:G1ReservePercent=20",
        "-XX:MaxGCPauseMillis=50",
        "-XX:G1HeapRegionSize=32M",
        "-Dfile.encoding=UTF-8",
    ]


PROFILES: Dict[str, Dict[str, Any]] = {
    "low": {
        "description": "Очень слабый ПК: минимум графики, максимум FPS.",
        "ram_mb": 1536,
        "options": {
            "renderDistance": "6",
            "simulationDistance": "5",
            "graphicsMode": "0",
            "ao": "false",
            "enableVsync": "false",
            "maxFps": "120",
            "particles": "2",
            "renderClouds": "false",
            "bobView": "false",
            "entityShadows": "false",
            "mipmapLevels": "0",
            "fancyGraphics": "false",
            "entityDistanceScaling": "0.75",
            "guiScale": "2",
            "biomeBlendRadius": "1",
            "fovEffectScale": "0.25",
            "screenEffectScale": "0.25",
        },
        "jvm_extra": ["-XX:+UseStringDeduplication"],
    },
    "medium": {
        "description": "Средний ПК: баланс качества и производительности.",
        "ram_mb": 4096,
        "options": {
            "renderDistance": "12",
            "simulationDistance": "8",
            "graphicsMode": "1",
            "ao": "true",
            "enableVsync": "false",
            "maxFps": "160",
            "particles": "1",
            "renderClouds": "true",
            "bobView": "true",
            "entityShadows": "true",
            "mipmapLevels": "2",
            "entityDistanceScaling": "1.0",
            "guiScale": "3",
            "biomeBlendRadius": "2",
        },
        "jvm_extra": [],
    },
    "high": {
        "description": "Мощный ПК: высокое качество и дальность прорисовки.",
        "ram_mb": 8192,
        "options": {
            "renderDistance": "20",
            "simulationDistance": "12",
            "graphicsMode": "1",
            "ao": "true",
            "enableVsync": "false",
            "maxFps": "260",
            "particles": "0",
            "renderClouds": "true",
            "bobView": "true",
            "entityShadows": "true",
            "mipmapLevels": "4",
            "entityDistanceScaling": "1.25",
            "guiScale": "3",
            "biomeBlendRadius": "5",
        },
        "jvm_extra": [],
    },
}


def resolve_profile_name(requested: str, hw: Dict[str, Any]) -> str:
    if requested in PROFILES:
        return requested
    return str(hw.get("recommended_profile") or "medium")


def build_profile(requested: str, hw: Dict[str, Any], ram_override_mb: int | None = None) -> Profile:
    name = resolve_profile_name(requested, hw)
    base = PROFILES[name]
    ram_mb = int(ram_override_mb or hw.get("recommended_ram_mb") or base["ram_mb"])
    total = int(hw.get("ram_total_mb") or 8192)
    max_allowed = max(1024, total - 1024)
    ram_mb = max(1024, min(ram_mb, max_allowed))
    jvm = list(_jvm_common(ram_mb)) + list(base.get("jvm_extra") or [])
    return Profile(name=name, ram_mb=ram_mb, jvm_args=jvm, options=dict(base["options"]), description=str(base["description"]))


def _parse_options_txt(path: Path) -> Dict[str, str]:
    data: Dict[str, str] = {}
    if not path.exists():
        return data
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        data[k.strip()] = v.strip()
    return data


def _write_options_txt(path: Path, data: Dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"{k}:{v}" for k, v in data.items()]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def apply_profile_to_options(minecraft_dir: Path, profile: Profile) -> Path:
    options_path = minecraft_dir / "options.txt"
    existing = _parse_options_txt(options_path)
    existing.update(profile.options)
    existing["nadyaLauncherProfile"] = profile.name
    _write_options_txt(options_path, existing)
    log.info("Applied profile '%s' to %s", profile.name, options_path)
    return options_path


def profile_summary(profile: Profile, hw: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "name": profile.name,
        "description": profile.description,
        "ram_mb": profile.ram_mb,
        "jvm_args": profile.jvm_args,
        "options": profile.options,
        "hardware": {
            "cpu_name": hw.get("cpu_name"),
            "ram_total_mb": hw.get("ram_total_mb"),
            "gpus": hw.get("gpus", []),
            "recommended_profile": hw.get("recommended_profile"),
        },
    }