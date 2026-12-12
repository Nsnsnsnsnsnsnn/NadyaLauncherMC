from __future__ import annotations

import logging
import re
import subprocess
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import minecraft_launcher_lib

log = logging.getLogger("NadyaLauncher.versions")

ProgressCallback = Callable[[str, int, int], None]


def _emit(cb: Optional[ProgressCallback], stage: str, current: int, total: int) -> None:
    if cb:
        try:
            cb(stage, current, total)
        except Exception:
            pass


def list_vanilla_versions(minecraft_dir: Path, include_snapshots: bool = False) -> List[Dict[str, Any]]:
    data = minecraft_launcher_lib.utils.get_version_list()
    out = []
    for v in data:
        vtype = v.get("type")
        if vtype == "release" or (include_snapshots and vtype in ("release", "snapshot")):
            out.append({"id": v["id"], "type": vtype, "source": "vanilla"})
    return out


def list_installed_versions(minecraft_dir: Path) -> List[Dict[str, Any]]:
    out = []
    versions_dir = minecraft_dir / "versions"
    if not versions_dir.exists():
        return out
    for p in sorted(versions_dir.iterdir(), key=lambda x: x.name.lower(), reverse=True):
        if p.is_dir() and (p / f"{p.name}.json").exists():
            out.append({"id": p.name, "type": "installed", "source": "local"})
    return out


def is_version_installed(minecraft_dir: Path, version_id: str) -> bool:
    vdir = minecraft_dir / "versions" / version_id
    return (vdir / f"{version_id}.json").exists()


def _make_callback(set_max, set_status, set_progress):
    return {
        "setStatus": lambda s: set_status(str(s)),
        "setProgress": lambda v: set_progress(int(v)),
        "setMax": lambda m: set_max(int(m)),
    }


def install_vanilla(version_id: str, minecraft_dir: Path, progress: Optional[ProgressCallback] = None) -> str:
    log.info("Installing vanilla %s", version_id)
    state = {"max": 0, "cur": 0, "status": "Подготовка", "last_emit": 0}

    def maybe_emit(force=False):
        import time
        now = time.time()
        if force or (now - state["last_emit"]) >= 0.15 or state["cur"] == state["max"]:
            state["last_emit"] = now
            _emit(progress, state["status"], state["cur"], state["max"])

    def set_max(m):
        state["max"] = max(1, int(m)); maybe_emit(True)
    def set_status(s): state["status"] = s; maybe_emit(True)
    def set_progress(v): state["cur"] = int(v); maybe_emit(False)

    cb = _make_callback(set_max, set_status, set_progress)
    minecraft_launcher_lib.install.install_minecraft_version(version_id, str(minecraft_dir), callback=cb)
    _emit(progress, "Готово", 1, 1)
    return version_id


def install_fabric(mc_version: str, minecraft_dir: Path, loader_version: Optional[str] = None, progress: Optional[ProgressCallback] = None) -> str:
    log.info("Installing fabric for MC %s (loader=%s)", mc_version, loader_version)
    if not loader_version:
        loader_version = minecraft_launcher_lib.fabric.get_latest_loader_version()
    state = {"max": 0, "cur": 0, "status": "Установка Fabric", "last_emit": 0}
    import time
    def maybe_emit(force=False):
        now = time.time()
        if force or (now - state["last_emit"]) >= 0.15 or state["cur"] == state["max"]:
            state["last_emit"] = now
            _emit(progress, state["status"], state["cur"], state["max"])
    def set_max(m): state["max"] = max(1, int(m)); maybe_emit(True)
    def set_status(s): state["status"] = s; maybe_emit(True)
    def set_progress(v): state["cur"] = int(v); maybe_emit(False)
    cb = _make_callback(set_max, set_status, set_progress)
    minecraft_launcher_lib.fabric.install_fabric(mc_version, str(minecraft_dir), loader_version=loader_version, callback=cb)
    version_id = f"fabric-loader-{loader_version}-{mc_version}"
    _emit(progress, "Готово", 1, 1)
    return version_id


