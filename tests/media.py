# SPDX-License-Identifier: GPL-3.0-only
"""Silent end-to-end MPRIS test using KDE Connect's isolated TestDaemon."""
import os
import time

from gi.repository import Gio, GLib

from orbit.client import Client
from orbit.backend import SERVICE, DAEMON, ROOT

MPRIS = "org.mpris.MediaPlayer2"
PLAYER = MPRIS + ".Player"
PATH = "/org/mpris/MediaPlayer2"
V = GLib.Variant
INTERFACES = Gio.DBusNodeInfo.new_for_xml(f"""
<node>
  <interface name="{MPRIS}">
    <property name="Identity" type="s" access="read"/>
  </interface>
  <interface name="{PLAYER}">
    <method name="PlayPause"/><method name="Next"/><method name="Previous"/>
    <property name="Metadata" type="a{{sv}}" access="read"/>
    <property name="PlaybackStatus" type="s" access="read"/>
    <property name="Volume" type="d" access="readwrite"/>
    <property name="Rate" type="d" access="read"/>
    <property name="Position" type="x" access="read"/>
    <property name="CanSeek" type="b" access="read"/>
    <property name="CanPause" type="b" access="read"/>
    <property name="CanPlay" type="b" access="read"/>
    <property name="CanGoNext" type="b" access="read"/>
    <property name="CanGoPrevious" type="b" access="read"/>
  </interface>
</node>""")


def verify_isolation(native=None):
    if os.getenv("ORBIT_TEST_ISOLATED") != "1" or not os.getenv("DBUS_SESSION_BUS_ADDRESS"):
        raise SystemExit("Requires a private D-Bus session with the loopback harness.")
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)

    def read(method):
        return bus.call_sync(SERVICE, ROOT, DAEMON, method, None, None,
                             Gio.DBusCallFlags.NO_AUTO_START, 2000, None).unpack()[0]

    providers = read("linkProviders")
    uid = read("selfId")
    if native:
        import socket
        assert os.environ["ORBIT_TEST_LAN"] == "1"
        assert all(name == "lo" for _, name in socket.if_nameindex())
        assert uid and uid in read("devices")
        return uid
    if (not uid or read("devices") != [uid] or len(providers) != 1
            or providers[0].split("|")[1:2] != ["loopback"]):
        raise SystemExit("Only a single KDE Connect loopback device is permitted.")
    return uid


class SilentPlayer:
    """A D-Bus object only. It never opens a media file or an audio device."""
    def __init__(self, name):
        self.calls = []
        self.props = {
            "Identity": V("s", name),
            "Volume": V("d", .45),
            "PlaybackStatus": V("s", "Paused"),
            "Rate": V("d", 1.0), "Position": V("x", 0), "CanSeek": V("b", False),
            "Metadata": V("a{sv}", {"xesam:title": V("s", "Prueba · " + name),
                                   "xesam:artist": V("as", ["Laboratorio"]),
                                   "mpris:length": V("x", 60000000)}),
        }
        self.bus = Gio.DBusConnection.new_for_address_sync(
            os.environ["DBUS_SESSION_BUS_ADDRESS"],
            Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,
            None, None)
        for interface in INTERFACES.interfaces:
            self.bus.register_object(PATH, interface, self.action, self.get, self.set)
        self.owner = Gio.bus_own_name_on_connection(
            self.bus, MPRIS + "." + name, Gio.BusNameOwnerFlags.DO_NOT_QUEUE, None, None)

    def action(self, conn, sender, path, interface, method, params, invocation):
        self.calls.append(method)
        if method == "PlayPause":
            playing = self.props["PlaybackStatus"].unpack() == "Playing"
            self.change("PlaybackStatus", V("s", "Paused" if playing else "Playing"))
        invocation.return_value(None)

    def get(self, conn, sender, path, interface, key):
        return self.props.get(key, V("b", True))

    def set(self, conn, sender, path, interface, key, value):
        self.calls.append((key, round(value.unpack(), 3)))
        self.change(key, value)
        return True

    def change(self, key, value):
        self.props[key] = value
        self.bus.emit_signal(None, PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                             V("(sa{sv}as)", (PLAYER, {key: value}, [])))

    def close(self):
        Gio.bus_unown_name(self.owner)
        self.bus.close_sync(None)


def main(native=None):
    uid = verify_isolation(native)
    client = native or Client()
    state = {}
    players = []
    ctx = GLib.MainContext.default()

    def wait(label, ready):
        deadline = time.monotonic() + (25 if label == "pairing" else 6)
        while time.monotonic() < deadline:
            while ctx.pending():
                ctx.iteration(False)
            state.update(client.poll() or {})
            if state.get("selected") == uid and ready():
                print("OK", label, flush=True)
                return
            time.sleep(.01)
        raise AssertionError((label, state, client.messages(), [p.calls for p in players]))

    def send(action, value=None):
        if state["selected"] != uid or verify_isolation(native) != uid:
            raise RuntimeError("Loopback device changed")
        if action != "pair" and (not state["players"] or not set(state["players"]) <= {"Alpha", "Beta"}
                                 or state["volume_label"] != state["player"]):
            raise RuntimeError("Unexpected player or system volume route")
        client.send(action, value)

    try:
        wait("loopback", lambda: state["devices"][0]["online"])
        if not state["devices"][0]["paired"]:
            send("pair")
        wait("pairing", lambda: state["devices"][0]["paired"])
        first = SilentPlayer("Alpha")
        players.append(first)
        wait("MPRIS metadata", lambda: state["title"] == "Prueba · Alpha"
             and state["artist"] == "Laboratorio" and state["volume"] == 45)
        send("media", "PlayPause")
        wait("play", lambda: state["playing"] and first.calls == ["PlayPause"])
        send("media", "PlayPause")
        wait("pause", lambda: not state["playing"] and len(first.calls) == 2)
        send("volume", 5)
        wait("volume 45 → 50", lambda: state["volume"] == 50 and first.calls[-1] == ("Volume", .5))
        second = SilentPlayer("Beta")
        players.append(second)
        wait("second player", lambda: set(state["players"]) == {"Alpha", "Beta"})
        send("player", "Beta")
        wait("select", lambda: state["player"] == "Beta" and state["title"] == "Prueba · Beta")
        send("media", "Next")
        send("media", "Previous")
        wait("next / previous", lambda: second.calls == ["Next", "Previous"] and len(first.calls) == 3)
        players.pop().close()
        wait("fallback", lambda: state["players"] == ["Alpha"] and state["player"] == "Alpha")
        players.pop().close()
        wait("offline", lambda: not state["players"] and "media" not in state["caps"])
    finally:
        client.close()
        for player in players:
            player.close()


if __name__ == "__main__":
    main()
