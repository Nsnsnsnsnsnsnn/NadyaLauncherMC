from __future__ import annotations

import logging
import uuid as _uuid
from typing import Any, Callable, Dict, Optional

import requests

log = logging.getLogger("NadyaLauncher.auth")

DEFAULT_MS_CLIENT_ID = "00000000402b5328"  # legacy public client id; works for device-code flow in many setups
ELY_AUTH_BASE = "https://authserver.ely.by/auth"


class AuthError(RuntimeError):
    pass


def login_offline(nickname: str) -> Dict[str, Any]:
    nick = (nickname or "").strip() or "Player"
    offline_uuid = str(_uuid.uuid3(_uuid.NAMESPACE_DNS, f"OfflinePlayer:{nick}"))
    return {
        "mode": "offline",
        "username": nick,
        "uuid": offline_uuid,
        "access_token": "",
        "refresh_token": "",
        "xuid": "",
        "message": "Офлайн-режим: вход выполнен локально.",
    }


def login_microsoft_device_code(client_id: str = "", status_cb: Optional[Callable[[str], None]] = None) -> Dict[str, Any]:
    cid = (client_id or DEFAULT_MS_CLIENT_ID).strip()
    if not cid:
        raise AuthError("Не задан client_id для Microsoft входа.")

    def emit(msg: str):
        log.info("MS auth: %s", msg)
        if status_cb:
            try:
                status_cb(msg)
            except Exception:
                pass

    try:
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
        emit(dc.get("message") or f"Перейдите на {verification_uri} и введите код: {user_code}")

        import time
        import minecraft_launcher_lib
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
                raise AuthError("Вход отменён пользователем.")
            if err == "expired_token":
                raise AuthError("Код истёк. Попробуйте снова.")
            if err:
                raise AuthError(data.get("error_description") or str(err))
        if not ms_token:
            raise AuthError("Не удалось завершить вход: время ожидания истекло.")

        emit("Microsoft аккаунт подтверждён. Получаем профиль Minecraft...")
        access_token = ms_token["access_token"]
        refresh_token = ms_token.get("refresh_token", "")
        xbl = minecraft_launcher_lib.microsoft_account.authenticate_with_xbox_live(access_token)
        xsts = minecraft_launcher_lib.microsoft_account.authenticate_with_xsts(xbl["Token"])
        mc = minecraft_launcher_lib.microsoft_account.authenticate_with_minecraft(xsts["Token"], xsts["DisplayClaims"]["xui"][0]["uhs"])
        mc_access = mc["access_token"]
        profile = minecraft_launcher_lib.microsoft_account.get_profile(mc_access)
        if not profile:
            raise AuthError("Не удалось получить профиль Minecraft. Убедитесь, что на аккаунте куплена Minecraft Java Edition.")
        return {
            "mode": "microsoft",
            "username": profile.get("name") or "Player",
            "uuid": profile.get("id") or "",
            "access_token": mc_access,
            "refresh_token": refresh_token,
            "xuid": xsts["DisplayClaims"]["xui"][0]["uhs"],
            "message": f"Вход выполнен: {profile.get('name') or 'Player'}",
        }
    except AuthError:
        raise
    except requests.RequestException as e:
        raise AuthError(f"Ошибка сети при входе: {e}") from e
    except Exception as e:
        log.exception("Microsoft login failed")
        raise AuthError(f"Не удалось выполнить вход Microsoft: {e}") from e


def refresh_microsoft(refresh_token: str, client_id: str = "") -> Dict[str, Any]:
    cid = (client_id or DEFAULT_MS_CLIENT_ID).strip()
    if not refresh_token:
        raise AuthError("Нет refresh_token для обновления сессии.")
    import minecraft_launcher_lib
    token_url = "https://login.microsoftonline.com/consumers/oauth2/v2.0/token"
    try:
        r = requests.post(token_url, data={
            "grant_type": "refresh_token",
            "client_id": cid,
            "refresh_token": refresh_token,
            "scope": "XboxLive.signin offline_access",
        }, timeout=20)
        data = r.json()
        if r.status_code != 200 or not data.get("access_token"):
            raise AuthError(data.get("error_description") or "Не удалось обновить токен Microsoft.")
        access_token = data["access_token"]
        new_refresh = data.get("refresh_token", refresh_token)
        xbl = minecraft_launcher_lib.microsoft_account.authenticate_with_xbox_live(access_token)
        xsts = minecraft_launcher_lib.microsoft_account.authenticate_with_xsts(xbl["Token"])
        mc = minecraft_launcher_lib.microsoft_account.authenticate_with_minecraft(xsts["Token"], xsts["DisplayClaims"]["xui"][0]["uhs"])
        mc_access = mc["access_token"]
        profile = minecraft_launcher_lib.microsoft_account.get_profile(mc_access) or {}
        return {
            "mode": "microsoft",
            "username": profile.get("name") or "Player",
            "uuid": profile.get("id") or "",
            "access_token": mc_access,
            "refresh_token": new_refresh,
            "xuid": xsts["DisplayClaims"]["xui"][0]["uhs"],
        }
    except AuthError:
        raise
    except Exception as e:
        raise AuthError(f"Не удалось обновить Microsoft-сессию: {e}") from e


