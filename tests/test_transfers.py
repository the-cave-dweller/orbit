# SPDX-License-Identifier: GPL-3.0-only
"""Exercise payload sequencing with local sockets and two temporary identities."""
from io import BytesIO
import os
from pathlib import Path
from queue import Queue
import socket
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import MagicMock, patch

from orbit.transfers import MAX_SIZE, SHARE, Transfers

PEER = "192.0.2.1"


def header(name="prueba.txt", size=0, port=None):
    packet = {"body": {"filename": name, "open": True}, "type": SHARE}
    if size != 0:
        packet["payloadSize"] = size
    if port is not None:
        packet["payloadTransferInfo"] = {"port": port}
    return packet


class TransferTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.inbox = self.root / "Orbit"
        self.events = Queue()
        self.headers = Queue()
        self.secure = MagicMock()
        self.t = Transfers(PEER, self.secure, self.send, self.events.put, self.inbox)
        self.addCleanup(self.t.close)

    def send(self, kind, body, **extras):
        self.headers.put(dict(type=kind, body=body, **extras))

    def result(self):
        return self.events.get(timeout=5)

    def test_rejects_bad_headers_without_io(self):
        malformed = [header(n) for n in ("", ".", "..", ".hidden", "../file", "/etc/meta",
                                         "a/b", "a\\b", "a\0", "á"*121, "b\u202ee", None)]
        malformed.extend([header(size=1), header(size=True, port=1739), header(port=1739),
                          header(size=-1, port=1739), header(size=1, port=22),
                          header(size=MAX_SIZE + 1, port=1739), header(size=1, port="1739"),
                          {"type": SHARE, "body": "not an object"}, None])
        for packet in malformed:
            self.assertFalse(self.t.download(packet))
        self.assertFalse(self.inbox.exists())
        self.secure.assert_not_called()

    def test_empty_file_and_collisions(self):
        self.inbox.mkdir(mode=0o700)
        victim = self.root / "sensitive"
        victim.write_bytes(b"secret")
        (self.inbox / "empty.txt").symlink_to(victim)
        for i in (1, 2):
            self.assertTrue(self.t.download(header("empty.txt")))
            path = self.inbox / f"empty ({i}).txt"
            self.assertIn(path.name, self.result())
            self.assertEqual(path.read_bytes(), b"")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(victim.read_bytes(), b"secret")
        empty = self.root / "empty.txt"
        empty.touch()
        self.t.upload(empty)
        self.assertIn("enviado", self.result())
        packet = self.headers.get(timeout=1)
        self.assertEqual(packet["body"]["totalPayloadSize"], 0)
        self.assertNotIn("payloadSize", packet)
        self.assertNotIn("payloadTransferInfo", packet)
        self.secure.assert_not_called()

    def test_refuses_symlink_as_destination_and_source(self):
        self.inbox.symlink_to(self.root)
        self.t.download(header())
        self.assertNotIn("Recibido", self.result())
        self.assertFalse((self.root / "prueba.txt").exists())
        secret = self.root / "secret"
        secret.write_text("private")
        alias = self.root / "alias"
        alias.symlink_to(secret)
        self.t.upload(alias)
        self.assertNotIn("enviado", self.result())
        self.assertTrue(self.headers.empty())
        self.secure.assert_not_called()

    def test_truncated_or_unauthenticated_data_never_published(self):
        with patch("orbit.transfers.socket.socket") as factory:
            self.secure.side_effect = [BytesIO(b"cut"), ValueError("certificate"), BytesIO(b"good")]
            for _ in range(2):
                self.t.download(header(size=4, port=1740))
                self.assertNotIn("Recibido", self.result())
                self.assertFalse(list(self.inbox.iterdir()))
            self.t.download(header(size=4, port=1740))
            self.assertIn("Recibido", self.result())
            self.assertEqual((self.inbox / "prueba.txt").read_bytes(), b"good")
            factory.return_value.connect.assert_called_with((PEER, 1740))
            self.secure.assert_called_with(factory.return_value, False)

    def test_upload_pinned_peer_and_header(self):
        payload = os.urandom(98311)
        source = self.root / "música #1.txt"
        source.write_bytes(payload)
        data = bytearray()
        self.secure.return_value.write.side_effect = data.extend
        with patch("orbit.transfers.socket.socket") as factory:
            rejected, accepted = MagicMock(), MagicMock()
            factory.return_value.accept.side_effect = [
                (rejected, ("192.0.2.2", 1)), (accepted, (PEER, 2))]
            self.t.upload(source)
            self.assertIn("enviado", self.result())
            self.secure.assert_called_once_with(accepted, True)
        packet = self.headers.get(timeout=1)
        self.assertEqual(packet["type"], SHARE)
        self.assertEqual(packet["body"]["filename"], source.name)
        self.assertEqual(packet["payloadSize"], len(payload))
        self.assertEqual(packet["payloadTransferInfo"], {"port": 1739})
        self.assertEqual(data, payload)

    def test_tls_loopback(self):
        from orbit.identity import Identity
        from orbit.wire import SecureStream, packet, parse

        alice = Identity(root=self.root / "alice")
        bob = Identity(root=self.root / "bob")

        def channel(local, peer):
            def secure(sock, server):
                return SecureStream(sock, server, local, peer.uid, peer.pem)
            return secure

        sent = Queue()
        receiver = Transfers("127.0.0.1", channel(bob, alice), self.send, self.events.put, self.inbox)

        def announce(kind, body, **extras):
            receiver.download(parse(packet(kind, body, **extras)))

        sender = Transfers("127.0.0.1", channel(alice, bob), announce, sent.put)
        self.addCleanup(sender.close)
        self.addCleanup(receiver.close)
        source = self.root / "archivo número 1.bin"
        source.write_bytes(os.urandom(192 * 1024 + 1))
        sender.upload(source)
        self.assertIn("enviado", sent.get(timeout=12))
        self.assertIn("Recibido", self.events.get(timeout=12))
        self.assertEqual(source.read_bytes(), (self.inbox / source.name).read_bytes())

    def test_close_stops_inflight_io_and_drops_queue(self):
        started, done = Event(), Event()
        local, remote = socket.socketpair()
        with local, remote:
            def wait(n):
                started.set()
                return local.recv(n)

            self.secure.return_value.read.side_effect = wait
            with patch("orbit.transfers.socket.socket") as factory:
                factory.return_value.dup.side_effect = local.dup
                factory.return_value.__exit__.side_effect = lambda *_: done.set()
                self.t.download(header(size=1, port=1740))
                self.assertTrue(started.wait(3))
                self.t.download(header("cancelled"))
                self.t.close()
                self.assertTrue(done.wait(3))
                self.assertFalse(self.t.download(header("closed")))
                self.assertFalse((self.inbox / "cancelled").exists())
                self.assertFalse((self.inbox / "prueba.txt").exists())


if __name__ == "__main__":
    unittest.main()
