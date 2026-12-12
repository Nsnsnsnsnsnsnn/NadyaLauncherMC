from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
import time
import uuid
from collections import deque
from pathlib import Path
from typing import Any, Callable, Deque, Dict, List, Optional

import requests

try:
    import paho.mqtt.client as mqtt
except Exception:  # pragma: no cover - paho is bundled, this is a safety net
    mqtt = None  # type: ignore[assignment]

log = logging.getLogger("NadyaLauncher.friends")

# Public MQTT brokers used as a free relay. TCP 1883 is used because some ISPs
# block the WebSocket ports of these brokers.
BROKERS = (
    ("broker.hivemq.com", 1883),
    ("broker.emqx.io", 1883),
)
TOPIC_ROOT = "nadya/launcher/v1"
PRESENCE_TTL = 150.0
HEARTBEAT_INTERVAL = 50.0
MAX_MESSAGES = 300
MAX_TEXT = 500
NICK_RE = re.compile(r"^[A-Za-z0-9_.-]{2,32}$")


def _slug(username: str) -> str:
    raw = ("nlnch:" + (username or "").strip().lower()).encode("utf-8")
    return hashlib.sha1(raw).hexdigest()[:20]


class FriendsService:
    """Friends list + real chat over a public MQTT relay.

    Every player owns two topics derived from the nickname:
      <root>/<slug>/chat    - chat messages
      <root>/<slug>/status  - retained presence (online/offline)
    Friends subscribe to each other's topics, so messages and statuses travel
    between machines without any own server.
    """

    def __init__(
        self,
        data_dir: Path,
        identity_provider: Callable[[], str],
        on_event: Optional[Callable[[str, Dict[str, Any]], None]] = None,
    ) -> None:
        self._data_file = Path(data_dir) / "friends.json"
        self._identity_provider = identity_provider
        self._on_event = on_event
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

        self._friends: Dict[str, Dict[str, Any]] = {}
        self._messages: List[Dict[str, Any]] = []
        self._seen: Deque[str] = deque(maxlen=500)
        self._premium_cache: Dict[str, Any] = {}

        self._client: Any = None
        self._client_identity = ""
        self._connected = False
        self._broker_name = ""
        self._broker_idx = 0
        self._down_since = 0.0
        self._last_presence = 0.0
        self._load()

    # ---------- persistence ----------
    def _load(self) -> None:
        try:
            data = json.loads(self._data_file.read_text(encoding="utf-8"))
        except Exception:
            return
        if not isinstance(data, dict):
            return
        for item in data.get("friends") or []:
            if not isinstance(item, dict):
                continue
            name = str(item.get("username") or "").strip()
            if not name:
                continue
            self._friends[_slug(name)] = {
                "username": name,
                "added_at": item.get("added_at") or 0,
                "premium": item.get("premium"),
                "uuid": item.get("uuid") or "",
                "online": False,
                "last_seen": 0.0,
            }
        for item in data.get("messages") or []:
            if isinstance(item, dict) and item.get("text"):
                self._messages.append(item)
        self._messages = self._messages[-MAX_MESSAGES:]

    def _save_locked(self) -> None:
        payload = {
            "friends": [
                {
                    "username": f["username"],
                    "added_at": f.get("added_at") or 0,
                    "premium": f.get("premium"),
                    "uuid": f.get("uuid") or "",
                }
                for f in self._friends.values()
            ],
            "messages": self._messages[-MAX_MESSAGES:],
        }
        try:
            self._data_file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._data_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self._data_file)
        except Exception as e:
            log.warning("Could not save friends data: %s", e)

    # ---------- identity / topics ----------
    def _identity(self) -> str:
        try:
            name = (self._identity_provider() or "").strip()
        except Exception:
            name = ""
        return name or "Player"

    @staticmethod
    def _topic_for(name: str, channel: str) -> str:
        return f"{TOPIC_ROOT}/{_slug(name)}/{channel}"

    def _topic(self, channel: str) -> str:
        return self._topic_for(self._identity(), channel)

    # ---------- public API ----------
    def start(self) -> None:
        if mqtt is None:
            log.warning("paho-mqtt is not available, friends chat disabled")
            return
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="friends-relay", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._teardown(announce=True)

    def state(self) -> Dict[str, Any]:
        now = time.time()
        with self._lock:
            friends = [self._friend_view(f, now) for f in self._friends.values()]
            messages = list(self._messages[-200:])
            identity = self._identity()
            connected = self._connected
            broker = self._broker_name
        friends.sort(key=lambda f: f["username"].lower())
        return {
            "identity": identity,
            "friends": friends,
            "messages": messages,
            "connected": connected,
            "broker": broker,
            "available": mqtt is not None,
            "relay": "публичный MQTT-релей",
        }

    def add_friend(self, username: str) -> Dict[str, Any]:
        name = (username or "").strip()
        if not NICK_RE.match(name):
            raise ValueError("Ник: 2–32 символа, буквы, цифры, «_», «.», «-».")
        if _slug(name) == _slug(self._identity()):
            raise ValueError("Это ваш собственный ник — добавьте ник друга.")
        key = _slug(name)
        added = False
        with self._lock:
            if key not in self._friends:
                self._friends[key] = {
                    "username": name,
                    "added_at": int(time.time() * 1000),
                    "premium": None,
                    "uuid": "",
                    "online": False,
                    "last_seen": 0.0,
                }
                self._save_locked()
                added = True
        if added:
            self._subscribe_friend(name)
            self._lookup_premium_async(name, key)
        return self.state()

    def remove_friend(self, username: str) -> Dict[str, Any]:
        key = _slug(username or "")
        removed = None
        with self._lock:
            removed = self._friends.pop(key, None)
            if removed:
                self._save_locked()
        if removed:
            client = self._client
            if client is not None and self._connected:
                for channel in ("chat", "status"):
                    try:
                        client.unsubscribe(self._topic_for(removed["username"], channel))
                    except Exception:
                        pass
        return self.state()

    def send_message(self, text: str) -> Dict[str, Any]:
        body = (text or "").strip()
        if not body:
            raise ValueError("Сообщение не может быть пустым.")
        if len(body) > MAX_TEXT:
            body = body[:MAX_TEXT]
        identity = self._identity()
        message = {
            "id": uuid.uuid4().hex,
            "sender": identity,
            "text": body,
            "time": int(time.time() * 1000),
            "type": "chat",
        }
        client = self._client
        if client is None or not self._connected:
            raise RuntimeError("Нет связи с релеем друзей. Проверьте интернет и повторите.")
        topic = self._topic_for(identity, "chat")
        info = client.publish(topic, json.dumps(message, ensure_ascii=False), qos=1)
        if info.rc != 0:
            raise RuntimeError("Релей отклонил сообщение. Попробуйте ещё раз.")
        try:
            info.wait_for_publish(timeout=5)
        except Exception:
            pass
        with self._lock:
            self._messages.append({k: message[k] for k in ("id", "sender", "text", "time")})
            self._messages = self._messages[-MAX_MESSAGES:]
            self._save_locked()
        return self.state()

    # ---------- relay thread ----------
    def _run(self) -> None:
        log.info("Friends relay thread started")
        while not self._stop.is_set():
            try:
                identity = self._identity()
                with self._lock:
                    if identity != self._client_identity:
                        self._teardown(announce=self._connected)
                if self._client is None:
                    self._connect()
                elif not self._connected:
                    if not self._down_since:
                        self._down_since = time.time()
                    elif time.time() - self._down_since > 20:
                        log.info("Friends relay: switching broker after timeout")
                        self._teardown(announce=False)
                        self._broker_idx = (self._broker_idx + 1) % len(BROKERS)
                        self._down_since = 0.0
                else:
                    self._down_since = 0.0
                    if time.time() - self._last_presence > HEARTBEAT_INTERVAL:
                        self._publish_presence(True)
            except Exception:
                log.exception("Friends relay loop error")
            self._stop.wait(1.0)
        log.info("Friends relay thread stopped")

    def _connect(self) -> None:
        if mqtt is None:
            return
        identity = self._identity()
        host, port = BROKERS[self._broker_idx % len(BROKERS)]
        client_id = "nlnch-" + uuid.uuid4().hex[:12]
        try:
            client = mqtt.Client(
                mqtt.CallbackAPIVersion.VERSION2,
                client_id=client_id,
                clean_session=True,
                protocol=mqtt.MQTTv311,
            )
            client.reconnect_delay_set(2, 30)
            client.on_connect = self._on_connect
            client.on_disconnect = self._on_disconnect
            client.on_message = self._on_message
            will = {
                "type": "presence",
                "user": identity,
                "online": False,
                "ts": int(time.time() * 1000),
            }
            client.will_set(self._topic_for(identity, "status"), json.dumps(will, ensure_ascii=False), qos=1, retain=True)
            client.connect(host, port, keepalive=45)
            client.loop_start()
            with self._lock:
                self._client = client
                self._client_identity = identity
                self._broker_name = f"{host}:{port}"
            log.info("Friends relay: connecting to %s:%s as %s", host, port, identity)
        except Exception as e:
            log.warning("Friends relay: cannot connect to %s:%s: %s", host, port, e)
            try:
                client.loop_stop()
            except Exception:
                pass
            with self._lock:
                self._client = None
            self._down_since = time.time()
            self._broker_idx = (self._broker_idx + 1) % len(BROKERS)

    def _teardown(self, announce: bool) -> None:
        client = self._client
        with self._lock:
            self._client = None
            self._connected = False
        if client is None:
            return
        if announce:
            try:
                offline = {
                    "type": "presence",
                    "user": self._client_identity or self._identity(),
                    "online": False,
                    "ts": int(time.time() * 1000),
                }
                client.publish(
                    self._topic_for(self._client_identity or self._identity(), "status"),
                    json.dumps(offline, ensure_ascii=False),
                    qos=1,
                    retain=True,
                )
            except Exception:
                pass
        try:
            client.disconnect()
        except Exception:
            pass
        try:
            client.loop_stop()
        except Exception:
            pass

    def _on_connect(self, client, userdata, flags, reason_code, properties=None) -> None:
        if reason_code != 0:
            log.warning("Friends relay: connection refused: %s", reason_code)
            return
        with self._lock:
            self._connected = True
            self._down_since = 0.0
            friends = [f["username"] for f in self._friends.values()]
        log.info("Friends relay: connected, %d friend(s)", len(friends))
        for name in friends:
            for channel in ("chat", "status"):
                client.subscribe(self._topic_for(name, channel), qos=1)
        self._publish_presence(True)
        self._emit("friends", self.state())

    def _on_disconnect(self, client, userdata, flags, reason_code, properties=None) -> None:
        with self._lock:
            self._connected = False
            self._down_since = time.time()
        log.warning("Friends relay: disconnected (%s)", reason_code)
        self._emit("friends", self.state())

    def _on_message(self, client, userdata, msg) -> None:
        try:
            data = json.loads(msg.payload.decode("utf-8", "replace"))
        except Exception:
            return
        if not isinstance(data, dict):
            return
        kind = data.get("type")
        if kind == "presence":
            self._handle_presence(data)
        elif kind == "chat":
            self._handle_chat(data)

    def _publish_presence(self, online: bool) -> None:
        client = self._client
        if client is None or not self._connected:
            return
        payload = {
            "type": "presence",
            "user": self._identity(),
            "online": bool(online),
            "ts": int(time.time() * 1000),
        }
        try:
            client.publish(self._topic("status"), json.dumps(payload, ensure_ascii=False), qos=1, retain=True)
            self._last_presence = time.time()
        except Exception:
            pass

    def _handle_presence(self, data: Dict[str, Any]) -> None:
        name = str(data.get("user") or "").strip()
        if not name or _slug(name) == _slug(self._identity()):
            return
        key = _slug(name)
        ts = float(data.get("ts") or 0) / 1000.0
        online = bool(data.get("online")) and (time.time() - ts) < PRESENCE_TTL
        changed = False
        with self._lock:
            friend = self._friends.get(key)
            if friend is None:
                return
            if online:
                friend["last_seen"] = time.time()
            if friend.get("online") != online:
                friend["online"] = online
                changed = True
        if changed:
            self._emit("friends", self.state())

    def _handle_chat(self, data: Dict[str, Any]) -> None:
        sender = str(data.get("sender") or "").strip()
        text = str(data.get("text") or "").strip()
        if not sender or not text:
            return
        if _slug(sender) == _slug(self._identity()):
            return
        key = _slug(sender)
        mid = str(data.get("id") or "")
        with self._lock:
            if key not in self._friends:
                return
            if mid and mid in self._seen:
                return
            if mid:
                self._seen.append(mid)
            message = {
                "id": mid or uuid.uuid4().hex,
                "sender": sender,
                "text": text[:MAX_TEXT],
                "time": int(data.get("time") or time.time() * 1000),
            }
            self._messages.append(message)
            self._messages = self._messages[-MAX_MESSAGES:]
            self._save_locked()
            friend = self._friends.get(key)
            if friend is not None:
                friend["last_seen"] = time.time()
                friend["online"] = True
        self._emit("chat", {"message": message})

    def _subscribe_friend(self, name: str) -> None:
        client = self._client
        if client is None or not self._connected:
            return
        for channel in ("chat", "status"):
            try:
                client.subscribe(self._topic_for(name, channel), qos=1)
            except Exception:
                pass

    # ---------- premium lookup ----------
    def _lookup_premium_async(self, name: str, key: str) -> None:
        def worker() -> None:
            premium, uuid_value = self._lookup_premium(name)
            with self._lock:
                friend = self._friends.get(key)
                if friend is None:
                    return
                friend["premium"] = premium
                friend["uuid"] = uuid_value
                self._save_locked()
            self._emit("friends", self.state())

        threading.Thread(target=worker, name=f"premium-{key[:6]}", daemon=True).start()

    @staticmethod
    def _lookup_premium(name: str):
        try:
            resp = requests.get(
                "https://api.mojang.com/users/profiles/minecraft/" + requests.utils.quote(name),
                timeout=6,
            )
            if resp.status_code == 200:
                data = resp.json()
                return True, str(data.get("id") or "")
            if resp.status_code == 404:
                return False, ""
        except Exception as e:
            log.info("Mojang lookup failed for %s: %s", name, e)
        return None, ""

    def _friend_view(self, friend: Dict[str, Any], now: float) -> Dict[str, Any]:
        online = bool(friend.get("online")) and (now - float(friend.get("last_seen") or 0)) < PRESENCE_TTL
        return {
            "username": friend["username"],
            "online": online,
            "status": "В сети" if online else "Не в сети",
            "premium": friend.get("premium"),
            "uuid": friend.get("uuid") or "",
            "added_at": friend.get("added_at") or 0,
        }

    def _emit(self, kind: str, payload: Dict[str, Any]) -> None:
        if self._on_event is None:
            return
        try:
            self._on_event(kind, payload)
        except Exception:
            log.exception("friends event handler failed")
