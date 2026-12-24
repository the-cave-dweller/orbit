# SPDX-License-Identifier: GPL-3.0-only
import json
import tempfile
from pathlib import Path
import unittest

from orbit.backend import BASE, Controller, DAEMON, DEVICE, PROPS
from orbit.preferences import Preferences
from orbit.protocol import Unavailable, input_packet, output_sink, share_request


class LocalBus:
    def __init__(self):
        self.devices = {
            "pc": dict(name="Sala", type="desktop", isPaired=True, isReachable=True),
            "other": dict(name="Teclado", type="phone", isPaired=False, isReachable=True)}
        self.plugins = ["kdeconnect_" + k for k in
                        ("remotecontrol", "share", "mprisremote", "remotesystemvolume", "battery")]
        self.writes = []
        self.sinks = [dict(name="aux", volume=0, maxVolume=100),
                      dict(name="main", volume=32768, maxVolume=65536, muted=False, enabled=True)]

    def call(self, path, iface, method, signature="", *args):
        if iface == DAEMON:
            if method == "announcedName":
                return "Test"
            if method == "devices":
                return list(self.devices)
        if method == "GetAll" and iface == PROPS:
            if args == (DEVICE,):
                return self.devices[path.rsplit("/", 1)[1]]
            if path.endswith("/battery"):
                return dict(charge=56, isCharging=True, hasBattery=True)
            if path.endswith("/remotesystemvolume"):
                return dict(sinks=json.dumps(self.sinks).encode())
            if path.endswith("/mprisremote"):
                return dict(playerList=["Radio"], player="Radio", volume=37)
        if method == "loadedPlugins":
            return self.plugins
        self.writes.append((path, iface, method, signature, args))


class InputTest(unittest.TestCase):
    def test_profiles(self):
        self.assertEqual(input_packet("key", "home"), {"specialKey": 10})
        self.assertEqual(input_packet("key", "back"), {"specialKey": 14})
        self.assertEqual(input_packet("key", "home", True), {"middleclick": True})
        self.assertEqual(input_packet("key", "back", True), {"backclick": True})
        self.assertEqual(input_packet("scroll", 1, True)["dy"], 500)
        self.assertLess(input_packet("scroll", 1, False)["dy"], 0)
        self.assertEqual(input_packet("key", "copy"), {"ctrl": True, "key": "c"})

    def test_input(self):
        for action, value in (("key", "shutdown"), ("move", (float("inf"), 1)),
                              ("type", "a\0b"), ("type", "x"*5000), ("click", "other")):
            with self.assertRaises(Unavailable):
                input_packet(action, value)
        self.assertEqual(input_packet("type", "Hola, ¿qué tal?")["key"], "Hola, ¿qué tal?")
        self.assertEqual(input_packet("move", (1, 2)), {"dx": 1, "dy": 2})

    def test_file_is_explicit(self):
        for text in ("file:///etc/passwd", "mailto:nobody@example.net", "https://hola texto", "hola"):
            self.assertEqual(share_request("share", text), ("shareText", text))
        self.assertEqual(share_request("share", "https://kde.org")[0], "shareUrl")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"Un # archivo.txt"
            with self.assertRaises(Unavailable):
                share_request("file", str(path))
            path.touch()
            self.assertEqual(share_request("file", str(path)), ("shareUrl", path.as_uri()))

    def test_bad_sinks(self):
        for data in [b'', b'{}', b'[null]', b'[{"name":"bad","volume":3,"maxVolume":0}]']:
            self.assertIsNone(output_sink(data))


class ControllerTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.bus = LocalBus()
        self.controller = Controller(self.bus)
        self.controller.preferences = Preferences(directory.name)
        self.controller.snapshot()

    def test_volume_and_mute(self):
        c = self.controller
        self.assertEqual(c.state["volume"], 50)
        self.assertEqual(c.state["battery"], 56)
        self.assertTrue(c.state["charging"])
        c.dispatch("pc", "volume", 5)
        self.assertEqual(self.bus.writes[-1][2:], ("sendVolume", "si", ("main", 36045)))
        c.audio_signal(BASE+"pc/remotesystemvolume", "volumeChanged", ("main", 49152))
        c.audio_signal(BASE+"pc/remotesystemvolume", "mutedChanged", ("main", True))
        self.assertEqual(c.snapshot()["volume"], 75)
        c.dispatch("pc", "mute")
        self.assertEqual(self.bus.writes[-1][2:], ("sendMuted", "sb", ("main", False)))
        c.audio_signal(BASE+"pc/remotesystemvolume", "sinksChanged", ())
        self.assertEqual(c.snapshot()["volume"], 50)

    def test_fallback(self):
        self.bus.sinks.clear()
        s = self.controller.snapshot()
        self.assertFalse(s["can_mute"])
        self.assertEqual(s["volume"], 37)
        self.controller.dispatch("pc", "volume", -5)
        self.assertEqual(self.bus.writes[-1][-1][2].unpack(), 32)
        with self.assertRaises(Unavailable):
            self.controller.dispatch("pc", "mute")

    def test_offline_and_stale_target(self):
        c = self.controller
        with self.assertRaises(Unavailable):
            c.dispatch("other", "type", "a")
        self.bus.devices["pc"]["isReachable"] = False
        self.assertEqual(c.snapshot()["caps"], [])
        with self.assertRaises(Unavailable):
            c.dispatch("pc", "click", "left")
        self.assertFalse(self.bus.writes)

    def test_incoming_verification(self):
        c = self.controller
        self.bus.devices["other"].update(isPairRequestedByPeer=True, verificationKey="AABBCCDD")
        c.dispatch("pc", "select", "other")
        c.snapshot()
        with self.assertRaises(Unavailable):
            c.dispatch("other", "accept", key="AAAAAAAA")
        self.assertFalse(self.bus.writes)
        c.dispatch("other", "accept", key="AABBCCDD")
        self.assertEqual(self.bus.writes[-1][2], "acceptPairing")

    def test_per_device_profile(self):
        c = self.controller
        c.dispatch("pc", "profile", "android")
        self.assertEqual(c.snapshot()["profile"], "android")
        self.assertEqual(c.preferences.read("other"), "auto")
        c.dispatch("pc", "key", "home")
        args = self.bus.writes[-1]
        self.assertEqual(args[2:4], ("sendCommand", "a{sv}"))
        self.assertEqual(args[-1][0]["middleclick"].get_type_string(), "b")
        c.dispatch("pc", "profile", "auto")
        self.assertEqual(c.snapshot()["profile"], "auto")

    def test_caps_from_loaded_plugins_only(self):
        self.bus.plugins = []
        self.assertEqual(self.controller.snapshot()["caps"], [])
        with self.assertRaises(Unavailable):
            self.controller.dispatch("pc", "share", "abc")
        self.assertFalse(self.bus.writes)


if __name__ == "__main__":
    unittest.main()