# ---------------- Ely.by ----------------

ELY_AUTH_BASE = "https://authserver.ely.by/auth"


def login_elyby(username_or_email: str, password: str, client_token: str = "") -> Dict[str, Any]:
    username_or_email = (username_or_email or "").strip()
    password = password or ""
    if not username_or_email or not password:
        raise AuthError("Введите логин/email и пароль Ely.by.")
    client_token = (client_token or "").strip() or str(_uuid.uuid4())
    payload = {
        "username": username_or_email,
        "password": password,
        "clientToken": client_token,
        "requestUser": True,
    }
    try:
        r = requests.post(f"{ELY_AUTH_BASE}/authenticate", json=payload, timeout=20)
        data = r.json() if r.content else {}
        if r.status_code != 200:
            msg = data.get("errorMessage") or data.get("error") or "Не удалось войти в Ely.by."
            raise AuthError(msg)
        selected = data.get("selectedProfile") or {}
        user = data.get("user") or {}
        username = selected.get("name") or user.get("username") or username_or_email
        uuid = selected.get("id") or ""
        access_token = data.get("accessToken") or ""
        if not access_token or not uuid:
            raise AuthError("Ely.by не вернул accessToken/профиль. Проверьте данные аккаунта.")
        return {
            "mode": "elyby",
            "username": username,
            "uuid": uuid,
            "access_token": access_token,
            "client_token": data.get("clientToken") or client_token,
            "email": username_or_email,
            "message": f"Вход Ely.by выполнен: {username}",
        }
    except AuthError:
        raise
    except requests.RequestException as e:
        raise AuthError(f"Ошибка сети при входе в Ely.by: {e}") from e
    except Exception as e:
        log.exception("Ely.by login failed")
        raise AuthError(f"Не удалось выполнить вход Ely.by: {e}") from e


def refresh_elyby(access_token: str, client_token: str) -> Dict[str, Any]:
    if not access_token or not client_token:
        raise AuthError("Нет токена Ely.by для обновления сессии. Войдите снова.")
    payload = {
        "accessToken": access_token,
        "clientToken": client_token,
        "requestUser": True,
    }
    try:
        r = requests.post(f"{ELY_AUTH_BASE}/refresh", json=payload, timeout=20)
        data = r.json() if r.content else {}
        if r.status_code != 200:
            msg = data.get("errorMessage") or data.get("error") or "Сессия Ely.by истекла. Войдите снова."
            raise AuthError(msg)
        selected = data.get("selectedProfile") or {}
        user = data.get("user") or {}
        return {
            "mode": "elyby",
            "username": selected.get("name") or user.get("username") or "Player",
            "uuid": selected.get("id") or "",
            "access_token": data.get("accessToken") or access_token,
            "client_token": data.get("clientToken") or client_token,
            "email": user.get("username") or "",
        }
    except AuthError:
        raise
    except requests.RequestException as e:
        raise AuthError(f"Ошибка сети при обновлении сессии Ely.by: {e}") from e
    except Exception as e:
        log.exception("Ely.by refresh failed")
        raise AuthError(f"Не удалось обновить сессию Ely.by: {e}") from e


def validate_elyby(access_token: str, client_token: str = "") -> bool:
    if not access_token:
        return False
    payload = {"accessToken": access_token}
    if client_token:
        payload["clientToken"] = client_token
    try:
        r = requests.post(f"{ELY_AUTH_BASE}/validate", json=payload, timeout=15)
        return r.status_code == 204 or r.status_code == 200
    except Exception:
        return False