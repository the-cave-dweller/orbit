# SPDX-License-Identifier: GPL-3.0-only
"""D-Bus adapter. The installed KDE Connect daemon owns discovery, pairing and transport."""
from gi.repository import Gio, GLib
import re
import time
from .protocol import INPUT, Unavailable, input_packet, share_request, output_sink, percent
from .state import blank, device, target
from .preferences import Preferences, PROFILES

SERVICE = "org.kde.kdeconnect"
ROOT = "/modules/kdeconnect"
BASE = ROOT + "/devices/"
DAEMON = SERVICE + ".daemon"
DEVICE = SERVICE + ".device"
PROPS = "org.freedesktop.DBus.Properties"
PLUGIN_CAPS = dict(remotecontrol="input", share="share", ping="ping",
                   findmyphone="ring", clipboard="clipboard")
PAIRING = dict(pair="requestPairing", accept="acceptPairing",
               reject="cancelPairing", unpair="unpair")
CONTROL = dict(ping=("ping", "sendPing", "Se solicitó un aviso."),
               ring=("findmyphone", "ring", "Se pidió al equipo que suene."),
               clipboard=("clipboard", "sendClipboard", "Se solicitó compartir el portapapeles."))


def variant(value):
    return GLib.Variant({bool: "b", int: "i", float: "d", str: "s"}[type(value)], value)


class Bus:
    def __init__(self, callback):
        self.conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.conn.set_exit_on_close(False)
        self.handles = [
            self.conn.signal_subscribe(SERVICE, None, None, None, None,
                                       Gio.DBusSignalFlags.NONE, callback),
            self.conn.signal_subscribe("org.freedesktop.DBus", "org.freedesktop.DBus",
                                       "NameOwnerChanged", "/org/freedesktop/DBus",
                                       SERVICE, Gio.DBusSignalFlags.NONE, callback)
        ]

    def close(self):
        for handle in self.handles:
            self.conn.signal_unsubscribe(handle)
        self.handles.clear()

    def call(self, path, interface, method, signature="", *args):
        params = GLib.Variant("(" + signature + ")", args) if signature else None
        result = self.conn.call_sync(SERVICE, path, interface, method, params, None,
                                     Gio.DBusCallFlags.NONE, 15000 if method in PAIRING.values() else 3500, None).unpack()
        if result:
            return result[0]


