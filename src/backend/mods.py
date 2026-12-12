from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from easy_mc_launcher import ModManager as EasyModManager  # type: ignore
except Exception:
    EasyModManager = None

MODRINTH_API = "https://api.modrinth.com/v2"


def _mods_dir(minecraft_dir: Path) -> Path:
    p = minecraft_dir / "mods"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _safe_name(name: str) -> str:
    keep = [c for c in name if c.isalnum() or c in ("-", "_", ".", " ")]
    return ("".join(keep).strip() or "mod").replace(" ", "_")


def list_installed_mods(minecraft_dir: Path) -> List[Dict[str, Any]]:
    mods_dir = _mods_dir(minecraft_dir)
    out = []
    for p in sorted(mods_dir.glob("*.jar*"), key=lambda x: x.name.lower()):
        if p.suffix == ".disabled" or p.name.endswith(".jar.disabled"):
            enabled = False
            base_name = p.name[:-len(".disabled")] if p.name.endswith(".disabled") else p.name
        elif p.suffix == ".jar":
            enabled = True
            base_name = p.name
        else:
            continue
        out.append({"name": base_name, "file": p.name, "enabled": enabled, "size": p.stat().st_size, "path": str(p)})
    return out


def set_mod_enabled(minecraft_dir: Path, file_name: str, enabled: bool) -> Dict[str, Any]:
    mods_dir = _mods_dir(minecraft_dir)
    p = mods_dir / file_name
    if not p.exists():
        alt = mods_dir / (file_name + ".disabled") if not file_name.endswith(".disabled") else mods_dir / file_name[:-len(".disabled")]
        if alt.exists():
            p = alt
        else:
            raise FileNotFoundError(f"Файл мода не найден: {file_name}")
    if enabled and p.name.endswith(".jar.disabled"):
        new_p = p.with_name(p.name[:-len(".disabled")])
        p.rename(new_p)
        return {"ok": True, "file": new_p.name, "enabled": True}
    if (not enabled) and p.name.endswith(".jar"):
        new_p = p.with_name(p.name + ".disabled")
        p.rename(new_p)
        return {"ok": True, "file": new_p.name, "enabled": False}
    return {"ok": True, "file": p.name, "enabled": not p.name.endswith(".disabled")}


def delete_mod(minecraft_dir: Path, file_name: str) -> Dict[str, Any]:
    mods_dir = _mods_dir(minecraft_dir)
    p = mods_dir / file_name
    if not p.exists():
        raise FileNotFoundError(f"Файл мода не найден: {file_name}")
    p.unlink()
    return {"ok": True, "deleted": file_name}


def search_modrinth(query: str, mc_version: Optional[str] = None, loader: Optional[str] = None, limit: int = 20) -> List[Dict[str, Any]]:
    query = (query or "").strip()
    if not query:
        return []
    facets = [["project_type:mod"]]
    if mc_version:
        facets.append([f"versions:{mc_version}"])
    if loader and loader.lower() in ("fabric", "forge", "quilt", "neoforge"):
        facets.append([f"categories:{loader.lower()}"])
    params = {"query": query, "limit": max(1, min(limit, 50)), "facets": json.dumps(facets)}
    try:
        r = requests.get(f"{MODRINTH_API}/search", params=params, timeout=20)
        r.raise_for_status()
        hits = r.json().get("hits", [])
        out = []
        for h in hits:
            out.append({
                "source": "modrinth",
                "project_id": h.get("project_id") or h.get("slug"),
                "slug": h.get("slug"),
                "title": h.get("title"),
                "description": h.get("description"),
                "downloads": h.get("downloads"),
                "icon_url": h.get("icon_url"),
            })
        return out
    except Exception as e:
        log.exception("Modrinth search failed")
        raise RuntimeError(f"Не удалось выполнить поиск модов: {e}") from e


