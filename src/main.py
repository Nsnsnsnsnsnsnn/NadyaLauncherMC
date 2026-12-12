from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path


def _bootstrap_paths() -> Path:
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if getattr(sys, "frozen", False) and meipass:
        candidates.append(Path(meipass))
    try:
        candidates.append(Path(__file__).resolve().parent)
    except Exception:
        pass
    try:
        exe_dir = Path(sys.executable).resolve().parent
        candidates.append(exe_dir)
        candidates.append(exe_dir / "src")
    except Exception:
        pass
    candidates.append(Path.cwd())
    candidates.append(Path.cwd() / "src")

    seen = set()
    for p in candidates:
        try:
            sp = str(p)
            if not sp or sp in seen:
                continue
            seen.add(sp)
            if p.exists() and sp not in sys.path:
                sys.path.insert(0, sp)
        except Exception:
            continue
    return Path(meipass) if meipass else Path(__file__).resolve().parent


_BOOTSTRAP_BASE = _bootstrap_paths()

try:
    import webview  # type: ignore
except Exception:
    webview = None  # type: ignore

try:
    from app import NadyaAPI  # type: ignore
    from logging_setup import setup_logging  # type: ignore
    from paths import ensure_dirs, get_frontend_dir, get_log_file, get_data_dir, is_frozen  # type: ignore
except Exception as e:
    tb = traceback.format_exc()
    msg = (
        "NadyaLauncher не смог загрузить модули приложения.\\n\\n"
        f"Ошибка: {e}\\n\\n"
        "Если вы запустили собранный EXE, пересоберите его командой build.bat.\\n\\n"
        f"sys.executable: {sys.executable}\\n"
        f"frozen: {getattr(sys, 'frozen', False)}\\n"
        f"_MEIPASS: {getattr(sys, '_MEIPASS', None)}\\n"
        f"sys.path[0:5]: {sys.path[:5]}\\n\\n"
        f"{tb}"
    )
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, msg[:4000], "NadyaLauncher - ошибка запуска", 0x10)
    except Exception:
        print(msg, file=sys.stderr)
    raise

def _show_fatal_error(log_file: Path, err: Exception) -> None:
    msg = (
        "NadyaLauncher не смог запуститься.\\n\\n"
        f"Ошибка: {err}\\n\\n"
        f"Лог: {log_file}"
    )
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, msg, "NadyaLauncher - ошибка запуска", 0x10)
    except Exception:
        print(msg, file=sys.stderr)

def _maybe_create_desktop_shortcut(logger) -> None:
    if not is_frozen():
        return
    try:
        import win32com.client  # type: ignore
        exe = Path(sys.executable).resolve()
        home = Path(os.environ.get("USERPROFILE", str(Path.home())))
        desktop = home / "Desktop"
        if not desktop.exists():
            desktop = home / "OneDrive" / "Desktop"
        desktop.mkdir(parents=True, exist_ok=True)
        shortcut_path = desktop / "NadyaLauncher.lnk"
        if shortcut_path.exists():
            return
        shell = win32com.client.Dispatch("WScript.Shell")
        shortcut = shell.CreateShortCut(str(shortcut_path))
        shortcut.TargetPath = str(exe)
        shortcut.WorkingDirectory = str(exe.parent)
        shortcut.Description = "NadyaLauncher - Minecraft Launcher"
        ico = exe.with_suffix(".ico")
        shortcut.IconLocation = str(ico if ico.exists() else exe)
        shortcut.save()
        logger.info("Created desktop shortcut: %s", shortcut_path)
    except Exception as e:
        logger.warning("Could not create desktop shortcut: %s", e)

def main() -> int:
    ensure_dirs()
    logger = setup_logging(get_log_file())
    logger.info("Starting NadyaLauncher")
    logger.info("Data dir: %s", get_data_dir())
    logger.info("frozen=%s meipass=%s", getattr(sys, "frozen", False), getattr(sys, "_MEIPASS", None))

    try:
        _maybe_create_desktop_shortcut(logger)
        api = NadyaAPI()
        frontend = get_frontend_dir() / "index.html"
        if not frontend.exists():
            raise FileNotFoundError(f"Не найден интерфейс: {frontend}")

        window = webview.create_window(
            title="NadyaLauncher",
            url=frontend.as_uri(),
            js_api=api,
            width=1320,
            height=860,
            min_size=(1100, 720),
            background_color="#141218",
            text_select=False,
        )
        api.set_window(window)
        # gui='edgechromium' is default on Windows; explicit for stability.
        try:
            webview.start(debug=False, gui="edgechromium")
        except TypeError:
            webview.start(debug=False)
        logger.info("NadyaLauncher closed")
        return 0
    except Exception as e:
        logger.exception("Fatal startup error")
        _show_fatal_error(get_log_file(), e)
        return 1

if __name__ == "__main__":
    raise SystemExit(main())