# NadyaLauncher - Minecraft Java Edition Launcher

## About
NadyaLauncher is a personal Minecraft (Java Edition) launcher for Windows 10/11, built with Python + PyWebView2. Features a Y2K/Windows XP/Winamp-inspired Risograph aesthetic UI.

## Features
- **Install/Run**: Vanilla / Fabric / Forge versions
- **Auto-optimization**: Hardware detection + profile application (low/medium/high)
- **Auth modes**: Offline / Microsoft (device code) / Ely.by
- **Mod manager**: Modrinth search/download, direct .jar URLs, compatibility checking
- **Skin system**: PNG 64x64/64x32 upload, local save, Mojang/Microsoft upload
- **Server list**: Save/quick-connect with `--server --port` support
- **Settings**: Nickname, RAM allocation, Java path, JVM args, themes

## Friends & Chat
- Add a friend by nickname; both players must add each other's nickname
- Real chat and online status between different PCs (no own server needed)
- Transport: public MQTT relay (`broker.hivemq.com`, fallback `broker.emqx.io`)
- Messages are not stored on the relay (QoS 1, no retained chat), only the
  online/offline status is retained; local history is kept in `friends.json`
- Plain-text messages pass through a third-party broker: do not send secrets

## Installation
```bat
# From source
python -m pip install -r requirements.txt
python src\main.py

# To build EXE
build.bat
# => dist\NadyaLauncher.exe + desktop shortcut
```

## Requirements
- Windows 10/11 x64
- Python 3.10+
- WebView2 Runtime (usually pre-installed)
- Java 17/21 (for Minecraft runtime)

## Project Structure
- `src/` - Python source code (backend + frontend)
- `dist/` - Build output (NadyaLauncher.exe)
- `build.bat` / `build.py` - Build scripts
- `requirements.txt` - Dependencies

## Screenshot Style
Y2K aesthetic: beige paper background, cyan-blue accents, orange highlights, halftone textures, retro window frames, Risograph grain effect.

## GitHub
Project source: https://github.com/Nsnsnsnsnsnsnn/NadyaLauncherMC