# SPDX-License-Identifier: GPL-3.0-only
"""KDE Connect packet handlers for one authenticated, paired device."""
from time import monotonic

from .protocol import INPUT, Unavailable, input_packet, percent, share_request, text_value

BATTERY = "kdeconnect.battery"
CLIPBOARD = "kdeconnect.clipboard"
INPUT_REQUEST = "kdeconnect.mousepad.request"
MEDIA = "kdeconnect.mpris"
MEDIA_REQUEST = MEDIA + ".request"
NOTIFICATION = "kdeconnect.notification"
PING = "kdeconnect.ping"
RING = "kdeconnect.findmyphone.request"
SHARE = "kdeconnect.share.request"
VOLUME = "kdeconnect.systemvolume"
VOLUME_REQUEST = VOLUME + ".request"

# Do not offer to inject input, overwrite the clipboard or execute commands.
INCOMING = (BATTERY, MEDIA, NOTIFICATION, PING, SHARE, VOLUME)
OUTGOING = (BATTERY, CLIPBOARD, INPUT_REQUEST, MEDIA_REQUEST, PING, RING, SHARE, VOLUME_REQUEST)
CONTROLS = {"input": INPUT_REQUEST, "share": SHARE, "ping": PING, "ring": RING, "clipboard": CLIPBOARD}


def _label(value, limit=256):
    """Bound peer text before it reaches a desktop widget or a notification."""
    if not isinstance(value, str):
        return ""
    return " ".join(value[:limit].replace("\0", "").encode(errors="replace").decode().split())


def _name(value):
    # Names are also protocol identifiers. Never round-trip a truncated identifier.
    return isinstance(value, str) and 0 < len(value) <= 512 and value.isprintable()


def _level(value, maximum=2147483647):
    return type(value) is int and 0 <= value <= maximum


def _capabilities(advertised, supported):
    if not isinstance(advertised, (list, tuple, set, frozenset)):
        return set()
    return {kind for kind in advertised if isinstance(kind, str) and kind in supported}


