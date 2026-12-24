# SPDX-License-Identifier: GPL-3.0-only
"""Exercise one-time migration without opening a real user's configuration."""
from pathlib import Path
import tempfile
import unittest

from orbit.identity import Identity, verification_key


class Migration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.source = self.base/"kdeconnect"
        self.destination = self.base/"orbit"
        self.local = Identity(self.source)
        self.remote = Identity(self.base/"peer")
        stored = self.remote.pem.replace("\n", "\\n")
        (self.source/"trusted_devices").write_text(
            f"[{self.remote.uid}]\ncertificate={stored}\nname=Sala\nprotocolVersion=8\ntype=desktop\n")

    def test_migration_is_local_and_independent(self):
        local = Identity(self.destination, self.source)
        self.assertEqual(local.uid, self.local.uid)
        self.assertEqual(local.trusted[self.remote.uid]["name"], "Sala")
        self.assertEqual((self.destination/"privateKey.pem").stat().st_mode & 0o077, 0)
        with self.assertRaises(ValueError):
            Identity(self.destination, self.source)
        local.forget(self.remote.uid)
        self.assertFalse(Identity(self.destination).trusted)
        self.assertIn(self.remote.uid, (self.source/"trusted_devices").read_text())

    def test_invalid_identity_leaves_no_partial_state(self):
        (self.source/"certificate.pem").write_text(self.remote.pem)
        with self.assertRaises(ValueError):
            Identity(self.destination, self.source)
        self.assertFalse(self.destination.exists())

    def test_verification_code_is_symmetric_and_bound_to_request(self):
        a, b = self.local.pem, self.remote.pem
        value = verification_key(a, b, 100)
        self.assertRegex(value, "^[0-9A-F]{8}$")
        self.assertEqual(value, verification_key(b, a, 100))
        self.assertNotEqual(value, verification_key(a, b, 101))
