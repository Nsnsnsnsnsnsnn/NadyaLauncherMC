from __future__ import annotations

import os
import sys
import subprocess
from pathlib import Path


def get_icon_path() -> Path:
    """Find the NadyaLauncher.ico file."""
    candidates = [
        Path(os.environ.get("USERPROFILE", Path.home())) / "Desktop" / "NadyaLauncher.ico",
        Path(r"C:\Users\Мой юзер\Desktop\NadyaLauncher.ico"),
    ]
    for icon in candidates:
        if icon.exists():
            return icon
    raise FileNotFoundError(
        "Иконка не найдена. Положите NadyaLauncher.ico на Рабочий стол "
        f"({candidates[0]}) и запустите сборку снова."
    )


def main() -> int:
    print("=== NadyaLauncher build ===")
    project = Path(__file__).parent

    # Install dependencies
    print("Installing dependencies...")
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "--upgrade", "pip"],
        cwd=project,
        check=True,
    )
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "-r", str(project / "requirements.txt")],
        cwd=project,
        check=True,
    )

    # Get icon
    icon = get_icon_path()
    print(f"Using icon: {icon}")

    # Frontend directory and main.py
    frontend_dir = project / "src" / "frontend"
    main_py = project / "src" / "main.py"
    if not main_py.exists():
        raise FileNotFoundError(f"Not found: {main_py}")
    if not frontend_dir.exists():
        raise FileNotFoundError(f"Not found: {frontend_dir}")

    # PyInstaller command
    add_data = f"{frontend_dir};frontend"
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name", "NadyaLauncher",
        "--icon", str(icon),
        "--paths", str(project / "src"),
        "--add-data", add_data,
        "--collect-all", "minecraft_launcher_lib",
        "--collect-submodules", "backend",
        "--collect-all", "webview",
        "--collect-submodules", "paho",
        "--hidden-import", "app",
        "--hidden-import", "paths",
        "--hidden-import", "logging_setup",
        "--hidden-import", "wmi",
        "--hidden-import", "pythoncom",
        "--hidden-import", "pywintypes",
        "--hidden-import", "win32com.client",
        str(main_py),
    ]
    print("Running PyInstaller...")
    subprocess.run(cmd, cwd=project, check=True)

    exe = project / "dist" / "NadyaLauncher.exe"
    if not exe.exists():
        raise FileNotFoundError("EXE not found in dist/ after build.")

    # Create desktop shortcut
    print("Creating desktop shortcut...")
    subprocess.run(
        [sys.executable, str(project / "scripts" / "make_shortcut.py"), str(exe), str(icon)],
        cwd=project,
        check=True,
    )

    print("\nГотово!")
    print(f"EXE: {exe}")
    print(f"Shortcut: {project / 'Desktop' / 'NadyaLauncher.lnk'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())