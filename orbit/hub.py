# SPDX-License-Identifier: GPL-3.0-only
"""Session state shared by the two UIs. Only paired links can run plugins."""
import threading
import time
from pathlib import Path

from .identity import verification_key
from .plugins import Plugins, INCOMING, OUTGOING, SHARE
from .preferences import Preferences, PROFILES
from .protocol import Unavailable
from .state import blank, device
from .transfers import Transfers
from .wire import Network, PAIR, same_cert


def battery():
    for path in Path("/sys/class/power_supply").glob("*"):
        try:
            if (path/"type").read_text().strip() == "Battery" and (
                    not (path/"scope").exists() or (path/"scope").read_text().strip() != "Device"):
                return (int((path/"capacity").read_text()),
                        (path/"status").read_text().strip() in ("Full", "Charging"))
        except (ValueError, OSError):
            continue
    return -1, False


class Peer:
    def __init__(self, link):
        self.link = link
        self.pending = self.key = ""
        self.deadline = 0
        self.plugins = self.files = None

    def clear(self):
        if self.files:
            self.files.close()
        self.plugins = self.files = None
        self.pending = self.key = ""

    def request(self, direction, stamp, local):
        self.key = verification_key(local.pem, self.link.pem, stamp)
        self.deadline = time.monotonic() + 30
        self.pending = direction


