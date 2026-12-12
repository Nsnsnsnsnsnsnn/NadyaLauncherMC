from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

log = logging.getLogger("NadyaLauncher.servers")


def normalize_server_address(address: str) -> Dict[str, Any]:
    addr = (address or "").strip()
    if not addr:
        raise ValueError("Адрес сервера пустой.")
    host = addr
    port = 25565
    if ":" in addr:
        parts = addr.rsplit(":", 1)
        host = parts[0].strip()
        try:
            port = int(parts[1].strip())
        except ValueError:
            raise ValueError("Порт сервера должен быть числом.")
    if not host:
        raise ValueError("Не указан хост сервера.")
    if not (1 <= port <= 65535):
        raise ValueError("Порт сервера должен быть в диапазоне 1-65535.")
    if not re.match(r"^[a-zA-Z0-9.\-_:]+$", host):
        raise ValueError("Адрес сервера содержит недопустимые символы.")
    return {"host": host, "port": port, "address": f"{host}:{port}"}


def upsert_server(servers: List[Dict[str, Any]], name: str, address: str) -> List[Dict[str, Any]]:
    norm = normalize_server_address(address)
    name = (name or "").strip() or norm["host"]
    new_list = [s for s in servers if s.get("address") != norm["address"]]
    new_list.insert(0, {"name": name, **norm})
    return new_list[:50]


def remove_server(servers: List[Dict[str, Any]], address: str) -> List[Dict[str, Any]]:
    return [s for s in servers if s.get("address") != address]