class Controller:
    def __init__(self, bus, profile="auto"):
        self.bus = bus
        self.override = profile
        self.preferences = Preferences()
        self.state = blank()
        self.preferred = ""
        self.reset_audio()
        self.optimistic = None

    def reset_audio(self):
        self.audio = {}
        self.sink = None

    def audio_signal(self, path, signal, args):
        if signal == "sinksChanged":
            self.audio.pop(path, None)
        elif signal in ("volumeChanged", "mutedChanged"):
            name, value = args
            key = "volume" if signal == "volumeChanged" else "muted"
            self.audio.setdefault(path, {}).setdefault(name, {})[key] = value

    def plugin(self, name, method, signature="", *args):
        return self.bus.call(BASE + self.state["selected"] + "/" + name,
                             DEVICE + "." + name, method, signature, *args)

    def properties(self, path, plugin=""):
        iface = DEVICE + ("." + plugin if plugin else "")
        obj = path + ("/" + plugin if plugin else "")
        try:
            return self.bus.call(obj, PROPS, "GetAll", "s", iface) or {}
        except GLib.Error as e:
            # Plugins/peers can disappear between enumeration and inspection.
            if Gio.DBusError.get_remote_error(e) in (
                    "org.freedesktop.DBus.Error.UnknownObject",
                    "org.freedesktop.DBus.Error.UnknownInterface",
                    "org.freedesktop.DBus.Error.UnknownMethod"):
                return {}
            raise

    def snapshot(self):
        s = blank()
        s["local"] = self.bus.call(ROOT, DAEMON, "announcedName")
        ids = self.bus.call(ROOT, DAEMON, "devices", "bb", False, False)
        for uid in ids:
            if not re.fullmatch("[A-Za-z0-9_]+", uid):
                continue
            p = self.properties(BASE + uid)
            if not p:
                continue
            s["devices"].append(device(uid, p.get("name") or uid,
                p.get("type", "unknown"), p.get("isPaired", False), p.get("isReachable", False),
                p.get("isPairRequestedByPeer", False), p.get("isPairRequested", False),
                p.get("verificationKey", "")))
        s["devices"].sort(key=lambda d: (not d["incoming"], not d["online"],
                                         not d["paired"], d["name"].casefold(), d["id"]))
        if self.preferred in [d["id"] for d in s["devices"]]:
            s["selected"] = self.preferred
        elif s["devices"]:
            s["selected"] = s["devices"][0]["id"]
        self.preferred = s["selected"]
        active = {BASE + d["id"] + "/remotesystemvolume" for d in s["devices"]
                  if d["online"] and d["paired"]}
        self.audio = {k: v for k, v in self.audio.items() if k in active}
        self.sink = None
        d = target(s)
        if d and d["online"] and d["paired"]:
            s["profile"] = self.preferences.read(d["id"]) if self.override == "auto" else self.override
            self._load(s, BASE + d["id"])
        self.state = s
        return s

    def _load(self, s, path):
        plugins = {v.removeprefix("kdeconnect_") for v in
                   self.bus.call(path, DEVICE, "loadedPlugins")}
        caps = s["caps"]
        caps.extend(cap for name, cap in PLUGIN_CAPS.items() if name in plugins)
        if "battery" in plugins:
            b = self.properties(path, "battery")
            if b.get("hasBattery", True) and 0 <= b.get("charge", -1) <= 100:
                s.update(battery=b["charge"], charging=b.get("isCharging", False))
        if "mprisremote" in plugins:
            m = self.properties(path, "mprisremote")
            players = m.get("playerList", [])
            if players and m.get("player") in players:
                caps.append("media")
                s.update(players=players, player=m["player"], title=m.get("title", ""),
                         artist=m.get("artist", ""), playing=m.get("isPlaying", False))
                if m.get("volume", -1) >= 0:
                    s.update(volume=percent(m["volume"]), volume_label=s["player"])
        if "remotesystemvolume" in plugins:
            raw = self.properties(path, "remotesystemvolume").get("sinks", [])
            sink = output_sink(raw)
            if sink:
                overrides = self.audio.get(path + "/remotesystemvolume", {})
                sink.update(overrides.get(sink["name"], {}))
                self.sink = sink
                s.update(volume=percent(sink["volume"], sink["maxVolume"]),
                         muted=bool(sink.get("muted")), can_mute=True,
                         volume_label=sink.get("description") or sink["name"])
        if s["volume"] >= 0:
            caps.append("volume")

    def set_player(self, key, value):
        self.bus.call(BASE + self.state["selected"] + "/mprisremote", PROPS, "Set", "ssv",
                      DEVICE + ".mprisremote", key, variant(value))

    def change_volume(self, action, value):
        s = self.state
        if action == "mute":
            if not self.sink:
                raise Unavailable("El dispositivo no ofrece silencio del sistema.")
            self.plugin("remotesystemvolume", "sendMuted", "sb", self.sink["name"], not s["muted"])
            return
        # During key repeat some devices have not yet echoed the last volume.
        now = time.monotonic()
        route = (s["selected"], self.sink["name"] if self.sink else None, s["player"])
        current = s["volume"]
        if self.optimistic and self.optimistic[0] == route and now < self.optimistic[1]:
            current = self.optimistic[2]
        level = percent(current + int(value))
        if self.sink:
            raw = round(self.sink["maxVolume"] * level / 100)
            self.plugin("remotesystemvolume", "sendVolume", "si", self.sink["name"], raw)
        else:
            self.set_player("volume", level)
        self.optimistic = route, now + .45, level

    def dispatch(self, uid, action, value=None, key=""):
        if action == "refresh":
            self.bus.call(ROOT, DAEMON, "forceOnNetworkChange")
            return "Buscando equipos en la red…"
        if action == "select":
            if value not in {d["id"] for d in self.state["devices"]}:
                raise Unavailable("El equipo ya no está disponible.")
            self.preferred = value
            return
        d = target(self.state)
        if not d or d["id"] != uid:
            raise Unavailable("Cambió el destino. Vuelve a elegir el equipo.")
        if action in PAIRING:
            live = self.properties(BASE + uid)
            paired = live.get("isPaired", False)
            incoming = live.get("isPairRequestedByPeer", False)
            outgoing = live.get("isPairRequested", False)
            allowed = dict(pair=live.get("isReachable") and not (paired or incoming or outgoing),
                           accept=incoming and live.get("verificationKey", "") == key,
                           reject=incoming or outgoing, unpair=paired)
            if not allowed[action]:
                raise Unavailable("El estado del vínculo cambió. Comprueba el equipo y su código.")
            self.bus.call(BASE + uid, DEVICE, PAIRING[action])
            return
        if not d["online"] or not d["paired"]:
            raise Unavailable("Necesitas un equipo vinculado y conectado.")
        caps = self.state["caps"]
        if action == "profile" and value in PROFILES:
            try:
                self.preferences.store(uid, value)
            except OSError:
                raise Unavailable("No se pudo guardar el perfil del mando.") from None
            self.override = "auto"
            return "Perfil del mando guardado para este equipo."
        if action in CONTROL and action in caps:
            plugin, method, msg = CONTROL[action]
            self.plugin(plugin, method)
            return msg
        if action in ("file", "share") and "share" in caps:
            method, arg = share_request(action, value)
            self.plugin("share", method, "s", arg)
            return "Se inició el envío con KDE Connect."
        if action in INPUT and "input" in caps:
            android = (d["type"] in ("phone", "smartphone", "tablet", "tv")
                       if self.state["profile"] == "auto" else self.state["profile"] == "android")
            packet = input_packet(action, value, android)
            self.plugin("remotecontrol", "sendCommand", "a{sv}",
                        {k: variant(v) for k, v in packet.items()})
            return
        if action == "media" and "media" in caps and value in ("PlayPause", "Previous", "Next"):
            self.plugin("mprisremote", "sendAction", "s", value)
            return
        if action == "player" and value in self.state["players"]:
            self.set_player("player", value)
            return
        if action in ("volume", "mute") and "volume" in caps:
            self.change_volume(action, value)
            return
        raise Unavailable("Esta función no está disponible en el equipo seleccionado.")
