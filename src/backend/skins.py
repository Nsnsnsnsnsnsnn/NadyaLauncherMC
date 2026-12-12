from __future__ import annotations

import base64
import logging
from pathlib import Path
from typing import Any, Dict, Optional

import requests
from PIL import Image

log = logging.getLogger("NadyaLauncher.skins")


class SkinError(RuntimeError):
    pass


def validate_skin_png(path: Path) -> Dict[str, Any]:
    if not path.exists():
        raise SkinError("Файл скина не найден.")
    if path.suffix.lower() != ".png":
        raise SkinError("Скин должен быть в формате PNG.")
    try:
        with Image.open(path) as img:
            w, h = img.size
            if (w, h) not in [(64, 64), (64, 32)]:
                raise SkinError(f"Неверный размер скина: {w}x{h}. Нужен 64x64 или 64x32.")
        return {"ok": True, "width": w, "height": h}
    except SkinError:
        raise
    except Exception as e:
        raise SkinError(f"Не удалось прочитать PNG: {e}") from e


def save_skin_to_library(src: Path, skins_dir: Path) -> Path:
    validate_skin_png(src)
    skins_dir.mkdir(parents=True, exist_ok=True)
    dest = skins_dir / "current_skin.png"
    with Image.open(src) as img:
        img = img.convert("RGBA")
        img.save(dest, format="PNG")
    return dest


def skin_preview_data_url(path: Path) -> Optional[str]:
    if not path.exists():
        return None
    try:
        data = path.read_bytes()
        b64 = base64.b64encode(data).decode("ascii")
        return f"data:image/png;base64,{b64}"
    except Exception:
        return None


def apply_skin_mojang(skin_path: Path, access_token: str, variant: str = "classic") -> Dict[str, Any]:
    validate_skin_png(skin_path)
    if not access_token:
        raise SkinError("Нет access_token Minecraft. Войдите через Microsoft аккаунт.")
    url = "https://api.minecraftservices.com/minecraft/profile/skins"
    headers = {"Authorization": f"Bearer {access_token}"}
    files = {
        "variant": (None, variant),
        "file": (skin_path.name, skin_path.read_bytes(), "image/png"),
    }
    try:
        r = requests.post(url, headers=headers, files=files, timeout=30)
        if r.status_code in (200, 204):
            return {"ok": True, "message": "Скин успешно загружен в аккаунт Mojang/Microsoft."}
        try:
            err = r.json()
        except Exception:
            err = {"error": r.text}
        msg = err.get("errorMessage") or err.get("error") or str(err)
        raise SkinError(f"Mojang API отклонил загрузку скина: {msg}")
    except SkinError:
        raise
    except Exception as e:
        raise SkinError(f"Ошибка сети при загрузке скина: {e}") from e