class Plugins:
    def __init__(self, incoming, outgoing, send, note, *, notify=None):
        self.send = send
        self.note = note
        self.notify = notify
        self.tx = _capabilities(incoming, OUTGOING)
        self.rx = _capabilities(outgoing, INCOMING)
        self.players = {}
        self.player = ""
        self.sinks = {}
        self.charge = -1
        self.charging = False
        self.last_battery = None
        self.pending_level = None

    def start(self):
        if MEDIA_REQUEST in self.tx and MEDIA in self.rx:
            self.send(MEDIA_REQUEST, {"requestPlayerList": True})
        if VOLUME_REQUEST in self.tx and VOLUME in self.rx:
            self.send(VOLUME_REQUEST, {"requestSinks": True})

    def battery(self, charge, charging):
        if BATTERY not in self.tx or not _level(charge, 100) or type(charging) is not bool:
            return
        if self.last_battery != (charge, charging):
            self.send(BATTERY, {"currentCharge": charge, "isCharging": charging})
            self.last_battery = (charge, charging)

    def receive(self, kind, body):
        """Handle a peer packet. Return whether the UI needs a new snapshot."""
        if not isinstance(kind, str) or kind not in self.rx or not isinstance(body, dict):
            return False
        if kind == BATTERY and _level(body.get("currentCharge"), 100):
            self.charge = body["currentCharge"]
            self.charging = body.get("isCharging") is True
            return True
        if kind == MEDIA and MEDIA_REQUEST in self.tx:
            return self._media(body)
        if kind == VOLUME and VOLUME_REQUEST in self.tx:
            return self._volume(body)
        if kind == PING:
            self._notice("Ping", _label(body.get("message")) or "Ping recibido")
        elif kind == NOTIFICATION and not (body.get("isCancel") or body.get("silent")):
            app = _label(body.get("appName"), 80)
            title = _label(body.get("title"), 128)
            text = _label(body.get("text"), 512)
            content = " · ".join(filter(None, (title, text))) or _label(body.get("ticker"))
            if content:
                self._notice(app or "Notificación", content)
        elif kind == SHARE and "filename" not in body:
            # Received text and links are display-only. Files use a separate stream.
            text = _label(body.get("text"), 1024) or _label(body.get("url"), 1024)
            if text:
                self._notice("Contenido compartido", text)
        return False

    def _notice(self, title, text):
        if self.notify:
            self.notify(title, text)
        else:
            self.note(f"{title} · {text}")

    def _request_player(self):
        self.send(MEDIA_REQUEST, {"player": self.player, "requestNowPlaying": True,
                                  "requestVolume": True})

    def _media(self, body):
        if body.get("transferringAlbumArt"):
            return False
        changed = False
        names = body.get("playerList")
        if isinstance(names, list):
            # Request only the active player. A single list must not fan out
            # into one request for every application on a remote computer.
            self.players = {p: self.players.get(p, {}) for p in names[:64] if _name(p)}
            if self.player not in self.players:
                self.player = next(iter(self.players), "")
                self.pending_level = None
                if self.player:
                    self._request_player()
            changed = True
        name = body.get("player")
        if not _name(name) or name not in self.players:
            return changed
        item = self.players[name]
        if "title" in body or "nowPlaying" in body:
            item["title"] = _label(body.get("title")) or _label(body.get("nowPlaying"))
        if "artist" in body:
            item["artist"] = _label(body["artist"])
        if type(body.get("isPlaying")) is bool:
            item["playing"] = body["isPlaying"]
        if _level(body.get("volume")):
            item["volume"] = percent(body["volume"])
        return changed or name == self.player

    def _volume(self, body):
        entries = body.get("sinkList")
        if isinstance(entries, list):
            self.sinks = {}
            for entry in entries[:64]:
                if not isinstance(entry, dict) or not _name(entry.get("name")):
                    continue
                maximum = entry.get("maxVolume")
                if not _level(maximum) or not maximum or not _level(entry.get("volume")):
                    continue
                self.sinks[entry["name"]] = dict(
                    name=entry["name"], description=_label(entry.get("description")),
                    volume=entry["volume"], maximum=maximum, muted=entry.get("muted") is True,
                    enabled=entry.get("enabled") is True)
            return True
        name = body.get("name")
        if not _name(name) or name not in self.sinks:
            return False
        sink = self.sinks[name]
        if _level(body.get("volume")):
            sink["volume"] = body["volume"]
        if type(body.get("muted")) is bool:
            sink["muted"] = body["muted"]
        if type(body.get("enabled")) is bool:
            if body["enabled"]:
                for other in self.sinks.values():
                    other["enabled"] = False
            sink["enabled"] = body["enabled"]
        return True

    def _sink(self):
        primary = next((s for s in self.sinks.values() if s["enabled"]), None)
        return primary or next(iter(self.sinks.values()), None)

    def fill(self, state):
        caps = [cap for cap, kind in CONTROLS.items() if kind in self.tx]
        player = self.players.get(self.player, {})
        state.update(caps=caps, battery=self.charge, charging=self.charging,
                     players=list(self.players), player=self.player, title=player.get("title", ""),
                     artist=player.get("artist", ""), playing=player.get("playing", False),
                     volume=player.get("volume", -1), volume_label=self.player, can_mute=False, muted=False)
        if self.player:
            caps.append("media")
        sink = self._sink()
        if sink:
            state.update(volume=percent(sink["volume"], sink["maximum"]),
                         volume_label=sink["description"] or sink["name"],
                         muted=sink["muted"], can_mute=True)
        if state["volume"] >= 0:
            caps.append("volume")
        return state

    def _adjust(self, change):
        sink = self._sink()
        if sink:
            route = VOLUME_REQUEST, sink["name"]
            current = percent(sink["volume"], sink["maximum"])
        else:
            route = MEDIA_REQUEST, self.player
            current = self.players.get(self.player, {}).get("volume", -1)
        if current < 0 or type(change) not in (int, float) or not -100 <= change <= 100:
            raise Unavailable("El volumen no está disponible.")
        # Fast repeats can precede the corresponding updates from the peer.
        now = monotonic()
        if self.pending_level and self.pending_level[0] == route and self.pending_level[1] > now:
            current = self.pending_level[2]
        level = percent(current + change)
        if sink:
            self.send(VOLUME_REQUEST, {"name": sink["name"], "volume": round(level * sink["maximum"] / 100)})
        else:
            self.send(MEDIA_REQUEST, {"player": self.player, "setVolume": level})
        self.pending_level = route, now + .45, level

    def dispatch(self, action, value=None, android=False):
        if action in INPUT and INPUT_REQUEST in self.tx:
            self.send(INPUT_REQUEST, input_packet(action, value, android))
        elif action == "share" and SHARE in self.tx:
            method, content = share_request(action, value)
            self.send(SHARE, {"url" if method == "shareUrl" else "text": content})
            return "Se inició el envío."
        elif action == "clipboard" and CLIPBOARD in self.tx:
            self.send(CLIPBOARD, {"content": text_value(value, 32768)})
            return "Se envió el texto del portapapeles."
        elif action == "ping" and PING in self.tx:
            self.send(PING, {})
            return "Se envió un ping."
        elif action == "ring" and RING in self.tx:
            self.send(RING, {})
            return "Se pidió al equipo que suene."
        elif action == "player" and _name(value) and value in self.players:
            self.player = value
            self.pending_level = None
            self._request_player()
        elif action == "media" and self.player and value in ("PlayPause", "Previous", "Next"):
            self.send(MEDIA_REQUEST, {"player": self.player, "action": value})
        elif action == "volume":
            self._adjust(value)
        elif action == "mute" and (sink := self._sink()):
            self.send(VOLUME_REQUEST, {"name": sink["name"], "muted": not sink["muted"]})
        else:
            raise Unavailable("Esta función no está disponible en el equipo seleccionado.")