class Hub:
    incoming, outgoing = INCOMING, OUTGOING

    def __init__(self, local, changed=lambda: None, note=lambda text: None,
                 notify=lambda title, body: None, *, bind="", discover=True, prefs=None):
        self.local = local
        self.changed, self.note, self.notify = changed, note, notify
        self.lock = threading.RLock()
        self.peers = {}
        self.prefs = prefs or Preferences()
        self.power = battery()
        self.network = Network(self, bind, discover)
        self.network.announce()

    def close(self):
        self.network.close()
        with self.lock:
            for p in self.peers.values():
                p.clear()
                p.link.close()
            self.peers.clear()

    def pin_for(self, uid):
        with self.lock:
            pin = self.local.trusted.get(uid)
            if pin and pin["protocolVersion"] > 8:
                raise ValueError("Peer protocol downgrade")
            return pin["certificate"] if pin else None

    def online(self, uid):
        with self.lock:
            return uid in self.peers

    def attach(self, link):
        with self.lock:
            pin = self.pin_for(link.uid)
            if pin and not same_cert(pin, link.pem):
                return False
            old = self.peers.get(link.uid)
            if old:
                # Both endpoints may discover each other in the same second.
                if not same_cert(old.link.pem, link.pem) or old.pending:
                    return False
                if old.link.initiated != link.initiated and link.initiated != (self.local.uid < link.uid):
                    return False
                old.clear()
                old.link.close()
            p = self.peers[link.uid] = Peer(link)
            if pin:
                self._activate(p)
            self.changed()
            return True

    def detach(self, link):
        with self.lock:
            peer = self.peers.get(link.uid)
            if peer and peer.link is link:
                self.peers.pop(link.uid).clear()
                self.changed()

    def _activate(self, p):
        link = p.link
        p.pending = p.key = ""
        p.plugins = Plugins(link.incoming, link.outgoing, link.send, self.note,
                            notify=lambda title, body: self.notify(f"{link.name} · {title}", body))
        p.files = Transfers(link.ip, link.payload, link.send, self.note)
        p.plugins.start()
        p.plugins.battery(*self.power)

    def _trust(self, p, accept=False):
        link = p.link
        self.local.pin(link.uid, link.name, link.kind, link.pem)
        if accept:
            link.send(PAIR, {"pair": True})
        self._activate(p)
        self.note(f"Vinculado con {link.name}.")

    def _pair_packet(self, p, body):
        if type(body.get("pair")) is not bool:
            return
        if not body["pair"]:
            if p.plugins:
                self.local.forget(p.link.uid)
            if p.plugins or p.pending:
                self.note(f"Se canceló el vínculo con {p.link.name}.")
            p.clear()
        elif p.pending == "outgoing" and "timestamp" not in body:
            if time.monotonic() < p.deadline:
                self._trust(p)
        elif not p.pending:
            stamp = body.get("timestamp")
            if type(stamp) is not int or abs(time.time() - stamp) > 1800:
                return
            if p.plugins:
                self.local.forget(p.link.uid)
                p.clear()
            p.request("incoming", stamp, self.local)
            self.notify("Solicitud de vinculación", f"Compara el código con {p.link.name} en Orbit.")
        self.changed()

    def receive(self, link, packet):
        with self.lock:
            p = self.peers.get(link.uid)
            if not p or p.link is not link:
                return
            kind, body = packet["type"], packet["body"]
            if kind == PAIR:
                self._pair_packet(p, body)
            elif p.plugins and kind in link.outgoing:
                if kind == SHARE and "filename" in body:
                    p.files.download(packet)
                elif p.plugins.receive(kind, body):
                    self.changed()

    def tick(self, refresh=False):
        if refresh:
            self.power = battery()
        with self.lock:
            if refresh and (not self.peers or self.local.trusted.keys() - self.peers.keys()):
                self.network.announce()
            for p in self.peers.values():
                try:
                    if p.pending and time.monotonic() >= p.deadline:
                        p.clear()
                        p.link.send(PAIR, {"pair": False})
                        self.note("La solicitud de vinculación caducó.")
                        self.changed()
                    if refresh and p.plugins:
                        p.plugins.battery(*self.power)
                except OSError:
                    p.link.close()

    def snapshot(self, selected="", profile="auto"):
        with self.lock:
            s = blank()
            s.update(local=self.local.name, engine="orbit")
            for uid, t in self.local.trusted.items():
                if uid not in self.peers:
                    s["devices"].append(device(uid, t["name"], t["type"], True, False))
            for uid, p in self.peers.items():
                s["devices"].append(device(uid, p.link.name, p.link.kind, bool(p.plugins), True,
                    p.pending == "incoming", p.pending == "outgoing", p.key))
            items = s["devices"]
            items.sort(key=lambda d: (not d["incoming"], not d["online"], not d["paired"],
                                      d["name"].casefold(), d["id"]))
            if not items:
                return s
            if not any(d["id"] == selected for d in items):
                selected = items[0]["id"]
            s["selected"] = selected
            p = self.peers.get(selected)
            if p and p.plugins:
                s["profile"] = self.prefs.read(selected) if profile == "auto" else profile
                p.plugins.fill(s)
            return s

    def dispatch(self, uid, action, value=None, key="", profile="auto"):
        with self.lock:
            if action == "refresh":
                self.network.announce()
                return "Buscando equipos en la red…"
            p = self.peers.get(uid)
            if action == "unpair" and uid in self.local.trusted:
                self.local.forget(uid)
                if p:
                    p.clear()
                    p.link.send(PAIR, {"pair": False})
                self.changed()
                return
            if not p:
                raise Unavailable("El equipo ya no está conectado.")
            if action == "pair" and not p.plugins and not p.pending:
                stamp = int(time.time())
                p.request("outgoing", stamp, self.local)
                p.link.send(PAIR, {"pair": True, "timestamp": stamp})
            elif action in ("accept", "reject"):
                if (not p.pending or not key or p.key != key or time.monotonic() >= p.deadline
                        or action == "accept" and p.pending != "incoming"):
                    raise Unavailable("Cambió la solicitud. Comprueba el código de nuevo.")
                if action == "accept":
                    self._trust(p, accept=True)
                else:
                    p.clear()
                    p.link.send(PAIR, {"pair": False})
            elif not p.plugins:
                raise Unavailable("Necesitas un equipo vinculado.")
            elif action == "profile" and value in PROFILES:
                self.prefs.store(uid, value)
            elif action == "file" and SHARE in p.link.incoming:
                return p.files.upload(value)
            else:
                if profile == "auto":
                    profile = self.prefs.read(uid)
                android = (p.link.kind in ("phone", "smartphone", "tablet", "tv")
                           if profile == "auto" else profile == "android")
                msg = p.plugins.dispatch(action, value, android)
                if action in ("player", "volume", "mute"):
                    self.changed()
                return msg
            self.changed()