def _pick_modrinth_file(version_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    files = version_data.get("files") or []
    if not files:
        return None
    for f in files:
        if f.get("primary"):
            return f
    return files[0]


def get_modrinth_download(project_id: str, mc_version: Optional[str] = None, loader: Optional[str] = None) -> Dict[str, Any]:
    params = {}
    if mc_version:
        params["game_versions"] = json.dumps([mc_version])
    if loader and loader.lower() in ("fabric", "forge", "quilt", "neoforce"):
        params["loaders"] = json.dumps([loader.lower()])
    r = requests.get(f"{MODRINTH_API}/project/{project_id}/version", params=params, timeout=20)
    r.raise_for_status()
    versions = r.json()
    if not versions:
        r2 = requests.get(f"{MODRINTH_API}/project/{project_id}/version", timeout=20)
        r2.raise_for_status()
        versions2 = r2.json()
        if not versions2:
            raise RuntimeError("Для этого мода не найдено доступных версий.")
        raise RuntimeError("Не найдено совместимой версии мода для выбранной игры/загрузчика.")
    ver = versions[0]
    file = _pick_modrinth_file(ver)
    if not file or not file.get("url"):
        raise RuntimeError("У выбранной версии мода нет файла для скачивания.")
    return {
        "project_id": project_id,
        "version_id": ver.get("id"),
        "version_number": ver.get("version_number"),
        "game_versions": ver.get("game_versions", []),
        "loaders": ver.get("loaders", []),
        "filename": file.get("filename") or "mod.jar",
        "url": file.get("url"),
        "size": file.get("size"),
    }


def download_file(url: str, dest: Path, progress: Optional[callable] = None) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with requests.get(url, stream=True, timeout=30) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length") or 0)
        downloaded = 0
        last_emit = 0
        import time
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 256):
                if not chunk:
                    continue
                f.write(chunk)
                downloaded += len(chunk)
                if progress:
                    now = time.time()
                    if (now - last_emit) >= 0.2 or (total and downloaded >= total):
                        last_emit = now
                        progress(downloaded, total)
    tmp.replace(dest)
    return dest


def install_mod_from_url(minecraft_dir: Path, url: str, filename: Optional[str] = None, progress: Optional[callable] = None) -> Dict[str, Any]:
    mods_dir = _mods_dir(minecraft_dir)
    name = filename or url.split("/")[-1].split("?")[0] or "mod.jar"
    name = _safe_name(name)
    if not name.endswith(".jar"):
        name += ".jar"
    dest = mods_dir / name

    if EasyModManager is not None:
        try:
            log.info("Downloading mod via easy-mc-launcher.ModManager: %s", url)
            mgr = EasyModManager(str(minecraft_dir))
            if hasattr(mgr, "download_mod"):
                mgr.download_mod(url, filename=name)
            elif hasattr(mgr, "install_mod"):
                mgr.install_mod(url, name)
            else:
                download_file(url, dest, progress=progress)
            if not dest.exists():
                candidates = sorted(mods_dir.glob("*.jar"), key=lambda p: p.stat().st_mtime, reverse=True)
                if candidates:
                    dest = candidates[0]
            return {"ok": True, "file": dest.name, "path": str(dest), "source": "easy-mc-launcher"}
        except Exception as e:
            log.warning("easy-mc-launcher ModManager failed, falling back to direct download: %s", e)

    download_file(url, dest, progress=progress)
    return {"ok": True, "file": dest.name, "path": str(dest), "source": "direct"}


def install_modrinth_project(minecraft_dir: Path, project_id: str, mc_version: Optional[str], loader: Optional[str], progress: Optional[callable] = None) -> Dict[str, Any]:
    info = get_modrinth_download(project_id, mc_version=mc_version, loader=loader)
    result = install_mod_from_url(minecraft_dir, info["url"], filename=info["filename"], progress=progress)
    result.update({"project_id": project_id, "version_number": info.get("version_number"), "game_versions": info.get("game_versions"), "loaders": info.get("loaders")})
    return result


def check_mod_compatibility(mod_file: Path, mc_version: Optional[str], loader: Optional[str]) -> Dict[str, Any]:
    result = {"compatible": None, "reason": "Не удалось определить совместимость автоматически."}
    if not mod_file.exists():
        return {"compatible": False, "reason": "Файл мода не найден."}
    try:
        import zipfile, json as _json
        with zipfile.ZipFile(mod_file, "r") as z:
            names = set(z.namelist())
            if "fabric.mod.json" in names:
                data = _json.loads(z.read("fabric.mod.json").decode("utf-8", errors="ignore"))
                depends = data.get("depends", {}) or {}
                if loader and loader.lower() == "forge":
                    return {"compatible": False, "reason": "Мод выглядит как Fabric-мод, а выбран Forge."}
                mc_dep = depends.get("minecraft")
                if mc_version and mc_dep and isinstance(mc_dep, str) and "*" not in mc_dep and mc_version not in mc_dep:
                    return {"compatible": None, "reason": f"Мод заявляет minecraft: {mc_dep}. Проверьте совместимость с {mc_version}."}
                return {"compatible": True, "reason": "Fabric-мод, базовая проверка пройдена."}
            if "META-INF/mods.toml" in names:
                if loader and loader.lower() == "fabric":
                    return {"compatible": False, "reason": "Мод выглядит как Forge/NeoForge, а выбран Fabric."}
                return {"compatible": True, "reason": "Forge/NeoForge-мод, базовая проверка пройдена."}
        return result
    except Exception as e:
        return {"compatible": None, "reason": f"Не удалось проверить мод: {e}"}