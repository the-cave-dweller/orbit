# SPDX-License-Identifier: GPL-3.0-only
"""Two Orbit identities, real TCP/TLS on loopback, no LAN broadcast."""
import socket
import tempfile
import time
import unittest
from pathlib import Path

from orbit.hub import Hub
from orbit.identity import Identity
from orbit.preferences import Preferences
from orbit.protocol import Unavailable
from orbit.state import target
from orbit.wire import IDENTITY, identity, packet, thread


class DirectNetwork(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.notifications = []
        self.left = self.make("left")
        self.right = self.make("right")

    def make(self, name):
        instance = Hub(Identity(self.root/name),
                       notify=lambda a, b: self.notifications.append((a,b)),
                       bind="127.0.0.1", discover=False, prefs=Preferences(self.root/name))
        self.addCleanup(instance.close)
        return instance

    def wait(self, condition):
        for _ in range(250):
            if condition():
                return
            time.sleep(.02)
        self.fail("Timed out waiting for a local connection event")

    def link(self):
        n = self.left.network
        self.assertTrue(n.permit("127.0.0.1"))
        thread(n.session, "127.0.0.1", self.right.network.port, self.right.local.uid, None)
        self.wait(lambda: self.left.online(self.right.local.uid) and self.right.online(self.left.local.uid))

    def test_tls_pair_controls_reconnect_forget(self):
        self.link()
        a, b = self.left, self.right
        aid, bid = a.local.uid, b.local.uid
        self.assertEqual(a.snapshot()["caps"], [])
        with self.assertRaises(Unavailable):
            a.dispatch(bid, "ping")
        a.dispatch(bid, "pair")
        self.wait(lambda: target(b.snapshot())["incoming"])
        key = target(b.snapshot())["key"]
        self.assertEqual(key, target(a.snapshot())["key"])
        with self.assertRaises(Unavailable):
            b.dispatch(aid, "accept", key="wrong")
        b.dispatch(aid, "accept", key=key)
        self.wait(lambda: "ping" in a.snapshot()["caps"])
        self.assertIn("share", b.snapshot()["caps"])
        a.dispatch(bid, "share", "Hola desde Orbit")
        self.wait(lambda: any(text == "Hola desde Orbit" for _, text in self.notifications))
        a.close()
        b.close()
        self.left = self.make("left")
        self.right = self.make("right")
        self.link()
        self.assertIn("ping", self.left.snapshot()["caps"])
        self.left.dispatch(bid, "unpair")
        self.wait(lambda: aid not in self.right.local.trusted)
        self.assertFalse(self.left.snapshot()["caps"])
        with self.assertRaises(Unavailable):
            self.left.dispatch(bid, "share", "blocked")

    def test_timestamp_expiry_and_pre_pair_filter(self):
        self.link()
        left, right = self.left, self.right
        uid = right.local.uid
        peer = left.peers[uid]
        left.receive(peer.link, {"type": "kdeconnect.ping", "body": {}})
        left.receive(peer.link, {"type": "kdeconnect.pair", "body": {"pair": True, "timestamp": 1}})
        self.assertFalse(self.notifications)
        self.assertFalse(target(left.snapshot())["incoming"])
        left.dispatch(uid, "pair")
        self.wait(lambda: target(right.snapshot())["incoming"])
        peer.deadline = 0
        left.tick()
        self.wait(lambda: not target(right.snapshot())["incoming"])
        self.assertFalse(left.local.trusted)
        self.assertFalse(right.local.trusted)

    def test_reject_another_certificate_with_same_claim(self):
        # Simulate a local trust store pointing to a different certificate.
        self.left.local.trusted[self.right.local.uid] = {
            "protocolVersion": 8, "certificate": self.left.local.pem,
            "name": "Original", "type": "desktop"}
        n = self.left.network
        self.assertTrue(n.permit("127.0.0.1"))
        n.session("127.0.0.1", self.right.network.port, self.right.local.uid, None)
        self.assertFalse(self.left.online(self.right.local.uid))
        self.assertEqual(self.left.snapshot()["caps"], [])

    def test_invalid_version_or_target(self):
        for version, uid in ((7, self.left.local.uid), (8, "invalid"), (9, self.left.local.uid)):
            with self.assertRaises(ValueError):
                identity(packet(IDENTITY, {"deviceId": uid, "protocolVersion": version}))
        b = {"deviceId": self.left.local.uid, "targetDeviceId": self.left.local.uid,
             "protocolVersion": 8, "targetProtocolVersion": 8}
        with socket.create_connection(("127.0.0.1", self.right.network.port), timeout=3) as sock:
            sock.sendall(packet(IDENTITY, b))
            self.assertEqual(sock.recv(1), b"")
