from __future__ import annotations

import logging
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import minecraft_launcher_lib

from . import auth, hardware, optimizer, versions

log = logging.getLogger("NadyaLauncher.launcher")


class LaunchError(RuntimeError):
    pass


def _split_jvm_args(extra: str) -> List[str]:
    if not extra:
        return []
    return [p for p in extra.replace("\n", " ").split(" ") if p.strip()]


def build_launch_options(
    *,
    minecraft_dir: Path,
    version_id: str,
    username: str,
    uuid: str,
    access_token: str,
    ram_mb: int,
    jvm_args: List[str],
    resolution: Dict[str, Any],
    java_path: str = "",
    server: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    options: Dict[str, Any] = {
        "username": username,
        "uuid": uuid,
        "token": access_token or "",
        "launcherName": "NadyaLauncher",
        "launcherVersion": "1.0.0",
        "gameDirectory": str(minecraft_dir),
        "jvmArguments": jvm_args,
    }
    if java_path:
        options["executablePath"] = java_path
    try:
        w = int(resolution.get("width") or 0)
        h = int(resolution.get("height") or 0)
    except Exception:
        w, h = 0, 0
    if w >= 640 and h >= 480:
        options["customResolution"] = True
        options["resolutionWidth"] = str(w)
        options["resolutionHeight"] = str(h)
    if server and server.get("host"):
        options["server"] = server["host"]
        options["port"] = str(server.get("port") or 25565)
    return options


def launch_game(
    *,
    cfg: Dict[str, Any],
    hw: Dict[str, Any],
    minecraft_dir: Path,
    progress: Optional[Callable[[str, int, int], None]] = None,
    status: Optional[Callable[[str], None]] = None,
    server: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    def emit_status(msg: str):
        log.info(msg)
        if status:
            try: status(msg)
            except Exception: pass

    def emit_progress(stage: str, cur: int, total: int):
        if progress:
            try: progress(stage, cur, total)
            except Exception: pass

    mc_version = (cfg.get("last_version") or "").strip()
    loader = (cfg.get("last_loader") or "vanilla").strip().lower()
    if not mc_version:
        raise LaunchError("Не выбрана версия Minecraft.")

    auth_mode = (cfg.get("auth_mode") or "offline").lower()
    username = (cfg.get("nickname") or "Player").strip() or "Player"
    uuid = ""
    access_token = ""
    auth_update: Dict[str, Any] = {}

    if auth_mode == "microsoft":
        ms = cfg.get("microsoft") or {}
        refresh_token = ms.get("refresh_token") or ""
        if not refresh_token:
            raise LaunchError("Microsoft аккаунт не подключён. Войдите в аккаунт или выберите другой режим.")
        emit_status("Обновление сессии Microsoft...")
        ms_auth = auth.refresh_microsoft(refresh_token)
        username = ms_auth.get("username") or username
        uuid = ms_auth.get("uuid") or ""
        access_token = ms_auth.get("access_token") or ""
        auth_update = {"microsoft": {
            "refresh_token": ms_auth.get("refresh_token") or refresh_token,
            "username": username,
            "uuid": uuid,
            "xuid": ms_auth.get("xuid") or ms.get("xuid", ""),
        }}
    elif auth_mode == "elyby":
        el = cfg.get("elyby") or {}
        access = el.get("access_token") or ""
        client_token = el.get("client_token") or ""
        if not access or not client_token:
            raise LaunchError("Ely.by аккаунт не подключён. Войдите в Ely.by или выберите другой режим.")
        emit_status("Проверка сессии Ely.by...")
        try:
            refreshed = auth.refresh_elyby(access, client_token)
        except Exception:
            if auth.validate_elyby(access, client_token):
                refreshed = {"username": el.get("username") or username, "uuid": el.get("uuid") or "", "access_token": access, "client_token": client_token}
            else:
                raise
        username = refreshed.get("username") or el.get("username") or ""
        uuid = refreshed.get("uuid") or el.get("uuid") or ""
        access_token = refreshed.get("access_token") or access
        client_token = refreshed.get("client_token") or client_token
        auth_update = {"elyby": {
            "access_token": access_token,
            "client_token": client_token,
            "username": username,
            "uuid": uuid,
            "email": el.get("email") or refreshed.get("email") or "",
        }}
    else:
        off = auth.login_offline(username)
        username = off["username"]
        uuid = off["uuid"]
        access_token = off["access_token"]

    emit_status(f"Проверка версии {mc_version} ({loader})...")
    version_id = versions.ensure_version_installed(loader, mc_version, minecraft_dir, progress=emit_progress)
    emit_status(f"Будет запущена версия: {version_id}")

    requested_profile = cfg.get("optimization_profile") or "auto"
    auto_opt = bool(cfg.get("auto_optimize", True))
    if not auto_opt and requested_profile == "auto":
        requested_profile = "medium"
    ram_override = None
    if not cfg.get("ram_auto", True):
        try:
            ram_override = int(cfg.get("ram_mb") or 0)
        except Exception:
            ram_override = None
    profile = optimizer.build_profile(requested_profile, hw, ram_override_mb=ram_override)
    emit_status(f"Применение профиля настроек: {profile.name} ({profile.ram_mb} MB RAM)...")
    optimizer.apply_profile_to_options(minecraft_dir, profile)

    java_path = (cfg.get("java_path") or "").strip()
    java_exec = versions.get_java_executable(java_path)
    try:
        subprocess.run([java_exec, "-version"], capture_output=True, text=True, timeout=10)
    except Exception:
        raise LaunchError("Java не найдена. Установите Java 17/21 (рекомендуется Temurin) и укажите путь в настройках.")

    jvm_args = list(profile.jvm_args) + _split_jvm_args(cfg.get("jvm_extra_args") or "")
    options = build_launch_options(
        minecraft_dir=minecraft_dir,
        version_id=version_id,
        username=username,
        uuid=uuid,
        access_token=access_token,
        ram_mb=profile.ram_mb,
        jvm_args=jvm_args,
        resolution=cfg.get("resolution") or {},
        java_path=java_exec if java_path else "",
        server=server,
    )

    emit_status("Формирование команды запуска...")
    command = minecraft_launcher_lib.command.get_minecraft_command(version_id, str(minecraft_dir), options)
    emit_status("Запуск Minecraft...")
    log.info("Launch command prepared (%s args)", len(command))

    creationflags = 0
    startupinfo = None
    if os.name == "nt":
        creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

    proc = subprocess.Popen(
        command,
        cwd=str(minecraft_dir),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=creationflags,
        startupinfo=startupinfo,
    )

    def _log_output():
        try:
            if proc.stdout is None:
                return
            for line in proc.stdout:
                line = line.rstrip()
                if line:
                    log.info("[MC] %s", line)
        except Exception:
            pass

    threading.Thread(target=_log_output, daemon=True, name="mc-log-reader").start()

    result = {
        "ok": True,
        "pid": proc.pid,
        "version_id": version_id,
        "profile": optimizer.profile_summary(profile, hw),
        "username": username,
        "auth_mode": auth_mode,
    }
    if auth_update:
        result["auth_update"] = auth_update
    return result