def install_forge(forge_version: str, minecraft_dir: Path, progress: Optional[ProgressCallback] = None) -> str:
    log.info("Installing forge %s", forge_version)
    state = {"max": 0, "cur": 0, "status": "Установка Forge", "last_emit": 0}
    import time
    def maybe_emit(force=False):
        now = time.time()
        if force or (now - state["last_emit"]) >= 0.15 or state["cur"] == state["max"]:
            state["last_emit"] = now
            _emit(progress, state["status"], state["cur"], state["max"])
    def set_max(m): state["max"] = max(1, int(m)); maybe_emit(True)
    def set_status(s): state["status"] = s; maybe_emit(True)
    def set_progress(v): state["cur"] = int(v); maybe_emit(False)
    cb = _make_callback(set_max, set_status, set_progress)
    minecraft_launcher_lib.forge.install_forge_version(forge_version, str(minecraft_dir), callback=cb)
    _emit(progress, "Готово", 1, 1)
    return forge_version


def find_forge_installed_version(minecraft_dir: Path, mc_version: str) -> Optional[str]:
    candidates = []
    for v in list_installed_versions(minecraft_dir):
        vid = v["id"]
        if mc_version in vid and "forge" in vid.lower():
            candidates.append(vid)
    if not candidates:
        return None
    candidates.sort(key=len)
    return candidates[-1]


def resolve_launch_version(loader: str, mc_version: str, minecraft_dir: Path) -> Optional[str]:
    loader = (loader or "vanilla").lower()
    if loader == "vanilla":
        return mc_version if is_version_installed(minecraft_dir, mc_version) else None
    if loader == "fabric":
        for v in list_installed_versions(minecraft_dir):
            vid = v["id"]
            if vid.startswith("fabric-loader-") and vid.endswith(f"-{mc_version}"):
                return vid
        return None
    if loader == "forge":
        return find_forge_installed_version(minecraft_dir, mc_version)
    return None


def get_available_forge_versions(mc_version: str) -> List[str]:
    try:
        all_versions = minecraft_launcher_lib.forge.list_forge_versions()
    except Exception as e:
        log.warning("Could not list forge versions: %s", e)
        return []
    prefix = f"{mc_version}-"
    return [v for v in all_versions if str(v).startswith(prefix)]


def get_java_executable(config_java: str = "") -> Optional[str]:
    if config_java:
        p = Path(config_java)
        if p.exists():
            return str(p)
    try:
        java = minecraft_launcher_lib.utils.get_java_executable()
        if java:
            return str(java)
    except Exception:
        pass
    return "java"


def ensure_version_installed(loader: str, mc_version: str, minecraft_dir: Path, progress: Optional[ProgressCallback] = None) -> str:
    loader = (loader or "vanilla").lower()
    if loader == "vanilla":
        if not is_version_installed(minecraft_dir, mc_version):
            install_vanilla(mc_version, minecraft_dir, progress)
        return mc_version
    if loader == "fabric":
        if not is_version_installed(minecraft_dir, mc_version):
            install_vanilla(mc_version, minecraft_dir, progress)
        vid = resolve_launch_version("fabric", mc_version, minecraft_dir)
        if not vid:
            vid = install_fabric(mc_version, minecraft_dir, progress=progress)
        resolved = resolve_launch_version("fabric", mc_version, minecraft_dir) or vid
        if not is_version_installed(minecraft_dir, resolved):
            vid = install_fabric(mc_version, minecraft_dir, progress=progress)
            resolved = resolve_launch_version("fabric", mc_version, minecraft_dir) or vid
        return resolved
    if loader == "forge":
        if not is_version_installed(minecraft_dir, mc_version):
            install_vanilla(mc_version, minecraft_dir, progress)
        vid = resolve_launch_version("forge", mc_version, minecraft_dir)
        if vid:
            return vid
        forge_versions = get_available_forge_versions(mc_version)
        if not forge_versions:
            raise RuntimeError(f"Для Minecraft {mc_version} не найдены версии Forge. Попробуйте другую версию MC или Fabric.")
        chosen = forge_versions[-1]
        install_forge(chosen, minecraft_dir, progress=progress)
        resolved = resolve_launch_version("forge", mc_version, minecraft_dir)
        if not resolved:
            maybe = f"{mc_version}-forge-{chosen.split('-',1)[1]}" if "-" in chosen else chosen
            if is_version_installed(minecraft_dir, maybe):
                return maybe
            raise RuntimeError("Forge установлен, но не удалось определить ID версии для запуска. Проверьте папку versions.")
        return resolved
    raise ValueError(f"Неизвестный загрузчик: {loader}")