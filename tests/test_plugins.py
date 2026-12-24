# SPDX-License-Identifier: GPL-3.0-only
"""Packet compatibility tests. No network access, file transfers or desktop input."""
import unittest

from orbit.plugins import INCOMING, OUTGOING, Plugins
from orbit.protocol import Unavailable
from orbit.state import blank


class PacketTests(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.notices = []
        self.peer = Plugins(OUTGOING, INCOMING,
                            lambda kind, body: self.sent.append((kind, body)),
                            self.fail, notify=lambda *parts: self.notices.append(parts))

    def state(self):
        return self.peer.fill(blank())

    def test_only_advertised_directions(self):
        peer = Plugins(["kdeconnect.share.request"], ["kdeconnect.battery"],
                       self.fail, self.fail)
        peer.start()
        peer.battery(82, True)
        self.assertEqual(peer.fill(blank())["caps"], ["share"])
        for action in ("ping", "key", "media", "volume", "mute", "clipboard", "ring"):
            with self.assertRaises(Unavailable):
                peer.dispatch(action, "x")
        self.assertFalse(peer.receive("kdeconnect.share.request", {"url": "https://kde.org"}))
        self.assertFalse(peer.receive("kdeconnect.mpris", {"playerList": ["VLC"]}))

    def test_mousepad_profiles_and_keyboard(self):
        self.peer.dispatch("key", "enter")
        self.peer.dispatch("key", "home", android=True)
        self.peer.dispatch("move", (22, -11))
        self.peer.dispatch("key", "copy")
        self.peer.dispatch("type", "Música")
        self.assertEqual(self.sent, [("kdeconnect.mousepad.request", payload) for payload in (
            {"specialKey": 12}, {"middleclick": True}, {"dx": 22.0, "dy": -11.0},
            {"ctrl": True, "key": "c"}, {"key": "Música"})])

    def test_explicit_sharing_and_attention(self):
        self.peer.dispatch("share", "file:///private")
        self.peer.dispatch("share", "https://kde.org")
        self.peer.dispatch("clipboard", "Sí")
        self.peer.dispatch("ring")
        self.peer.dispatch("ping")
        self.assertEqual(self.sent, [
            ("kdeconnect.share.request", {"text": "file:///private"}),
            ("kdeconnect.share.request", {"url": "https://kde.org"}),
            ("kdeconnect.clipboard", {"content": "Sí"}),
            ("kdeconnect.findmyphone.request", {}), ("kdeconnect.ping", {})])
        with self.assertRaises(Unavailable):
            self.peer.dispatch("clipboard", "x" * 33000)

    def test_media_packets_and_fallback_volume(self):
        self.peer.start()
        self.assertEqual(self.sent, [
            ("kdeconnect.mpris.request", {"requestPlayerList": True}),
            ("kdeconnect.systemvolume.request", {"requestSinks": True})])
        def update(**fields):
            self.peer.receive("kdeconnect.mpris", fields)

        update(playerList=["Música", "Radio", "Música"], supportAlbumArtPayload=True)
        self.assertEqual(self.sent[-1], ("kdeconnect.mpris.request", dict(
            player="Música", requestNowPlaying=True, requestVolume=True)))
        update(player="Música", title="A", artist="B", volume=40)
        update(player="Música", isPlaying=True)
        self.assertEqual(self.state()["title"], "A")
        self.assertTrue(self.state()["playing"])
        self.assertIn("media", self.state()["caps"])
        self.assertFalse(self.state()["can_mute"])
        self.peer.dispatch("media", "PlayPause")
        self.peer.dispatch("volume", -5)
        self.assertEqual(self.sent[-2:], [
            ("kdeconnect.mpris.request", dict(player="Música", action="PlayPause")),
            ("kdeconnect.mpris.request", dict(player="Música", setVolume=35))])
        self.peer.dispatch("player", "Radio")
        update(player="Radio", nowPlaying="C")
        self.assertEqual(self.state()["title"], "C")
        self.assertEqual(self.state()["volume"], -1)
        update(playerList=[])
        update(player="Radio", title="stale")
        self.assertNotIn("media", self.state()["caps"])
        with self.assertRaises(Unavailable):
            self.peer.dispatch("media", "Next")

    def test_system_volume_and_default_sink(self):
        def update(**fields):
            self.peer.receive("kdeconnect.systemvolume", fields)

        update(sinkList=[dict(name="aux", maxVolume=100, volume=25),
                         dict(name="speaker", description="Altavoz", volume=32768,
                              maxVolume=65536, muted=False, enabled=True)])
        self.assertEqual(self.state()["volume"], 50)
        self.assertEqual(self.state()["volume_label"], "Altavoz")
        self.peer.dispatch("volume", 5)
        self.peer.dispatch("volume", 5)
        update(name="speaker", volume=39322, muted=True)
        self.assertEqual(self.state()["volume"], 60)
        self.peer.dispatch("mute")
        update(name="aux", enabled=True)
        self.peer.dispatch("volume", -5)
        self.assertEqual(self.sent, [("kdeconnect.systemvolume.request", x) for x in (
            dict(name="speaker", volume=36045), dict(name="speaker", volume=39322),
            dict(name="speaker", muted=False), dict(name="aux", volume=20))])
        update(sinkList=[])
        self.assertNotIn("volume", self.state()["caps"])

    def test_display_only(self):
        receive = self.peer.receive
        receive("kdeconnect.notification", {"id": "12", "appName": "Radio", "title": "Uno",
                                             "text": "Dos", "actions": ["Open"]})
        receive("kdeconnect.notification", {"id": "12", "isCancel": True})
        receive("kdeconnect.notification", {"silent": True, "text": "oculto"})
        receive("kdeconnect.ping", {"message": "¡Hola!"})
        receive("kdeconnect.share.request", {"url": "https://kde.org"})
        receive("kdeconnect.share.request", {"filename": "file", "text": "payload"})
        receive("kdeconnect.clipboard", {"content": "unexpected"})
        receive("kdeconnect.mousepad.request", {"key": "a"})
        self.assertEqual(self.notices, [("Radio", "Uno · Dos"), ("Ping", "¡Hola!"),
                                        ("Contenido compartido", "https://kde.org")])
        self.assertFalse(self.sent)

    def test_battery(self):
        self.peer.battery(34, False)
        self.peer.battery(34, False)
        self.assertEqual(self.sent, [("kdeconnect.battery", {"currentCharge": 34, "isCharging": False})])
        self.peer.receive("kdeconnect.battery", {"currentCharge": 80, "isCharging": True})
        self.assertEqual(self.state()["battery"], 80)
        self.assertTrue(self.state()["charging"])

    def test_bad_peer_data(self):
        malformed_caps = Plugins("kdeconnect.ping", None, self.fail, self.fail)
        self.assertEqual(malformed_caps.fill(blank())["caps"], [])
        for malformed in (None, 1.3, [], {}, False, "\0", "x"*3000):
            for kind in INCOMING:
                self.peer.receive(kind, malformed)
            self.peer.receive("kdeconnect.mpris", dict(playerList=[malformed], player=malformed))
            self.peer.receive("kdeconnect.systemvolume", dict(sinkList=[
                malformed, dict(name="sink", volume=80, maxVolume=malformed)]))
            self.peer.receive("kdeconnect.battery", dict(currentCharge=malformed))
        self.assertEqual(self.state()["battery"], -1)
        self.assertEqual(self.state()["volume"], -1)
        self.assertFalse(self.sent)


if __name__ == "__main__":
    unittest.main()
