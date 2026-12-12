from __future__ import annotations

import json
import logging
import os
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

import webview

from backend import auth, friends as friends_backend, hardware, launcher, mods, servers, skins, versions
from backend.config import ConfigManager
from backend.optimizer import build_profile, profile_summary
from paths import (
    ensure_dirs,
    get_cache_dir,
    get_config_file,
    get_data_dir,
    get_frontend_dir,
    get_log_file,
    get_minecraft_dir,
    get_skins_dir,
)

log = logging.getLogger("NadyaLauncher.app")


def _ok(**data):
    return {"ok": True, **data}


def _err(message: str, **data):
    return {"ok": False, "error": message, **data}


class NadyaAPI:
    def __init__(self):
        ensure_dirs()
        self.config = ConfigManager(get_config_file())
        self.minecraft_dir = get_minecraft_dir()
        self._window: Optional[webview.Window] = None
        self._ms_login_state: Dict[str, Any] = {"status": "idle"}
        self._ms_login_lock = threading.Lock()
        self._emit_lock = threading.Lock()
        self._last_emit: Dict[str, float] = {}
        self._init_hardware()
        self._friends = friends_backend.FriendsService(
            get_data_dir(),
            self._chat_identity,
            self._on_friends_event,
        )

    def set_window(self, window: webview.Window) -> None:
        self._window = window
        try:
            self._friends.start()
        except Exception:
            log.exception("Failed to start friends relay")

    def _init_hardware(self) -> None:
        cfg = self.config.get()
        hw = cfg.get("hardware_cache") or {}
        if not hw:
            try:
                hw = hardware.detect_hardware()
                patch = {"hardware_cache": hw}
                if cfg.get("ram_auto", True):
                    patch["ram_mb"] = hw.get("recommended_ram_mb", cfg.get("ram_mb", 2048))
                self.config.update(patch)
            except Exception as e:
                log.warning("Hardware detection failed on init: %s", e)
                hw = {}
        self._hardware = hw

    def _get_hw(self) -> Dict[str, Any]:
        hw = getattr(self, "_hardware", None) or self.config.get().get("hardware_cache") or {}
        if not hw:
            try:
                hw = hardware.detect_hardware()
            except Exception as e:
                log.warning("Hardware detection failed, using fallback profile: %s", e)
                hw = {
                    "cpu_name": "Unknown CPU",
                    "cpu_cores_physical": os.cpu_count() or 2,
                    "cpu_cores_logical": os.cpu_count() or 2,
                    "ram_total_mb": 8192,
                    "ram_available_mb": 4096,
                    "gpus": [],
                    "gpu_vram_mb": None,
                    "os": "",
                    "arch": "",
                    "recommended_profile": "medium",
                    "recommended_ram_mb": 4096,
                }
            self._hardware = hw
            try:
                self.config.update({"hardware_cache": hw})
            except Exception:
                pass
        return hw

    def _emit(self, event: str, payload: Dict[str, Any], throttle_key: str = "", min_interval: float = 0.15) -> None:
        if not self._window:
            return
        now = time.time()
        if throttle_key:
            with self._emit_lock:
                last = self._last_emit.get(throttle_key, 0.0)
                if (now - last) < min_interval:
                    return
                self._last_emit[throttle_key] = now
        try:
            js = f"window.NadyaApi && window.NadyaApi.{event}({json.dumps(payload, ensure_ascii=False)})"
            self._window.evaluate_js(js)
        except Exception:
            pass

    def _progress(self, target: str, stage: str, current: int, total: int):
        key = f"progress:{target}:{stage}:{total}"
        # always emit completion
        force = (total > 0 and current >= total)
        if force:
            self._last_emit.pop(key, None)
        self._emit("onProgress", {"target": target, "stage": stage, "current": current, "total": total}, throttle_key="" if force else key, min_interval=0.12)

    def _status(self, target: str, message: str):
        self._emit("onStatus", {"target": target, "message": message})

    def _toast(self, message: str, type: str = "info"):
        self._emit("onToast", {"message": message, "type": type})

    # ---------- friends helpers ----------
    def _chat_identity(self) -> str:
        cfg = self.config.get()
        mode = cfg.get("auth_mode") or "offline"
        nickname = (cfg.get("nickname") or "Player").strip() or "Player"
        if mode == "microsoft":
            return (cfg.get("microsoft", {}).get("username") or nickname).strip() or nickname
        if mode == "elyby":
            return (cfg.get("elyby", {}).get("username") or nickname).strip() or nickname
        return nickname

    def _on_friends_event(self, kind: str, payload: Dict[str, Any]) -> None:
        if kind == "chat":
            self._emit("onChat", payload)
        else:
            self._emit("onFriends", payload)

    # ---------- state ----------
    def get_initial_state(self):
        try:
            ensure_dirs()
            cfg = self.config.get()
            hw = self._get_hw()
            if not cfg.get("onboarding_done"):
                rec_ram = hw.get("recommended_ram_mb")
                patch = {"onboarding_done": True, "hardware_cache": hw}
                if cfg.get("ram_auto", True) and rec_ram:
                    patch["ram_mb"] = rec_ram
                cfg = self.config.update(patch)
            installed = versions.list_installed_versions(self.minecraft_dir)
            skin_path = cfg.get("skin", {}).get("path") or ""
            preview = None
            if skin_path and Path(skin_path).exists():
                preview = skins.skin_preview_data_url(Path(skin_path))
            return _ok(
                config=cfg,
                hardware=hw,
                installed_versions=installed,
                skin_preview=preview,
                paths={
                    "data_dir": str(get_data_dir()),
                    "minecraft_dir": str(self.minecraft_dir),
                    "log_file": str(get_log_file()),
                    "mods_dir": str(self.minecraft_dir / "mods"),
                },
            )
        except Exception as e:
            log.exception("get_initial_state failed")
            return _err(f"Ошибка инициализации: {e}")

    def save_settings(self, patch: Dict[str, Any]):
        try:
            if not isinstance(patch, dict):
                return _err("Некорректные данные настроек.")
            allowed = {
                "nickname", "auth_mode", "auto_optimize", "ram_auto", "ram_mb",
                "optimization_profile", "theme", "java_path", "jvm_extra_args",
                "resolution", "last_version", "last_loader", "last_server",
            }
            clean = {k: v for k, v in patch.items() if k in allowed}
            if "nickname" in clean:
                clean["nickname"] = str(clean["nickname"]).strip()[:32] or "Player"
            if "ram_mb" in clean:
                clean["ram_mb"] = max(1024, min(int(clean["ram_mb"]), 65536))
            if "auth_mode" in clean and clean["auth_mode"] not in ("offline", "microsoft", "elyby"):
                clean["auth_mode"] = "offline"
            if "theme" in clean and clean["theme"] not in ("dark", "light"):
                clean["theme"] = "dark"
            if "optimization_profile" in clean and clean["optimization_profile"] not in ("auto", "low", "medium", "high"):
                clean["optimization_profile"] = "auto"
            if "last_loader" in clean and clean["last_loader"] not in ("vanilla", "fabric", "forge"):
                clean["last_loader"] = "vanilla"
            if "resolution" in clean and isinstance(clean["resolution"], dict):
                r = clean["resolution"]
                clean["resolution"] = {
                    "width": max(800, min(int(r.get("width") or 1280), 7680)),
                    "height": max(600, min(int(r.get("height") or 720), 4320)),
                    "fullscreen": bool(r.get("fullscreen", False)),
                }
            cfg = self.config.update(clean)
            return _ok(config=cfg)
        except Exception as e:
            log.exception("save_settings failed")
            return _err(f"Не удалось сохранить настройки: {e}")

    def refresh_hardware(self):
        try:
            hw = hardware.detect_hardware()
            self._hardware = hw
            cfg = self.config.get()
            patch = {"hardware_cache": hw}
            if cfg.get("ram_auto", True):
                patch["ram_mb"] = hw.get("recommended_ram_mb", cfg.get("ram_mb", 2048))
            self.config.update(patch)
            return _ok(hardware=hw, config=self.config.get())
        except Exception as e:
            log.exception("refresh_hardware failed")
            return _err(f"Не удалось определить характеристики ПК: {e}")

    # ---------- versions ----------
    def list_versions(self, show_snapshots: bool = False):
        try:
            vanilla = versions.list_vanilla_versions(self.minecraft_dir, include_snapshots=bool(show_snapshots))
            installed = versions.list_installed_versions(self.minecraft_dir)
            return _ok(versions=vanilla, installed=installed)
        except Exception as e:
            log.exception("list_versions failed")
            return _err(f"Не удалось получить список версий: {e}")

    def install_version(self, version: str, loader: str = "vanilla"):
        try:
            version = str(version or "").strip()
            loader = str(loader or "vanilla").strip().lower()
            if not version:
                return _err("Выберите версию Minecraft.")
            if loader not in ("vanilla", "fabric", "forge"):
                return _err("Неизвестный загрузчик.")
            def prog(stage, cur, total):
                self._progress("install", stage, cur, total)
            self._status("install", f"Установка {version} ({loader})...")
            version_id = versions.ensure_version_installed(loader, version, self.minecraft_dir, progress=prog)
            self.config.update({"last_version": version, "last_loader": loader})
            self._progress("install", "Готово", 100, 100)
            return _ok(version_id=version_id, version=version, loader=loader)
        except Exception as e:
            log.exception("install_version failed")
            return _err(f"Не удалось установить версию: {e}")

    # ---------- launch ----------
    def launch(self, version: str, loader: str = "vanilla", server_address: str = ""):
        try:
            version = str(version or "").strip()
            loader = str(loader or "vanilla").strip().lower()
            server_address = str(server_address or "").strip()
            if not version:
                return _err("Выберите версию Minecraft.")
            cfg = self.config.update({"last_version": version, "last_loader": loader})
            hw = self._get_hw()
            server = None
            if server_address:
                try:
                    server = servers.normalize_server_address(server_address)
                except Exception as e:
                    return _err(str(e))
            def prog(stage, cur, total):
                self._progress("launch", stage, cur, total)
            def status(msg):
                self._status("launch", msg)
            result = launcher.launch_game(cfg=cfg, hw=hw, minecraft_dir=self.minecraft_dir, progress=prog, status=status, server=server)
            auth_update = result.pop("auth_update", None)
            if auth_update and isinstance(auth_update, dict):
                cur = self.config.get()
                # merge nested auth sections
                patch = {}
                for k in ("microsoft", "elyby"):
                    if k in auth_update:
                        merged = dict(cur.get(k, {}))
                        merged.update(auth_update[k] or {})
                        patch[k] = merged
                if patch:
                    self.config.update(patch)
            return _ok(**result)
        except launcher.LaunchError as e:
            log.warning("Launch error: %s", e)
            return _err(str(e))
        except Exception as e:
            log.exception("launch failed")
            return _err(f"Не удалось запустить Minecraft: {e}")

    # ---------- Microsoft auth ----------
    def ms_login_start(self):
        try:
            with self._ms_login_lock:
                if self._ms_login_state.get("status") == "pending":
                    return _ok(**{k: v for k, v in self._ms_login_state.items() if k != "result"})
                self._ms_login_state = {"status": "pending", "message": "Запрос кода входа Microsoft...", "user_code": None, "verification_uri": None}

            def worker():
                try:
                    import requests, minecraft_launcher_lib
                    cid = auth.DEFAULT_MS_CLIENT_ID
                    device_code_url = "https://login.microsoftonline.com/consumers/oauth2/v2.0/devicecode"
                    token_url = "https://login.microsoftonline.com/consumers/oauth2/v2.0/token"
                    scope = "XboxLive.signin offline_access"
                    r = requests.post(device_code_url, data={"client_id": cid, "scope": scope}, timeout=20)
                    r.raise_for_status()
                    dc = r.json()
                    user_code = dc.get("user_code")
                    verification_uri = dc.get("verification_uri") or dc.get("verification_url")
                    device_code = dc.get("device_code")
                    interval = int(dc.get("interval") or 5)
                    expires_in = int(dc.get("expires_in") or 900)
                    msg = dc.get("message") or f"Перейдите на {verification_uri} и введите код: {user_code}"
                    with self._ms_login_lock:
                        self._ms_login_state.update({"message": msg, "user_code": user_code, "verification_uri": verification_uri})

                    deadline = time.time() + expires_in
                    ms_token = None
                    while time.time() < deadline:
                        time.sleep(interval)
                        tr = requests.post(token_url, data={
                            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                            "client_id": cid,
                            "device_code": device_code,
                        }, timeout=20)
                        data = tr.json()
                        if tr.status_code == 200 and data.get("access_token"):
                            ms_token = data
                            break
                        err = data.get("error")
                        if err in ("authorization_pending", "slow_down"):
                            if err == "slow_down":
                                interval += 2
                            continue
                        if err == "authorization_declined":
                            raise auth.AuthError("Вход отменён пользователем.")
                        if err == "expired_token":
                            raise auth.AuthError("Код истёк. Попробуйте снова.")
                        if err:
                            raise auth.AuthError(data.get("error_description") or str(err))
                    if not ms_token:
                        raise auth.AuthError("Не удалось завершить вход: время ожидания истекло.")

                    access_token = ms_token["access_token"]
                    refresh_token = ms_token.get("refresh_token", "")
                    xbl = minecraft_launcher_lib.microsoft_account.authenticate_with_xbox_live(access_token)
                    xsts = minecraft_launcher_lib.microsoft_account.authenticate_with_xsts(xbl["Token"])
                    mc = minecraft_launcher_lib.microsoft_account.authenticate_with_minecraft(xsts["Token"], xsts["DisplayClaims"]["xui"][0]["uhs"])
                    mc_access = mc["access_token"]
                    profile = minecraft_launcher_lib.microsoft_account.get_profile(mc_access) or {}
                    username = profile.get("name") or "Player"
                    uuid = profile.get("id") or ""
                    self.config.update({
                        "auth_mode": "microsoft",
                        "nickname": username,
                        "microsoft": {"refresh_token": refresh_token, "username": username, "uuid": uuid, "xuid": xsts["DisplayClaims"]["xui"][0]["uhs"]},
                    })
                    with self._ms_login_lock:
                        self._ms_login_state = {"status": "done", "message": f"Вход выполнен: {username}"}
                except Exception as e:
                    log.exception("MS login worker failed")
                    with self._ms_login_lock:
                        self._ms_login_state = {"status": "error", "message": str(e)}

            threading.Thread(target=worker, daemon=True, name="ms-login").start()
            # wait briefly for code
            for _ in range(40):
                time.sleep(0.25)
                with self._ms_login_lock:
                    st = dict(self._ms_login_state)
                if st.get("user_code") or st.get("status") == "error":
                    break
            if st.get("status") == "error":
                return _err(st.get("message") or "Ошибка входа Microsoft")
            return _ok(**{k: v for k, v in st.items() if k != "result"})
        except Exception as e:
            log.exception("ms_login_start failed")
            return _err(str(e))

    def ms_login_status(self):
        try:
            with self._ms_login_lock:
                st = dict(self._ms_login_state)
            if st.get("status") == "done":
                return _ok(status="done", message=st.get("message"), config=self.config.get())
            if st.get("status") == "error":
                return _err(st.get("message") or "Ошибка входа Microsoft")
            return _ok(status=st.get("status", "idle"), message=st.get("message", ""), user_code=st.get("user_code"), verification_uri=st.get("verification_uri"))
        except Exception as e:
            return _err(str(e))

    def ms_logout(self):
        try:
            cfg = self.config.update({"auth_mode": "offline", "microsoft": {"refresh_token": "", "username": "", "uuid": "", "xuid": ""}})
            with self._ms_login_lock:
                self._ms_login_state = {"status": "idle"}
            return _ok(config=cfg)
        except Exception as e:
            return _err(f"Не удалось выйти из аккаунта: {e}")

    # ---------- Ely.by auth ----------
    def elyby_login(self, login: str, password: str):
        try:
            login = str(login or "").strip()
            password = str(password or "")
            if not login or not password:
                return _err("Введите логин/email и пароль Ely.by.")
            cfg = self.config.get()
            client_token = ((cfg.get("elyby") or {}).get("client_token") or "").strip()
            res = auth.login_elyby(login, password, client_token=client_token)
            cfg = self.config.update({
                "auth_mode": "elyby",
                "nickname": res.get("username") or cfg.get("nickname") or "Player",
                "elyby": {
                    "access_token": res.get("access_token", ""),
                    "username": res.get("username", ""),
                    "uuid": res.get("uuid", ""),
                    "client_token": res.get("client_token", ""),
                    "email": login,
                }
            })
            return _ok(message=res.get("message", "Вход Ely.by выполнен."), config=cfg)
        except auth.AuthError as e:
            return _err(str(e))
        except Exception as e:
            log.exception("elyby_login failed")
            return _err(f"Не удалось войти в Ely.by: {e}")

    def elyby_logout(self):
        try:
            cfg = self.config.update({"elyby": {"access_token": "", "username": "", "uuid": "", "client_token": "", "email": ""}, "auth_mode": "offline"})
            return _ok(config=cfg)
        except Exception as e:
            return _err(str(e))

    # ---------- mods ----------
    def list_mods(self):
        try:
            items = mods.list_installed_mods(self.minecraft_dir)
            return _ok(mods=items)
        except Exception as e:
            log.exception("list_mods failed")
            return _err(f"Не удалось получить список модов: {e}")

    def search_mods(self, query: str, mc_version: str = "", loader: str = ""):
        try:
            results = mods.search_modrinth(query, mc_version=mc_version or None, loader=loader or None, limit=20)
            return _ok(results=results)
        except Exception as e:
            log.exception("search_mods failed")
            return _err(str(e))

    def install_modrinth(self, project_id: str, mc_version: str = "", loader: str = ""):
        try:
            if not project_id:
                return _err("Не указан мод для установки.")
            cfg = self.config.get()
            mc_version = mc_version or cfg.get("last_version") or ""
            loader = loader or cfg.get("last_loader") or ""
            if loader == "vanilla":
                loader = ""
            res = mods.install_modrinth_project(self.minecraft_dir, project_id, mc_version=mc_version or None, loader=loader or None)
            mod_path = Path(res.get("path", ""))
            compat = mods.check_mod_compatibility(mod_path, mc_version or None, (cfg.get("last_loader") or None))
            res["compatibility"] = compat
            return _ok(**res)
        except Exception as e:
            log.exception("install_modrinth failed")
            return _err(f"Не удалось установить мод: {e}")

    def install_mod_url(self, url: str):
        try:
            url = str(url or "").strip()
            if not url:
                return _err("Укажите ссылку на мод.")
            if not (url.startswith("http://") or url.startswith("https://")):
                return _err("Ссылка должна начинаться с http:// или https://")
            res = mods.install_mod_from_url(self.minecraft_dir, url)
            mod_path = Path(res.get("path", ""))
            cfg = self.config.get()
            compat = mods.check_mod_compatibility(mod_path, cfg.get("last_version"), cfg.get("last_loader"))
            res["compatibility"] = compat
            return _ok(**res)
        except Exception as e:
            log.exception("install_mod_url failed")
            return _err(f"Не удалось скачать мод: {e}")

    def toggle_mod(self, file_name: str, enabled: bool):
        try:
            res = mods.set_mod_enabled(self.minecraft_dir, file_name, bool(enabled))
            return _ok(**res)
        except Exception as e:
            log.exception("toggle_mod failed")
            return _err(f"Не удалось изменить состояние мода: {e}")

    def delete_mod(self, file_name: str):
        try:
            res = mods.delete_mod(self.minecraft_dir, file_name)
            return _ok(**res)
        except Exception as e:
            log.exception("delete_mod failed")
            return _err(f"Не удалось удалить мод: {e}")

    # ---------- skins ----------
    def pick_skin_file(self):
        try:
            if not self._window:
                return _err("Окно приложения не готово.")
            result = self._window.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=False, file_types=("PNG Images (*.png)", "All files (*.*)"))
            if not result:
                return _ok(path="")
            path = result[0] if isinstance(result, (list, tuple)) else result
            p = Path(path)
            skins.validate_skin_png(p)
            return _ok(path=str(p), preview=skins.skin_preview_data_url(p))
        except Exception as e:
            return _err(f"Не удалось выбрать скин: {e}")

    def save_skin(self, path: str):
        try:
            src = Path(str(path or ""))
            skins.validate_skin_png(src)
            dest = skins.save_skin_to_library(src, get_skins_dir())
            self.config.update({"skin": {"path": str(dest), "mode": "local"}})
            return _ok(path=str(dest), preview=skins.skin_preview_data_url(dest), message="Скин сохранён в лаунчере.")
        except Exception as e:
            return _err(str(e))

    def apply_skin_mojang(self, path: str, variant: str = "classic"):
        try:
            src = Path(str(path or ""))
            skins.validate_skin_png(src)
            cfg = self.config.get()
            if (cfg.get("auth_mode") or "offline") != "microsoft":
                return _err("Для загрузки скина в Mojang войдите через Microsoft аккаунт.")
            ms = cfg.get("microsoft") or {}
            refresh_token = ms.get("refresh_token") or ""
            if not refresh_token:
                return _err("Microsoft аккаунт не подключён.")
            session = auth.refresh_microsoft(refresh_token)
            ms.update({"refresh_token": session.get("refresh_token", refresh_token), "username": session.get("username", ms.get("username","")), "uuid": session.get("uuid", ms.get("uuid",""))})
            self.config.update({"microsoft": ms, "auth_mode": "microsoft"})
            res = skins.apply_skin_mojang(src, session.get("access_token") or "", variant=variant)
            dest = skins.save_skin_to_library(src, get_skins_dir())
            self.config.update({"skin": {"path": str(dest), "mode": "mojang"}})
            return _ok(message=res.get("message") or "Скин загружен.", preview=skins.skin_preview_data_url(dest))
        except Exception as e:
            log.exception("apply_skin_mojang failed")
            return _err(str(e))

    # ---------- servers ----------
    def add_server(self, name: str, address: str):
        try:
            cfg = self.config.get()
            updated = servers.upsert_server(cfg.get("servers") or [], name, address)
            cfg = self.config.update({"servers": updated})
            return _ok(servers=cfg.get("servers", []))
        except Exception as e:
            return _err(str(e))

    def remove_server(self, address: str):
        try:
            cfg = self.config.get()
            updated = servers.remove_server(cfg.get("servers") or [], address)
            cfg = self.config.update({"servers": updated})
            return _ok(servers=cfg.get("servers", []))
        except Exception as e:
            return _err(str(e))

    # ---------- utilities ----------
    def open_path(self, target: str):
        try:
            target = (target or "").strip().lower()
            mapping = {
                "data": get_data_dir(),
                "minecraft": get_minecraft_dir(),
                "mods": get_minecraft_dir() / "mods",
                "logs": get_data_dir(),
            }
            p = mapping.get(target)
            if not p:
                return _err("Неизвестная папка.")
            p.mkdir(parents=True, exist_ok=True)
            if os.name == "nt":
                os.startfile(str(p))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", str(p)])
            return _ok(path=str(p))
        except Exception as e:
            return _err(f"Не удалось открыть папку: {e}")

    def copy_to_clipboard(self, text: str):
        try:
            text = str(text or "")
            try:
                import tkinter as tk
                r = tk.Tk()
                r.withdraw()
                r.clipboard_clear()
                r.clipboard_append(text)
                r.update()
                r.destroy()
                return _ok()
            except Exception:
                pass
            subprocess.run(["clip"], input=text.encode("utf-16"), check=False)
            return _ok()
        except Exception as e:
            return _err(f"Не удалось скопировать в буфер обмена: {e}")

    # ---------- friends ----------
    def get_friends_list(self):
        try:
            return _ok(**self._friends.state())
        except Exception as e:
            log.exception("get_friends_list failed")
            return _err(str(e))

    def add_friend(self, username: str):
        try:
            return _ok(**self._friends.add_friend(username))
        except ValueError as e:
            return _err(str(e))
        except Exception as e:
            log.exception("add_friend failed")
            return _err(f"Не удалось добавить друга: {e}")

    def remove_friend(self, username: str):
        try:
            return _ok(**self._friends.remove_friend(username))
        except Exception as e:
            log.exception("remove_friend failed")
            return _err(f"Не удалось удалить друга: {e}")

    def send_chat_message(self, text: str):
        try:
            state = self._friends.send_message(text)
            return _ok(message=state["messages"][-1] if state.get("messages") else {}, **state)
        except ValueError as e:
            return _err(str(e))
        except Exception as e:
            log.exception("send_chat_message failed")
            return _err(str(e))

    def pick_java_file(self):
        try:
            if not self._window:
                return _err("Окно приложения не готово.")
            result = self._window.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=False, file_types=("Java executable (javaw.exe;java.exe)", "All files (*.*)"))
            if not result:
                return _ok(path="")
            path = result[0] if isinstance(result, (list, tuple)) else result
            return _ok(path=str(path))
        except Exception as e:
            return _err(f"Не удалось выбрать файл Java: {e}")
